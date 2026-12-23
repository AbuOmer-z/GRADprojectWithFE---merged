"""Calculate workflow critical paths from PostgreSQL and render Precedence (PERT) Diagrams as SVG."""

# ==============================================================================
# PERT / PRECEDENCE DIAGRAM & CRITICAL PATH GENERATOR
# ==============================================================================
from collections import defaultdict, deque
from html import escape
import json
from typing import Any, Dict, List, Tuple


StepData = Dict[str, Any]
NetworkNode = Dict[str, Any]
DependencyEdge = Dict[str, str]
PertResult = Dict[str, Any]


_STEP_LINE_PALETTE = (
    "#0057B8",
    "#17823B",
    "#8B4513",
    "#D62828",
    "#7B2CBF",
    "#C24A00",
    "#007C91",
    "#A51C74",
    "#8A6D00",
)

# Connector line widths in the PERT diagram; critical-path lines are 2x thicker.
_PERT_LINE_WIDTH = 1.8
_PERT_CRITICAL_LINE_WIDTH = _PERT_LINE_WIDTH * 2


# ==============================================================================
# POSTGRESQL DATABASE INTEGRATION
# ==============================================================================
def fetch_task_steps_for_pert(conn: Any, task_id: int) -> List[StepData]:
    """Query PostgreSQL for all steps of a task and normalize them for PERT.

    Works with ``psycopg`` (v3), ``psycopg2``, or compatible DB-API connections.
    Combines dependencies from ``public."Step_Dependency"`` (preferred) and the
    legacy ``public."Step"."Dependencies"`` column. Reads the latest status from
    ``public."Activity"`` and assigned employee names from ``public."Assignment"``
    joined with ``public."Employee"``.
    """
    query = """
        SELECT
            s."STEP_ID" AS db_step_id,
            s."Step_Name" AS step_name,
            COALESCE(s."Duration", 1) AS duration_days,
            s."Dependencies" AS legacy_dependencies,
            COALESCE(
                (
                    SELECT string_agg(DISTINCT sd."Depends_On_Step_Id"::text, ',')
                    FROM public."Step_Dependency" sd
                    WHERE sd."Step_Id" = s."STEP_ID"
                ),
                ''
            ) AS table_dependencies,
            COALESCE(
                (
                    SELECT a."Status"
                    FROM public."Activity" a
                    WHERE a."Step_Id" = s."STEP_ID"
                      AND a."Task_Id" = s."Task_Id"
                    ORDER BY a."Activity_Id" DESC
                    LIMIT 1
                ),
                'Pending'
            ) AS status,
            COALESCE(
                (
                    SELECT string_agg(DISTINCT e."EMP_Name", ', ')
                    FROM public."Activity" a
                    JOIN public."Assignment" asn
                      ON asn."Activity_Id" = a."Activity_Id"
                    JOIN public."Employee" e
                      ON e."EMP_ID" = asn."Employee_Id"
                    WHERE a."Step_Id" = s."STEP_ID"
                      AND a."Task_Id" = s."Task_Id"
                ),
                ''
            ) AS assignee
        FROM public."Step" s
        WHERE s."Task_Id" = %s
        ORDER BY s."STEP_ID" ASC;
    """

    steps: List[StepData] = []
    with conn.cursor() as cur:
        cur.execute(query, (task_id,))
        rows = cur.fetchall()

    for (
        db_step_id,
        step_name,
        duration_days,
        legacy_deps,
        table_deps,
        status,
        assignee,
    ) in rows:
        dep_parts: List[str] = []
        if table_deps:
            dep_parts.append(table_deps)
        elif legacy_deps and legacy_deps.strip().lower() != "none":
            dep_parts.append(legacy_deps.strip())

        steps.append(
            {
                "step_id": f"STP-{int(db_step_id):02d}",
                "db_step_id": db_step_id,
                "step_name": step_name,
                "duration_days": max(1, int(duration_days or 1)),
                "status": status or "Pending",
                "assignee": assignee or "",
                "dependencies": ",".join(dep_parts),
            }
        )

    return steps


def generate_pert_for_task(conn: Any, task_id: int) -> PertResult:
    """Fetch a task's steps from PostgreSQL and return the computed PERT result."""
    steps = fetch_task_steps_for_pert(conn, task_id)
    return compute_pert_network(steps)


