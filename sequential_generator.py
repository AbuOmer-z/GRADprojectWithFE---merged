"""Calculate workflow critical paths and render PERT diagrams as SVG."""

# ==============================================================================
# PERT DIAGRAM & CRITICAL PATH GENERATOR
# ==============================================================================
from collections import defaultdict, deque
# Imports defaultdict, deque from the collections module.
from html import escape
# Imports escape from the html module.
import json
# Imports the json module for use below.
from typing import Any, Dict, List, Set, Tuple
# Imports Any, Dict, List, Tuple from the typing module.


# A step is input data; nodes and results are normalized dictionaries returned
# by this module. Edges connect step codes, and coordinates are SVG x/y points.
StepData = Dict[str, Any]
# Stores the computed value in StepData.
NetworkNode = Dict[str, Any]
# Stores the computed value in NetworkNode.
DependencyEdge = Dict[str, str]
# Stores the computed value in DependencyEdge.
PertResult = Dict[str, Any]
# Stores the computed value in PertResult.
Coordinate = Tuple[float, float]
# Stores the computed value in Coordinate.


_STEP_LINE_PALETTE = (
# Stores the computed value in _STEP_LINE_PALETTE.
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
# Closes the surrounding data structure or expression.


def compute_pert_network(steps: List[StepData]) -> PertResult:
# Defines the compute_pert_network function.
    """Build a dependency network, calculate its schedule, and render its SVG.

    Each step may contain ``step_id``, ``db_step_id``, ``step_name``,
    ``duration_days`` (or ``duration``), ``status``, ``assignee``, and
    ``dependency`` (or ``dependencies``). Dependencies are comma-separated
    step codes or database IDs. Durations are converted to whole days and
    clamped to at least one day.

    The result contains topologically ordered ``nodes``, ``edges``, the
    zero-slack ``critical_path``, the total project duration, and its SVG.
    Schedule values use the common abbreviations ES/EF (earliest start/finish)
    and LS/LF (latest start/finish).
    """
    if not steps:
    # Checks whether the condition is true before running this branch.
        return {
        # Returns the computed result to the caller.
            "nodes": [],
            "edges": [],
            "critical_path": [],
            "project_duration_days": 0,
            "svg": _render_empty_pert_svg(),
        }
        # Closes the surrounding data structure or expression.

    nodes, alias_to_code = _build_nodes(steps)
    # Continues the surrounding application logic.
    edges = _resolve_dependencies(steps, nodes, alias_to_code)
    # Stores the computed value in edges.
    ordered_codes = _topological_order(nodes)
    # Stores the computed value in ordered_codes.
    project_duration = _calculate_schedule(nodes, ordered_codes)
    # Stores the computed value in project_duration.

    ordered_nodes = [nodes[step_code] for step_code in ordered_codes]
    # Stores the computed value in ordered_nodes.
    critical_path = [
    # Stores the computed value in critical_path.
        step_code for step_code in ordered_codes if nodes[step_code]["is_critical"]
    ]
    # Closes the surrounding data structure or expression.
    svg_markup = render_pert_svg(
    # Stores the computed value in svg_markup.
        ordered_nodes,
        # Continues constructing the data structure or argument list.
        edges,
        # Continues constructing the data structure or argument list.
        project_duration,
        # Continues constructing the data structure or argument list.
        critical_path,
        # Continues constructing the data structure or argument list.
    )
    # Closes the surrounding data structure or expression.

    return {
    # Returns the computed result to the caller.
        "nodes": ordered_nodes,
        "edges": edges,
        "critical_path": critical_path,
        "project_duration_days": project_duration,
        "svg": svg_markup,
    }
    # Closes the surrounding data structure or expression.
# End of compute_pert_network


def _build_nodes(
# Defines the _build_nodes function.
    steps: List[StepData],
    # Continues constructing the data structure or argument list.
) -> Tuple[Dict[str, NetworkNode], Dict[str, str]]:
# Continues constructing the data structure or argument list.
    """Normalize step data and map each step code or database ID to its code."""
    nodes: Dict[str, NetworkNode] = {}
    # Continues the surrounding application logic.
    alias_to_code: Dict[str, str] = {}
    # Continues the surrounding application logic.

    for step_index, step_data in enumerate(steps):
    # Iterates over items from the specified collection.
        step_code = str(
        # Stores the computed value in step_code.
            step_data.get("step_id") or f"STP-{step_index + 1:02d}"
        ).strip()
        # Continues the surrounding application logic.
        database_step_id = step_data.get("db_step_id")
        duration_days = max(
        # Stores the computed value in duration_days.
            1,
            # Continues constructing the data structure or argument list.
            int(step_data.get("duration_days") or step_data.get("duration") or 1),
        )
        # Closes the surrounding data structure or expression.
        step_status = str(step_data.get("status") or "Pending").strip()
        assignee_data = step_data.get("assignee")
        if isinstance(assignee_data, dict):
        # Checks whether the condition is true before running this branch.
            assignee_name = assignee_data.get("name")
        else:
        # Runs when none of the preceding branches match.
            assignee_name = assignee_data or ""

        nodes[step_code] = {
        # Stores the computed value in nodes[step_code].
            "step_id": step_code,
            "db_step_id": database_step_id,
            "step_name": str(
                step_data.get("step_name") or f"Step {step_index + 1}"
            ).strip(),
            # Continues constructing the data structure or argument list.
            "duration": duration_days,
            "status": step_status,
            "assignee": assignee_name,
            "predecessors": [],
            "successors": [],
            "es": 0,
            "ef": duration_days,
            "ls": 0,
            "lf": duration_days,
            "slack": 0,
            "is_critical": False,
            "level": 0,
        }
        # Closes the surrounding data structure or expression.
        alias_to_code[step_code.upper()] = step_code
        # Stores the computed value in alias_to_code[step_code.upper()].
        if database_step_id is not None:
        # Checks whether the condition is true before running this branch.
            alias_to_code[str(database_step_id)] = step_code
            # Stores the computed value in alias_to_code[str(database_step_id)].
            alias_to_code[f"STP-{int(database_step_id):02d}"] = step_code
            # Stores the computed value in alias_to_code[f"STP-{int(database_step_id):02d}"].

    return nodes, alias_to_code
    # Returns the computed result to the caller.
# End of _build_nodes


def _resolve_dependencies(
# Defines the _resolve_dependencies function.
    steps: List[StepData],
    # Continues constructing the data structure or argument list.
    nodes: Dict[str, NetworkNode],
    # Continues constructing the data structure or argument list.
    alias_to_code: Dict[str, str],
    # Continues constructing the data structure or argument list.
) -> List[DependencyEdge]:
# Continues constructing the data structure or argument list.
    """Resolve references and populate predecessor, successor, and edge data."""
    edges: List[DependencyEdge] = []
    # Continues the surrounding application logic.
    for step_code, step_node in nodes.items():
    # Iterates over items from the specified collection.
        # Find the source input for this normalized step code.
        step_data = next(
        # Stores the computed value in step_data.
            (
            # Continues constructing the data structure or argument list.
                candidate
                # Continues the surrounding application logic.
                for candidate in steps
                # Iterates over items from the specified collection.
                if str(candidate.get("step_id") or "").strip() == step_code
            ),
            # Continues constructing the data structure or argument list.
            {},
            # Continues constructing the data structure or argument list.
        )
        # Closes the surrounding data structure or expression.
        dependency_text = str(
        # Stores the computed value in dependency_text.
            step_data.get("dependency") or step_data.get("dependencies") or ""
        ).strip()
        # Continues the surrounding application logic.
        if not dependency_text or dependency_text.lower() == "none":
            continue
            # Skips to the next iteration of the current loop.

        for dependency_token in dependency_text.split(","):
            normalized_dependency = dependency_token.strip().upper()
            # Stores the computed value in normalized_dependency.
            predecessor_code = alias_to_code.get(normalized_dependency)
            # Stores the computed value in predecessor_code.
            if (
            # Checks whether the condition is true before running this branch.
                predecessor_code
                # Continues the surrounding application logic.
                and predecessor_code != step_code
                # Continues the surrounding application logic.
                and predecessor_code not in step_node["predecessors"]
            ):
            # Continues constructing the data structure or argument list.
                step_node["predecessors"].append(predecessor_code)
                nodes[predecessor_code]["successors"].append(step_code)
                edges.append({"from": predecessor_code, "to": step_code})

    return edges
    # Returns the computed result to the caller.
# End of _resolve_dependencies


def _topological_order(nodes: Dict[str, NetworkNode]) -> List[str]:
# Defines the _topological_order function.
    """Order steps before their successors using Kahn's algorithm.

    If the input contains a cycle, append the remaining steps in their original
    order so the caller can still produce a result and diagram.
    """
    in_degree = {
    # Stores the computed value in in_degree.
        step_code: len(step_node["predecessors"])
        for step_code, step_node in nodes.items()
        # Iterates over items from the specified collection.
    }
    # Closes the surrounding data structure or expression.
    queue = deque(
    # Stores the computed value in queue.
        step_code
        # Continues the surrounding application logic.
        for step_code, dependency_count in in_degree.items()
        # Iterates over items from the specified collection.
        if dependency_count == 0
        # Checks whether the condition is true before running this branch.
    )
    # Closes the surrounding data structure or expression.
    topo_order: List[str] = []
    # Continues the surrounding application logic.

    while queue:
    # Repeats this block while the condition remains true.
        current_step_code = queue.popleft()
        # Stores the computed value in current_step_code.
        topo_order.append(current_step_code)
        # Calls topo_order.append and processes the operation.
        for successor_code in nodes[current_step_code]["successors"]:
            in_degree[successor_code] -= 1
            # Updates in_degree[successor_code] using the current operation.
            if in_degree[successor_code] == 0:
            # Checks whether the condition is true before running this branch.
                queue.append(successor_code)
                # Calls queue.append and processes the operation.

    # Keep a deterministic order for cyclic input so a diagram can still render.
    if len(topo_order) < len(nodes):
    # Checks whether the condition is true before running this branch.
        for step_code in nodes:
        # Iterates over items from the specified collection.
            if step_code not in topo_order:
            # Checks whether the condition is true before running this branch.
                topo_order.append(step_code)
                # Calls topo_order.append and processes the operation.

    return topo_order
    # Returns the computed result to the caller.
# End of _topological_order


def _calculate_schedule(
# Defines the _calculate_schedule function.
    nodes: Dict[str, NetworkNode],
    # Continues constructing the data structure or argument list.
    ordered_codes: List[str],
    # Continues constructing the data structure or argument list.
) -> int:
# Continues constructing the data structure or argument list.
    """Populate ES, EF, LS, LF, slack, and critical-step fields; return duration."""
    # Forward pass: a step starts when its latest predecessor finishes.
    for step_code in ordered_codes:
    # Iterates over items from the specified collection.
        step_node = nodes[step_code]
        # Stores the computed value in step_node.
        if step_node["predecessors"]:
            step_node["es"] = max(
                nodes[predecessor_code]["ef"]
                for predecessor_code in step_node["predecessors"]
            )
            # Closes the surrounding data structure or expression.
            step_node["level"] = max(
                nodes[predecessor_code]["level"] + 1
                for predecessor_code in step_node["predecessors"]
            )
            # Closes the surrounding data structure or expression.
        else:
        # Runs when none of the preceding branches match.
            step_node["es"] = 0
            step_node["level"] = 0
        step_node["ef"] = step_node["es"] + step_node["duration"]

    # The maximum earliest-finish time is the total project duration.
    project_duration = max(
    # Stores the computed value in project_duration.
        (step_node["ef"] for step_node in nodes.values()),
        default=0,
        # Stores the computed value in default.
    )
    # Closes the surrounding data structure or expression.

    # Backward pass: a step must finish before its earliest successor starts.
    for step_code in reversed(ordered_codes):
    # Iterates over items from the specified collection.
        step_node = nodes[step_code]
        # Stores the computed value in step_node.
        if step_node["successors"]:
            step_node["lf"] = min(
                nodes[successor_code]["ls"]
                for successor_code in step_node["successors"]
            )
            # Closes the surrounding data structure or expression.
        else:
        # Runs when none of the preceding branches match.
            step_node["lf"] = project_duration
        step_node["ls"] = step_node["lf"] - step_node["duration"]
        step_node["slack"] = max(0, step_node["ls"] - step_node["es"])
        step_node["is_critical"] = step_node["slack"] == 0

    return project_duration
    # Returns the computed result to the caller.
# End of _calculate_schedule


def _render_empty_pert_svg() -> str:
# Defines the _render_empty_pert_svg function.
    """Return a small placeholder diagram when a workflow has no steps."""
    return (
    # Returns the computed result to the caller.
        '<svg viewBox="0 0 540 120" class="pert-svg" xmlns="http://www.w3.org/2000/svg">'
        '<rect x="0.5" y="0.5" width="539" height="119" rx="8" '
        'fill="#ffffff" stroke="#cbd5e1" stroke-width="1"/>'
        '<text x="270" y="64" fill="#475569" font-size="12" text-anchor="middle">'
        "No steps defined for this workflow"
        "</text></svg>"
    )
    # Closes the surrounding data structure or expression.
# End of _render_empty_pert_svg


def _wrap_svg_label(value: str, max_chars: int = 20, max_lines: int = 2) -> List[str]:
# Defines the _wrap_svg_label function.
    """Wrap a label to fit a node, truncating excess text with an ellipsis.

    ``max_chars`` limits each line, while ``max_lines`` limits the number of
    displayed lines.
    """
    words = value.split()
    # Stores the computed value in words.
    lines: List[str] = []
    # Continues the surrounding application logic.
    current = ""
    for word in words:
    # Iterates over items from the specified collection.
        candidate = f"{current} {word}".strip()
        # Stores the computed value in candidate.
        if current and len(candidate) > max_chars:
        # Checks whether the condition is true before running this branch.
            lines.append(current)
            # Calls lines.append and processes the operation.
            current = word
            # Stores the computed value in current.
        else:
        # Runs when none of the preceding branches match.
            current = candidate
            # Stores the computed value in current.
    if current:
    # Checks whether the condition is true before running this branch.
        lines.append(current)
        # Calls lines.append and processes the operation.

    if len(lines) > max_lines:
    # Checks whether the condition is true before running this branch.
        lines = lines[:max_lines]
        # Stores the computed value in lines.
        last_line = lines[-1]
        # Stores the computed value in last_line.
        lines[-1] = f"{last_line[:max_chars - 3].rstrip()}..."
        # Stores the computed value in lines[-1].
    else:
    # Runs when none of the preceding branches match.
        lines = [
        # Stores the computed value in lines.
            line if len(line) <= max_chars else f"{line[:max_chars - 3].rstrip()}..."
            # Continues the surrounding application logic.
            for line in lines
            # Iterates over items from the specified collection.
        ]
        # Closes the surrounding data structure or expression.
    return lines
    # Returns the computed result to the caller.
# End of _wrap_svg_label


def render_pert_svg(
# Defines the render_pert_svg function.
    ordered_nodes: List[NetworkNode],
    # Continues constructing the data structure or argument list.
    edges: List[DependencyEdge],
    # Continues constructing the data structure or argument list.
    project_duration: int,
    # Continues constructing the data structure or argument list.
    critical_path: List[str],
    # Continues constructing the data structure or argument list.
) -> str:
# Continues constructing the data structure or argument list.
    """Render the dependency network as accessible SVG markup.

    Nodes must include ``step_id``, ``step_name``, ``duration``, ``slack``, and
    ``is_critical``. Each edge contains ``from`` and ``to`` step codes. Nodes
    are laid out left-to-right in dependency order; long edges route around
    the row. Arrows, accessible node labels, and a status legend are then
    added to the SVG.
    """
    node_by_code = {node["step_id"]: node for node in ordered_nodes}
    predecessors_by_code: Dict[str, List[str]] = defaultdict(list)
    # Continues the surrounding application logic.
    for edge in edges:
    # Iterates over items from the specified collection.
        predecessors_by_code[edge["to"]].append(edge["from"])
    # Lay nodes out in dependency order on one horizontal row.
    node_index = {node["step_id"]: index for index, node in enumerate(ordered_nodes)}
    node_width = 120
    # Stores the computed value in node_width.
    node_height = 120
    # Stores the computed value in node_height.
    outgoing_edges: Dict[str, List[DependencyEdge]] = defaultdict(list)
    # Continues the surrounding application logic.
    incoming_edges: Dict[str, List[DependencyEdge]] = defaultdict(list)
    # Continues the surrounding application logic.
    for edge in edges:
    # Iterates over items from the specified collection.
        outgoing_edges[edge["from"]].append(edge)
        incoming_edges[edge["to"]].append(edge)

    long_edges = sorted(
        (
            edge for edge in edges
            if node_index[edge["to"]] > node_index[edge["from"]] + 1
        ),
        key=lambda edge: (node_index[edge["from"]], node_index[edge["to"]]),
    )
    long_edges_by_source: Dict[str, List[DependencyEdge]] = defaultdict(list)
    long_edges_by_target: Dict[str, List[DependencyEdge]] = defaultdict(list)
    for edge in long_edges:
        long_edges_by_source[edge["from"]].append(edge)
        long_edges_by_target[edge["to"]].append(edge)

    max_long_routes = max(
        max((len(group) for group in long_edges_by_source.values()), default=0),
        max((len(group) for group in long_edges_by_target.values()), default=0),
    )
    column_spacing = max(250, node_width + 40 + max_long_routes * 14)
    # Stores the computed value in column_spacing.
    horizontal_margin = 32
    # Stores the computed value in horizontal_margin.
    legend_height = 54
    # Stores the computed value in legend_height.
    gap_width = column_spacing - node_width

    crossing_neighbors: Dict[Tuple[str, str], Set[Tuple[str, str]]] = {
        (edge["from"], edge["to"]): set() for edge in long_edges
    }
    for edge_index, edge in enumerate(long_edges):
        source_index = node_index[edge["from"]]
        target_index = node_index[edge["to"]]
        for other in long_edges[edge_index + 1:]:
            other_source = node_index[other["from"]]
            other_target = node_index[other["to"]]
            if (
                source_index < other_source < target_index < other_target
                or other_source < source_index < other_target < target_index
            ):
                edge_key = (edge["from"], edge["to"])
                other_key = (other["from"], other["to"])
                crossing_neighbors[edge_key].add(other_key)
                crossing_neighbors[other_key].add(edge_key)

    route_sides: Dict[Tuple[str, str], str] = {}
    has_odd_conflict_cycle = False
    for edge_key in crossing_neighbors:
        if edge_key in route_sides:
            continue
        route_sides[edge_key] = "top"
        pending = [edge_key]
        while pending:
            current = pending.pop()
            next_side = "bottom" if route_sides[current] == "top" else "top"
            for neighbor in sorted(crossing_neighbors[current]):
                if neighbor not in route_sides:
                    route_sides[neighbor] = next_side
                    pending.append(neighbor)
                elif route_sides[neighbor] != next_side:
                    has_odd_conflict_cycle = True

    if has_odd_conflict_cycle:
        route_sides.clear()
        for edge_key in sorted(
            crossing_neighbors,
            key=lambda key: (-len(crossing_neighbors[key]), key),
        ):
            top_conflicts = sum(
                route_sides.get(neighbor) == "top"
                for neighbor in crossing_neighbors[edge_key]
            )
            bottom_conflicts = sum(
                route_sides.get(neighbor) == "bottom"
                for neighbor in crossing_neighbors[edge_key]
            )
            route_sides[edge_key] = (
                "top" if top_conflicts <= bottom_conflicts else "bottom"
            )

    long_routes: Dict[Tuple[str, str], Tuple[str, int]] = {}
    route_counts = {"top": 0, "bottom": 0}
    for edge in sorted(
        long_edges,
        key=lambda item: (
            node_index[item["to"]] - node_index[item["from"]],
            node_index[item["from"]],
            node_index[item["to"]],
        ),
    ):
        edge_key = (edge["from"], edge["to"])
        side = route_sides[edge_key]
        long_routes[edge_key] = (side, route_counts[side])
        route_counts[side] += 1

    source_lane_x: Dict[Tuple[str, str], float] = {}
    target_lane_x: Dict[Tuple[str, str], float] = {}
    for source_code, source_edges in long_edges_by_source.items():
        source_edges.sort(
            key=lambda edge: (
                long_routes[(edge["from"], edge["to"])][0],
                -long_routes[(edge["from"], edge["to"])][1],
            )
        )
        source_right = horizontal_margin + node_index[source_code] * column_spacing + node_width
        for lane_index, edge in enumerate(source_edges):
            source_lane_x[(edge["from"], edge["to"])] = source_right + 10 + (
                (lane_index + 1) * (gap_width - 20) / (len(source_edges) + 1)
            )
    for target_code, target_edges in long_edges_by_target.items():
        target_edges.sort(
            key=lambda edge: (
                long_routes[(edge["from"], edge["to"])][0],
                -long_routes[(edge["from"], edge["to"])][1],
            )
        )
        target_left = horizontal_margin + node_index[target_code] * column_spacing
        for lane_index, edge in enumerate(target_edges):
            target_lane_x[(edge["from"], edge["to"])] = target_left - 10 - (
                (lane_index + 1) * (gap_width - 20) / (len(target_edges) + 1)
            )

    node_top = 30 + route_counts["top"] * 24
    bottom_margin = 30 + route_counts["bottom"] * 24
    graph_height = node_top + node_height + bottom_margin
    width = max(
    # Stores the computed value in width.
        620,
        # Continues constructing the data structure or argument list.
        horizontal_margin * 2 + node_width + (len(ordered_nodes) - 1) * column_spacing,
        # Continues constructing the data structure or argument list.
    )
    # Closes the surrounding data structure or expression.
    height = graph_height + legend_height
    # Stores the computed value in height.
    coords: Dict[str, Coordinate] = {}
    # Continues the surrounding application logic.

    node_center_y = node_top + node_height / 2
    for index, node in enumerate(ordered_nodes):
        coords[node["step_id"]] = (
            horizontal_margin + node_width / 2 + index * column_spacing,
            node_center_y,
        )

    def assign_ports(
    # Defines the assign_ports function.
        edge_groups: Dict[str, List[DependencyEdge]],
        # Continues constructing the data structure or argument list.
        neighbor_key: str,
        # Continues constructing the data structure or argument list.
    ) -> Dict[Tuple[str, str], float]:
    # Continues constructing the data structure or argument list.
        """Spread edge connection points evenly along each node's side."""
        ports: Dict[Tuple[str, str], float] = {}
        # Continues the surrounding application logic.
        for code, connected_edges in edge_groups.items():
        # Iterates over items from the specified collection.
            def port_order(edge: DependencyEdge) -> Tuple[int, int]:
                route = long_routes.get((edge["from"], edge["to"]))
                if route:
                    side_order = 0 if route[0] == "top" else 2
                    route_order = -route[1] if route[0] == "top" else route[1]
                    return side_order, route_order
                return 1, node_index[edge[neighbor_key]]

            connected_edges.sort(key=port_order)
            # Calls connected_edges.sort and processes the operation.
            route_counts_by_group = {
                "top": sum(
                    1 for edge in connected_edges
                    if long_routes.get((edge["from"], edge["to"]), (None, 0))[0] == "top"
                ),
                "direct": sum(
                    1 for edge in connected_edges
                    if (edge["from"], edge["to"]) not in long_routes
                ),
                "bottom": sum(
                    1 for edge in connected_edges
                    if long_routes.get((edge["from"], edge["to"]), (None, 0))[0] == "bottom"
                ),
            }
            route_indices = {"top": 0, "direct": 0, "bottom": 0}
            for edge in connected_edges:
            # Iterates over items from the specified collection.
                route = long_routes.get((edge["from"], edge["to"]))
                group = route[0] if route else "direct"
                index = route_indices[group]
                route_indices[group] += 1
                count = route_counts_by_group[group]
                if group == "top":
                    offset = -24 + 12 * index / max(1, count - 1)
                elif group == "bottom":
                    offset = 12 + 12 * index / max(1, count - 1)
                else:
                    offset = 0 if count == 1 else -6 + 12 * index / (count - 1)
                # Stores the computed value in offset.
                ports[(edge["from"], edge["to"])] = coords[code][1] + offset
        return ports
        # Returns the computed result to the caller.
    # End of assign_ports

    source_ports = assign_ports(outgoing_edges, "to")
    target_ports = assign_ports(incoming_edges, "from")

    # Prepare shared colors and the SVG document header.
    cp_label = " → ".join(critical_path) if critical_path else "N/A"
    step_line_colors = {
    # Stores the computed value in step_line_colors.
        node["step_id"]: (
            _STEP_LINE_PALETTE[index]
            # Continues the surrounding application logic.
            if index < len(_STEP_LINE_PALETTE)
            # Checks whether the condition is true before running this branch.
            else (
            # Calls else and processes the operation.
                f"hsl({((index - len(_STEP_LINE_PALETTE)) * 137.508) % 360:.1f}, "
                # Continues the surrounding application logic.
                "72%, 36%)"
            )
            # Closes the surrounding data structure or expression.
        )
        # Closes the surrounding data structure or expression.
        for index, node in enumerate(ordered_nodes)
        # Iterates over items from the specified collection.
    }
    # Closes the surrounding data structure or expression.
    status_colors = {
        "pending": "#475569",
        "completed": "#166534",
        "in progress": "#1d4ed8",
    }
    status_fill_colors = {
        "pending": "#cbd5e1",
        "completed": "#86efac",
        "in progress": "#93c5fd",
    }

    def normalize_status(raw_status: Any) -> str:
        status = str(raw_status or "Pending").strip().lower().replace("_", " ")
        if status in {"completed", "complete", "done", "verified"}:
            return "completed"
        if status in {"in progress", "inprogress", "active", "running", "started"}:
            return "in progress"
        return "pending"
    parts: List[str] = [
    # Continues the surrounding application logic.
        f'<svg width="{int(width)}" height="{int(height)}" viewBox="0 0 {int(width)} {int(height)}" '
        # Continues the surrounding application logic.
        f'class="pert-svg" role="img" '
        # Continues the surrounding application logic.
        f'aria-label="PERT dependency network. Critical path: {escape(cp_label)}. '
        # Continues the surrounding application logic.
        f'Total duration: {project_duration} days." xmlns="http://www.w3.org/2000/svg">',
        # Continues constructing the data structure or argument list.
        f'<rect x="0.5" y="0.5" width="{int(width) - 1}" height="{int(height) - 1}" rx="8" '
        f'fill="#ffffff" stroke="#cbd5e1" stroke-width="1"/>',
        # Continues constructing the data structure or argument list.
    ]
    # Closes the surrounding data structure or expression.

    # Route long dependencies around the row and keep all nodes above their paths.
    arrowheads: List[str] = []
    for edge in edges:
        source_code, target_code = edge["from"], edge["to"]
        source_x, _ = coords[source_code]
        target_x, _ = coords[target_code]
        source_node = node_by_code[source_code]
        target_node = node_by_code[target_code]
        is_critical = source_node["is_critical"] and target_node["is_critical"]
        start_x = source_x + node_width / 2
        arrow_tip_x = target_x - node_width / 2 - 3
        arrow_base_x = arrow_tip_x - 10
        source_y = source_ports[(source_code, target_code)]
        target_y = target_ports[(source_code, target_code)]
        color = step_line_colors[source_code]
        edge_width = "2.6" if is_critical else "1.8"
        route = long_routes.get((source_code, target_code))

        if route:
            side, lane_index = route
            route_y = (
                node_top - 10 - lane_index * 24
                if side == "top"
                else node_top + node_height + 10 + lane_index * 24
            )
            path_data = (
                f"M {start_x:.1f} {source_y:.1f} "
                f"H {source_lane_x[(source_code, target_code)]:.1f} "
                f"V {route_y:.1f} "
                f"H {target_lane_x[(source_code, target_code)]:.1f} "
                f"V {target_y:.1f} H {arrow_base_x:.1f}"
            )
        else:
            next_node_left = target_x - node_width / 2
            lane_x = (start_x + next_node_left) / 2
            path_data = (
                f"M {start_x:.1f} {source_y:.1f} "
                f"H {lane_x:.1f} V {target_y:.1f} H {arrow_base_x:.1f}"
            )

        parts.append(
            f'<g><title>{escape(source_node["step_name"])} → '
            f'{escape(target_node["step_name"])}</title>'
            f'<path d="{path_data}" fill="none" stroke="{color}" '
            f'stroke-width="{edge_width}"/></g>'
        )
        arrowheads.append(
            f'<path d="M {arrow_base_x:.1f} {target_y - 6:.1f} '
            f'L {arrow_tip_x:.1f} {target_y:.1f} '
            f'L {arrow_base_x:.1f} {target_y + 6:.1f} Z" fill="{color}">'
            f'<title>{escape(source_node["step_name"])} → '
            f'{escape(target_node["step_name"])}</title></path>'
        )

    parts.extend(arrowheads)
    # Draw each step node with its schedule details and accessible metadata.
    for node in ordered_nodes:
    # Iterates over items from the specified collection.
        step_code = node["step_id"]
        center_x, center_y = coords[step_code]
        # Continues the surrounding application logic.
        stroke = step_line_colors[step_code]
        # Stores the computed value in stroke.
        stroke_width = "3" if node["is_critical"] else "2"
        status_key = normalize_status(node.get("status"))
        fill = status_fill_colors[status_key]
        label_lines = _wrap_svg_label(node["step_name"], max_chars=14, max_lines=2)
        duration_label = (
        # Stores the computed value in duration_label.
            f'{node["duration"]} day'
            if node["duration"] == 1
            else f'{node["duration"]} days'
        )
        # Closes the surrounding data structure or expression.
        text_lines = label_lines + [
        # Stores the computed value in text_lines.
            f'{duration_label} · Slack: {node["slack"]} days'
        ]
        # Closes the surrounding data structure or expression.
        line_height = 13
        # Stores the computed value in line_height.
        first_text_y = center_y - (len(text_lines) - 1) * line_height / 2 + 4
        # Stores the computed value in first_text_y.
        dependency_labels = [
        # Stores the computed value in dependency_labels.
            f'{predecessor}: {node_by_code[predecessor]["step_name"]}'
            for predecessor in predecessors_by_code[step_code]
            # Iterates over items from the specified collection.
        ]
        # Closes the surrounding data structure or expression.
        dependency_text = json.dumps(dependency_labels, ensure_ascii=False)
        # Stores the computed value in dependency_text.
        parts.append(
        # Calls parts.append and processes the operation.
            f'<g class="pert-step-node" role="button" tabindex="0" '
            # Continues the surrounding application logic.
            f'data-step-id="{escape(step_code, quote=True)}" '
            # Continues the surrounding application logic.
            f'data-step-name="{escape(node["step_name"], quote=True)}" '
            f'data-step-dependencies="{escape(dependency_text, quote=True)}" '
            f'data-step-status="{escape(status_key, quote=True)}" '
            # Continues the surrounding application logic.
            f'aria-label="Show dependencies for {escape(step_code)}: '
            # Continues the surrounding application logic.
            f'{escape(node["step_name"])}">'
        )
        # Closes the surrounding data structure or expression.
        parts.append(
        # Calls parts.append and processes the operation.
            f'<title>{escape(node["step_name"])}: {node["duration"]} days · '
            f'Slack: {node["slack"]} days</title>'
            f'<circle cx="{center_x:.1f}" cy="{center_y:.1f}" r="{node_width / 2:.1f}" fill="{fill}" '
            # Continues the surrounding application logic.
            f'stroke="{stroke}" stroke-width="{stroke_width}"/>'
            # Continues the surrounding application logic.
            f'<text x="{center_x:.1f}" y="{first_text_y:.1f}" fill="#0f172a" '
            # Continues the surrounding application logic.
            'font-size="10" font-weight="600" text-anchor="middle">'
        )
        # Closes the surrounding data structure or expression.
        for line_index, line in enumerate(text_lines):
        # Iterates over items from the specified collection.
            if line_index:
            # Checks whether the condition is true before running this branch.
                parts.append(f'<tspan x="{center_x:.1f}" dy="{line_height}">')
                # Calls parts.append and processes the operation.
            else:
            # Runs when none of the preceding branches match.
                parts.append("<tspan>")
            parts.append(f"{escape(line)}</tspan>")
            # Calls parts.append and processes the operation.
        parts.append("</text>")
        parts.append("</g>")

    # Add the status key and total project duration to the bottom of the diagram.
    legend_y = height - 23
    # Stores the computed value in legend_y.
    legend = [
    # Stores the computed value in legend.
        (status_colors["completed"], "Completed"),
        (status_colors["in progress"], "In progress"),
        (status_colors["pending"], "Pending"),
    ]
    # Closes the surrounding data structure or expression.
    legend_x = 24
    # Stores the computed value in legend_x.
    for color, label in legend:
    # Iterates over items from the specified collection.
        parts.append(
        # Calls parts.append and processes the operation.
            f'<circle cx="{legend_x}" cy="{legend_y}" r="4" fill="{color}"/>'
            # Continues the surrounding application logic.
            f'<text x="{legend_x + 8}" y="{legend_y + 3}" fill="#475569" '
            # Continues the surrounding application logic.
            f'font-size="10">{escape(label)}</text>'
            # Continues the surrounding application logic.
        )
        # Closes the surrounding data structure or expression.
        legend_x += 122 if label == "In progress" else 112
    parts.append(
    # Calls parts.append and processes the operation.
        f'<text x="{width - 18}" y="{legend_y + 3}" fill="#334155" font-size="10" '
        # Continues the surrounding application logic.
        f'font-weight="600" text-anchor="end">Total duration: {project_duration} days</text>'
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.
    parts.append("</svg>")
    return "".join(parts)
# End of render_pert_svg