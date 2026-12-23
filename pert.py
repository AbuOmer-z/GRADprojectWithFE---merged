"""Calculate workflow critical paths and dependency networks for PERT schedule analytics."""

# ==============================================================================
# PERT / PRECEDENCE DIAGRAM & CRITICAL PATH GENERATOR
# ==============================================================================
from collections import deque
from typing import Any, Dict, List, Tuple


StepData = Dict[str, Any]
NetworkNode = Dict[str, Any]
DependencyEdge = Dict[str, str]
PertResult = Dict[str, Any]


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
    """Build a dependency network and calculate its PERT schedule.

    Returns structured nodes/edges only; the browser renders the diagram.
    """
    if not steps:
        return {
            "nodes": [],
            "edges": [],
            "critical_path": [],
            "project_duration_days": 0,
        }

    nodes, alias_to_code = _build_nodes(steps)
    edges = _resolve_dependencies(steps, nodes, alias_to_code)
    ordered_codes = _topological_order(nodes)
    project_duration = _calculate_schedule(nodes, ordered_codes)

    ordered_nodes = [nodes[step_code] for step_code in ordered_codes]
    critical_path = [
        step_code for step_code in ordered_codes if nodes[step_code]["is_critical"]
    ]

    return {
        "nodes": ordered_nodes,
        "edges": edges,
        "critical_path": critical_path,
        "project_duration_days": project_duration,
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