# ==============================================================================
# CORE PERT NETWORK & SCHEDULE CALCULATION
# ==============================================================================
def compute_pert_network(steps: List[StepData]) -> PertResult:
    """Build a dependency network, calculate its schedule, and render its SVG."""
    if not steps:
        return {
            "nodes": [],
            "edges": [],
            "critical_path": [],
            "project_duration_days": 0,
            "svg": _render_empty_pert_svg(),
        }

    nodes, alias_to_code = _build_nodes(steps)
    edges = _resolve_dependencies(steps, nodes, alias_to_code)
    ordered_codes = _topological_order(nodes)
    project_duration = _calculate_schedule(nodes, ordered_codes)

    ordered_nodes = [nodes[step_code] for step_code in ordered_codes]
    critical_path = [
        step_code for step_code in ordered_codes if nodes[step_code]["is_critical"]
    ]
    svg_markup = render_pert_svg(
        ordered_nodes,
        edges,
        project_duration,
        critical_path,
    )

    return {
        "nodes": ordered_nodes,
        "edges": edges,
        "critical_path": critical_path,
        "project_duration_days": project_duration,
        "svg": svg_markup,
    }


def _build_nodes(
    steps: List[StepData],
) -> Tuple[Dict[str, NetworkNode], Dict[str, str]]:
    """Normalize step data and map each step code or database ID to its code."""
    nodes: Dict[str, NetworkNode] = {}
    alias_to_code: Dict[str, str] = {}

    for step_index, step_data in enumerate(steps):
        step_code = str(
            step_data.get("step_id") or f"STP-{step_index + 1:02d}"
        ).strip()
        database_step_id = step_data.get("db_step_id")
        duration_days = max(
            1,
            int(step_data.get("duration_days") or step_data.get("duration") or 1),
        )
        raw_actual_duration = step_data.get("actual_duration_days")
        try:
            actual_duration_days = (
                max(1, int(raw_actual_duration))
                if raw_actual_duration is not None
                else None
            )
        except (TypeError, ValueError):
            actual_duration_days = None
        # Completed steps are scheduled by their real elapsed days; pending
        # steps fall back to the planned estimate.
        effective_duration = actual_duration_days or duration_days
        step_status = str(step_data.get("status") or "Pending").strip()
        assignee_data = step_data.get("assignee")
        if isinstance(assignee_data, dict):
            assignee_name = assignee_data.get("name")
        else:
            assignee_name = assignee_data or ""

        nodes[step_code] = {
            "step_id": step_code,
            "db_step_id": database_step_id,
            "step_name": str(
                step_data.get("step_name") or f"Step {step_index + 1}"
            ).strip(),
            "duration": effective_duration,
            "planned_duration": duration_days,
            "actual_duration": actual_duration_days,
            "status": step_status,
            "assignee": assignee_name,
            "predecessors": [],
            "successors": [],
            "es": 0,
            "ef": effective_duration,
            "ls": 0,
            "lf": effective_duration,
            "slack": 0,
            "is_critical": False,
            "level": 0,
        }
        alias_to_code[step_code.upper()] = step_code
        if database_step_id is not None:
            alias_to_code[str(database_step_id)] = step_code
            alias_to_code[f"STP-{int(database_step_id):02d}"] = step_code

    return nodes, alias_to_code


def _resolve_dependencies(
    steps: List[StepData],
    nodes: Dict[str, NetworkNode],
    alias_to_code: Dict[str, str],
) -> List[DependencyEdge]:
    """Resolve references and populate predecessor, successor, and edge data."""
    edges: List[DependencyEdge] = []
    for step_code, step_node in nodes.items():
        step_data = next(
            (
                candidate
                for candidate in steps
                if str(candidate.get("step_id") or "").strip() == step_code
            ),
            {},
        )
        dependency_text = str(
            step_data.get("dependency") or step_data.get("dependencies") or ""
        ).strip()
        if not dependency_text or dependency_text.lower() == "none":
            continue

        for dependency_token in dependency_text.split(","):
            normalized_dependency = dependency_token.strip().upper()
            predecessor_code = alias_to_code.get(normalized_dependency)
            if (
                predecessor_code
                and predecessor_code != step_code
                and predecessor_code not in step_node["predecessors"]
            ):
                step_node["predecessors"].append(predecessor_code)
                nodes[predecessor_code]["successors"].append(step_code)
                edges.append({"from": predecessor_code, "to": step_code})

    return edges


def _topological_order(nodes: Dict[str, NetworkNode]) -> List[str]:
    """Order steps before their successors using Kahn's algorithm."""
    in_degree = {
        step_code: len(step_node["predecessors"])
        for step_code, step_node in nodes.items()
    }
    queue = deque(
        step_code
        for step_code, dependency_count in in_degree.items()
        if dependency_count == 0
    )
    topo_order: List[str] = []

    while queue:
        current_step_code = queue.popleft()
        topo_order.append(current_step_code)
        for successor_code in nodes[current_step_code]["successors"]:
            in_degree[successor_code] -= 1
            if in_degree[successor_code] == 0:
                queue.append(successor_code)

    if len(topo_order) < len(nodes):
        for step_code in nodes:
            if step_code not in topo_order:
                topo_order.append(step_code)

    return topo_order


def _calculate_schedule(
    nodes: Dict[str, NetworkNode],
    ordered_codes: List[str],
) -> int:
    """Populate ES, EF, LS, LF, slack, and critical-step fields; return duration."""
    # Forward pass
    for step_code in ordered_codes:
        step_node = nodes[step_code]
        if step_node["predecessors"]:
            step_node["es"] = max(
                nodes[p]["ef"] for p in step_node["predecessors"]
            )
            step_node["level"] = max(
                nodes[p]["level"] + 1 for p in step_node["predecessors"]
            )
        else:
            step_node["es"] = 0
            step_node["level"] = 0
        step_node["ef"] = step_node["es"] + step_node["duration"]

    project_duration = max(
        (step_node["ef"] for step_node in nodes.values()),
        default=0,
    )

    # Backward pass
    for step_code in reversed(ordered_codes):
        step_node = nodes[step_code]
        if step_node["successors"]:
            step_node["lf"] = min(
                nodes[s]["ls"] for s in step_node["successors"]
            )
        else:
            step_node["lf"] = project_duration
        step_node["ls"] = step_node["lf"] - step_node["duration"]
        step_node["slack"] = step_node["ls"] - step_node["es"]
        step_node["is_critical"] = step_node["slack"] == 0

    return project_duration


# ==============================================================================
# PRECEDENCE DIAGRAM (ACTIVITY-ON-NODE) SVG RENDERER
# ==============================================================================
def _render_empty_pert_svg() -> str:
    """Return a small placeholder diagram when a workflow has no steps."""
    return (
        '<svg viewBox="0 0 540 120" class="pert-svg" xmlns="http://www.w3.org/2000/svg">'
        '<rect x="0.5" y="0.5" width="539" height="119" rx="8" '
        'fill="#ffffff" stroke="#cbd5e1" stroke-width="1"/>'
        '<text x="270" y="64" fill="#475569" font-size="12" text-anchor="middle">'
        "No steps defined for this workflow"
        "</text></svg>"
    )


def _wrap_svg_label(value: str, max_chars: int = 20, max_lines: int = 2) -> List[str]:
    """Wrap a label to fit a node, truncating excess text with an ellipsis."""
    words = value.split()
    lines: List[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > max_chars:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)

    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last_line = lines[-1]
        lines[-1] = f"{last_line[:max_chars - 3].rstrip()}..."
    else:
        lines = [
            line if len(line) <= max_chars else f"{line[:max_chars - 3].rstrip()}..."
            for line in lines
        ]
    return lines


def render_pert_svg(
    ordered_nodes: List[NetworkNode],
    edges: List[DependencyEdge],
    project_duration: int,
    critical_path: List[str],
) -> str:
    """Render a Precedence Diagram (AON) SVG with unique colors per step and zero-crossing routing."""
    node_by_code = {node["step_id"]: node for node in ordered_nodes}
    predecessors_by_code: Dict[str, List[str]] = defaultdict(list)
    successors_by_code: Dict[str, List[str]] = defaultdict(list)
    for edge in edges:
        predecessors_by_code[edge["to"]].append(edge["from"])
        successors_by_code[edge["from"]].append(edge["to"])

    step_colors: Dict[str, str] = {
        node["step_id"]: (
            _STEP_LINE_PALETTE[index]
            if index < len(_STEP_LINE_PALETTE)
            else f"hsl({((index - len(_STEP_LINE_PALETTE)) * 137.508) % 360:.1f}, 72%, 38%)"
        )
        for index, node in enumerate(ordered_nodes)
    }

    levels: Dict[int, List[NetworkNode]] = defaultdict(list)
    for node in ordered_nodes:
        levels[node.get("level", 0)].append(node)
    max_level = max(levels.keys(), default=0)

    box_w, box_h = 168, 78
    row1_h, row2_h, row3_h = 24, 30, 24
    col_w = box_w / 3
    term_w, term_h = 74, 38
    row_gap = 52
    margin_x = 32
    legend_h = 62
    lane_step = 18

    # Separate adjacent-level edges from multi-level "skip" edges
    skip_edges: List[DependencyEdge] = []
    for edge in edges:
        src_lvl = node_by_code[edge["from"]].get("level", 0)
        dst_lvl = node_by_code[edge["to"]].get("level", 0)
        if dst_lvl > src_lvl + 1:
            skip_edges.append(edge)

    # Longest span gets the outermost channel so it never crosses a shorter skip edge
    skip_edges.sort(
        key=lambda e: (
            -(node_by_code[e["to"]].get("level", 0) - node_by_code[e["from"]].get("level", 0)),
            node_by_code[e["from"]].get("level", 0),
            node_by_code[e["to"]].get("level", 0),
        )
    )
    skip_routes: Dict[Tuple[str, str], Tuple[str, int]] = {}
    channel_counts = {"top": 0, "bottom": 0}
    for idx, edge in enumerate(skip_edges):
        side = "top" if idx % 2 == 0 else "bottom"
        skip_routes[(edge["from"], edge["to"])] = (side, channel_counts[side])
        channel_counts[side] += 1

    # Reverse lane indices so 0 is closest to boxes and highest index is outermost
    for key, (side, rev_idx) in list(skip_routes.items()):
        skip_routes[key] = (side, channel_counts[side] - 1 - rev_idx)

    col_gap = max(92, 52 + max(len(skip_edges), 2) * 16)

    max_rows = max((len(group) for group in levels.values()), default=1)
    content_h = max_rows * box_h + (max_rows - 1) * row_gap
    top_channels_h = channel_counts["top"] * lane_step + (20 if channel_counts["top"] else 0)
    bottom_channels_h = channel_counts["bottom"] * lane_step + (20 if channel_counts["bottom"] else 0)

    margin_top = 42 + top_channels_h
    center_y = margin_top + content_h / 2

    start_x = margin_x
    level_x: Dict[int, float] = {}
    cur_x = start_x + term_w + col_gap
    for lvl in range(max_level + 1):
        level_x[lvl] = cur_x
        cur_x += box_w + col_gap
    finish_x = cur_x
    width = finish_x + term_w + margin_x
    height = margin_top + content_h + bottom_channels_h + 28 + legend_h

    coords: Dict[str, Tuple[float, float]] = {}
    for lvl in range(max_level + 1):
        group = levels[lvl]
        group_h = len(group) * box_h + (len(group) - 1) * row_gap
        start_y = center_y - group_h / 2
        for idx, node in enumerate(group):
            coords[node["step_id"]] = (
                level_x[lvl],
                start_y + idx * (box_h + row_gap),
            )

    outgoing_by_node: Dict[str, List[DependencyEdge]] = defaultdict(list)
    incoming_by_node: Dict[str, List[DependencyEdge]] = defaultdict(list)
    for edge in edges:
        outgoing_by_node[edge["from"]].append(edge)
        incoming_by_node[edge["to"]].append(edge)

    def _edge_port_sort_key(edge: DependencyEdge, is_outgoing: bool) -> Tuple[int, float]:
        key = (edge["from"], edge["to"])
        if key in skip_routes:
            side, lane_idx = skip_routes[key]
            return (0, -lane_idx) if side == "top" else (2, lane_idx)
        neighbor = edge["to"] if is_outgoing else edge["from"]
        return (1, coords[neighbor][1])

    out_ports: Dict[Tuple[str, str], float] = {}
    in_ports: Dict[Tuple[str, str], float] = {}

    for sid, group in outgoing_by_node.items():
        group.sort(key=lambda e: _edge_port_sort_key(e, True))
        ny = coords[sid][1]
        count = len(group)
        pad = 14
        usable_h = box_h - 2 * pad
        for i, edge in enumerate(group):
            py = ny + box_h / 2 if count == 1 else ny + pad + usable_h * i / (count - 1)
            out_ports[(edge["from"], edge["to"])] = py

    for sid, group in incoming_by_node.items():
        group.sort(key=lambda e: _edge_port_sort_key(e, False))
        ny = coords[sid][1]
        count = len(group)
        pad = 14
        usable_h = box_h - 2 * pad
        for i, edge in enumerate(group):
            py = ny + box_h / 2 if count == 1 else ny + pad + usable_h * i / (count - 1)
            in_ports[(edge["from"], edge["to"])] = py

    out_lane_x: Dict[Tuple[str, str], float] = {}
    in_lane_x: Dict[Tuple[str, str], float] = {}

    for lvl in range(max_level):
        gap_left = level_x[lvl] + box_w + 14
        gap_right = level_x[lvl + 1] - 18
        span = max(16.0, gap_right - gap_left)

        leaving_skips = [
            (e["from"], e["to"])
            for e in skip_edges
            if node_by_code[e["from"]].get("level", 0) == lvl
        ]
        leaving_skips.sort(key=lambda k: (-skip_routes[k][1], skip_routes[k][0]))

        arriving_skips = [
            (e["from"], e["to"])
            for e in skip_edges
            if node_by_code[e["to"]].get("level", 0) == lvl + 1
        ]
        arriving_skips.sort(key=lambda k: (skip_routes[k][1], skip_routes[k][0]))

        direct_keys = [
            (e["from"], e["to"])
            for e in edges
            if (e["from"], e["to"]) not in skip_routes
            and node_by_code[e["from"]].get("level", 0) == lvl
            and node_by_code[e["to"]].get("level", 0) == lvl + 1
        ]
        direct_keys.sort(key=lambda k: out_ports[k])

        total_lanes = len(leaving_skips) + len(direct_keys) + len(arriving_skips)
        if total_lanes == 0:
            continue
        step_x = span / (total_lanes + 1)
        pos = 1
        for k in leaving_skips:
            out_lane_x[k] = gap_left + step_x * pos
            pos += 1
        for k in direct_keys:
            out_lane_x[k] = gap_left + step_x * pos
            pos += 1
        for k in arriving_skips:
            in_lane_x[k] = gap_left + step_x * pos
            pos += 1

    status_colors = {
        "pending": "#475569",
        "completed": "#166534",
        "in progress": "#1d4ed8",
    }
    status_fill_colors = {
        "pending": "#ffffff",
        "completed": "#dcfce7",
        "in progress": "#dbeafe",
    }

    def normalize_status(raw_status: Any) -> str:
        status = str(raw_status or "Pending").strip().lower().replace("_", " ")
        if status in {"completed", "complete", "done", "verified"}:
            return "completed"
        if status in {"in progress", "inprogress", "active", "running", "started"}:
            return "in progress"
        return "pending"

    def draw_arrow_head(x_tip: float, y_tip: float, color: str, title_text: str = "") -> str:
        title_el = f"<title>{escape(title_text)}</title>" if title_text else ""
        return (
            f'<path d="M {x_tip - 8:.1f} {y_tip - 4.5:.1f} '
            f'L {x_tip:.1f} {y_tip:.1f} '
            f'L {x_tip - 8:.1f} {y_tip + 4.5:.1f} Z" fill="{color}">{title_el}</path>'
        )

    cp_label = " → ".join(critical_path) if critical_path else "N/A"
    parts: List[str] = [
        f'<svg width="{int(width)}" height="{int(height)}" viewBox="0 0 {int(width)} {int(height)}" '
        f'class="pert-svg" role="img" '
        f'aria-label="Precedence diagram. Critical path: {escape(cp_label)}. '
        f'Total duration: {project_duration} days." xmlns="http://www.w3.org/2000/svg">',
        f'<rect x="0.5" y="0.5" width="{int(width) - 1}" height="{int(height) - 1}" rx="8" '
        f'fill="#ffffff" stroke="#cbd5e1" stroke-width="1"/>',
        f'<text x="{width / 2:.1f}" y="24" fill="#0f172a" font-size="14" '
        f'font-weight="700" text-anchor="middle">Precedence Diagram (PERT)</text>',
    ]

    # 1. Start -> root nodes
    start_y_top = center_y - term_h / 2
    finish_y_top = center_y - term_h / 2
    roots = [n for n in ordered_nodes if not predecessors_by_code[n["step_id"]]]
    roots.sort(key=lambda n: coords[n["step_id"]][1])
    for i, node in enumerate(roots):
        sid = node["step_id"]
        nx, ny = coords[sid]
        sy = center_y if len(roots) == 1 else start_y_top + 8 + (term_h - 16) * i / (len(roots) - 1)
        ty = ny + box_h / 2
        lane_x = start_x + term_w + (col_gap - 12) * (i + 1) / (len(roots) + 1)
        color = step_colors[sid]
        sw = (
            f"{_PERT_CRITICAL_LINE_WIDTH:.1f}"
            if node["is_critical"]
            else f"{_PERT_LINE_WIDTH:.1f}"
        )
        title_txt = f"Start → {node['step_name']}"
        path_d = (
            f"M {start_x + term_w:.1f} {sy:.1f} H {lane_x:.1f} "
            f"V {ty:.1f} H {nx - 8:.1f}"
        )
        parts.append(
            f'<g><title>{escape(title_txt)}</title>'
            f'<path d="{path_d}" fill="none" stroke="{color}" stroke-width="{sw}"/>'
            f'{draw_arrow_head(nx, ty, color, title_txt)}</g>'
        )

    # 2. Activity -> activity edges (adjacent & bypass)
    for edge in edges:
        src, dst = edge["from"], edge["to"]
        key = (src, dst)
        sx = coords[src][0] + box_w
        sy = out_ports[key]
        dx = coords[dst][0]
        dy = in_ports[key]
        src_node = node_by_code[src]
        dst_node = node_by_code[dst]
        is_crit = src_node["is_critical"] and dst_node["is_critical"]
        color = step_colors[src]
        sw = (
            f"{_PERT_CRITICAL_LINE_WIDTH:.1f}" if is_crit else f"{_PERT_LINE_WIDTH:.1f}"
        )
        title_txt = f"{src_node['step_name']} → {dst_node['step_name']}"

        if key in skip_routes:
            side, lane_idx = skip_routes[key]
            lx_out = out_lane_x[key]
            lx_in = in_lane_x[key]
            if side == "top":
                channel_y = margin_top - 16 - lane_idx * lane_step
            else:
                channel_y = margin_top + content_h + 16 + lane_idx * lane_step
            path_d = (
                f"M {sx:.1f} {sy:.1f} "
                f"H {lx_out:.1f} "
                f"V {channel_y:.1f} "
                f"H {lx_in:.1f} "
                f"V {dy:.1f} "
                f"H {dx - 8:.1f}"
            )
        else:
            lx = out_lane_x[key]
            if abs(sy - dy) < 1.0:
                path_d = f"M {sx:.1f} {sy:.1f} H {dx - 8:.1f}"
            else:
                path_d = (
                    f"M {sx:.1f} {sy:.1f} "
                    f"H {lx:.1f} "
                    f"V {dy:.1f} "
                    f"H {dx - 8:.1f}"
                )

        parts.append(
            f'<g><title>{escape(title_txt)}</title>'
            f'<path d="{path_d}" fill="none" stroke="{color}" stroke-width="{sw}"/>'
            f'{draw_arrow_head(dx, dy, color, title_txt)}</g>'
        )

    # 3. Leaf nodes -> Finish
    leaves = [n for n in ordered_nodes if not successors_by_code[n["step_id"]]]
    leaves.sort(key=lambda n: coords[n["step_id"]][1])
    for i, node in enumerate(leaves):
        sid = node["step_id"]
        nx, ny = coords[sid]
        sy = ny + box_h / 2
        ty = center_y if len(leaves) == 1 else finish_y_top + 8 + (term_h - 16) * i / (len(leaves) - 1)
        lane_x = nx + box_w + (finish_x - (nx + box_w) - 12) * (i + 1) / (len(leaves) + 1)
        color = step_colors[sid]
        sw = (
            f"{_PERT_CRITICAL_LINE_WIDTH:.1f}"
            if node["is_critical"]
            else f"{_PERT_LINE_WIDTH:.1f}"
        )
        title_txt = f"{node['step_name']} → Finish"
        path_d = (
            f"M {nx + box_w:.1f} {sy:.1f} H {lane_x:.1f} "
            f"V {ty:.1f} H {finish_x - 8:.1f}"
        )
        parts.append(
            f'<g><title>{escape(title_txt)}</title>'
            f'<path d="{path_d}" fill="none" stroke="{color}" stroke-width="{sw}"/>'
            f'{draw_arrow_head(finish_x, ty, color, title_txt)}</g>'
        )

    # 4. Start and Finish boxes
    for label, tx, ty in (("Start", start_x, start_y_top), ("Finish", finish_x, finish_y_top)):
        parts.append(
            f'<rect x="{tx:.1f}" y="{ty:.1f}" width="{term_w}" height="{term_h}" rx="4" '
            f'fill="#f8fafc" stroke="#1e293b" stroke-width="1.8"/>'
            f'<text x="{tx + term_w / 2:.1f}" y="{ty + term_h / 2 + 4:.1f}" '
            f'fill="#0f172a" font-size="12" font-weight="700" text-anchor="middle">'
            f"{label}</text>"
        )

    # 5. 3-row Activity-on-Node boxes
    for node in ordered_nodes:
        sid = node["step_id"]
        nx, ny = coords[sid]
        status_key = normalize_status(node.get("status"))
        fill = status_fill_colors[status_key]
        is_crit = node["is_critical"]
        stroke = step_colors[sid]
        stroke_w = "3" if is_crit else "2"

        dep_labels = [f"{p}: {node_by_code[p]['step_name']}" for p in predecessors_by_code[sid]]
        dep_text = json.dumps(dep_labels, ensure_ascii=False)
        name_lines = _wrap_svg_label(node["step_name"], max_chars=22, max_lines=2)

        parts.append(
            f'<g class="pert-step-node" role="button" tabindex="0" '
            f'data-step-id="{escape(sid, quote=True)}" '
            f'data-step-name="{escape(node["step_name"], quote=True)}" '
            f'data-step-dependencies="{escape(dep_text, quote=True)}" '
            f'data-step-status="{escape(status_key, quote=True)}" '
            f'aria-label="{escape(sid)}: {escape(node["step_name"])}">'
            f'<title>{escape(node["step_name"])} ({escape(sid)}) | '
            f'ES: {node["es"]}, EF: {node["ef"]}, LS: {node["ls"]}, '
            f'LF: {node["lf"]}, D: {node["duration"]}, Slack: {node["slack"]}, '
            f'Planned: {node.get("planned_duration", node["duration"])}, '
            f'Actual: {node["actual_duration"] if node.get("actual_duration") is not None else "—"}'
            f'</title>'
        )
        parts.append(
            f'<rect x="{nx:.1f}" y="{ny:.1f}" width="{box_w}" height="{box_h}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_w}"/>'
        )
        y_r1 = ny + row1_h
        y_r2 = y_r1 + row2_h
        x_c1 = nx + col_w
        x_c2 = nx + col_w * 2
        parts.append(
            f'<line x1="{nx:.1f}" y1="{y_r1:.1f}" x2="{nx + box_w:.1f}" y2="{y_r1:.1f}" stroke="{stroke}" stroke-width="1"/>'
            f'<line x1="{nx:.1f}" y1="{y_r2:.1f}" x2="{nx + box_w:.1f}" y2="{y_r2:.1f}" stroke="{stroke}" stroke-width="1"/>'
            f'<line x1="{x_c1:.1f}" y1="{ny:.1f}" x2="{x_c1:.1f}" y2="{y_r1:.1f}" stroke="{stroke}" stroke-width="1"/>'
            f'<line x1="{x_c2:.1f}" y1="{ny:.1f}" x2="{x_c2:.1f}" y2="{y_r1:.1f}" stroke="{stroke}" stroke-width="1"/>'
            f'<line x1="{x_c1:.1f}" y1="{y_r2:.1f}" x2="{x_c1:.1f}" y2="{ny + box_h:.1f}" stroke="{stroke}" stroke-width="1"/>'
            f'<line x1="{x_c2:.1f}" y1="{y_r2:.1f}" x2="{x_c2:.1f}" y2="{ny + box_h:.1f}" stroke="{stroke}" stroke-width="1"/>'
        )

        r1_text_y = ny + row1_h / 2 + 3.5
        parts.append(
            f'<text x="{nx + col_w * 0.5:.1f}" y="{r1_text_y:.1f}" fill="#0f172a" font-size="10" font-weight="600" text-anchor="middle">{node["es"]}</text>'
            f'<text x="{nx + col_w * 1.5:.1f}" y="{r1_text_y:.1f}" fill="{stroke}" font-size="10" font-weight="700" text-anchor="middle">{escape(sid)}</text>'
            f'<text x="{nx + col_w * 2.5:.1f}" y="{r1_text_y:.1f}" fill="#0f172a" font-size="10" font-weight="600" text-anchor="middle">{node["ef"]}</text>'
        )

        line_h = 11
        name_y0 = y_r1 + row2_h / 2 - (len(name_lines) - 1) * line_h / 2 + 3.5
        parts.append(
            f'<text x="{nx + box_w / 2:.1f}" y="{name_y0:.1f}" fill="#0f172a" font-size="10.5" font-weight="700" text-anchor="middle">'
        )
        for i, line in enumerate(name_lines):
            parts.append(f'<tspan x="{nx + box_w / 2:.1f}" dy="{line_h}">' if i else "<tspan>")
            parts.append(f"{escape(line)}</tspan>")
        parts.append("</text>")

        r3_text_y = y_r2 + row3_h / 2 + 3.5
        # Show "actual (planned)" in the duration cell once real days differ.
        actual_duration = node.get("actual_duration")
        planned_duration = node.get("planned_duration", node["duration"])
        duration_label = (
            f"{actual_duration} ({planned_duration})"
            if actual_duration is not None and actual_duration != planned_duration
            else str(node["duration"])
        )
        parts.append(
            f'<text x="{nx + col_w * 0.5:.1f}" y="{r3_text_y:.1f}" fill="#0f172a" font-size="10" font-weight="600" text-anchor="middle">{node["ls"]}</text>'
            f'<text x="{nx + col_w * 1.5:.1f}" y="{r3_text_y:.1f}" fill="#0f172a" font-size="10" font-weight="700" text-anchor="middle">{duration_label}</text>'
            f'<text x="{nx + col_w * 2.5:.1f}" y="{r3_text_y:.1f}" fill="#0f172a" font-size="10" font-weight="600" text-anchor="middle">{node["lf"]}</text>'
        )
        parts.append("</g>")

    # 6. Legend
    leg_y1 = height - 38
    leg_y2 = height - 16
    parts.append(
        f'<line x1="20" y1="{height - legend_h + 6}" x2="{width - 20:.1f}" y2="{height - legend_h + 6}" stroke="#e2e8f0" stroke-width="1"/>'
        f'<text x="24" y="{leg_y1}" fill="#334155" font-size="10" font-weight="600">'
        f'ES: Early Start   EF: Early Finish   LS: Latest Start   LF: Latest Finish   D: Days (actual (planned) when completed)   (Thicker border/arrow = Critical Path)</text>'
    )
    legend_items = [
        (status_colors["completed"], "Completed"),
        (status_colors["in progress"], "In progress"),
        (status_colors["pending"], "Pending"),
    ]
    lx = 24
    for color, label in legend_items:
        parts.append(
            f'<rect x="{lx}" y="{leg_y2 - 7}" width="9" height="9" rx="2" fill="{color}"/>'
            f'<text x="{lx + 13}" y="{leg_y2 + 1}" fill="#475569" font-size="10">{escape(label)}</text>'
        )
        lx += len(label) * 6 + 32

    parts.append(
        f'<text x="{width - 20:.1f}" y="{leg_y2 + 1}" fill="#0f172a" font-size="10" font-weight="700" text-anchor="end">'
        f'Total duration: {project_duration} days</text></svg>'
    )
    return "".join(parts)


# ==============================================================================
# EXAMPLE USAGE
# ==============================================================================
if __name__ == "__main__":
    import psycopg2

    with psycopg2.connect(
        dbname="your_db",
        user="your_user",
        password="your_password",
        host="localhost",
        port=5432,
    ) as conn:
        result = generate_pert_for_task(conn, task_id=1)

    print("Critical path:", " -> ".join(result["critical_path"]))
    print("Total duration (days):", result["project_duration_days"])

    with open("pert_task_1.svg", "w", encoding="utf-8") as svg_file:
        svg_file.write(result["svg"])