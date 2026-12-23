"""Build task dependency networks and calculate PERT schedule analytics."""

import math
# Imports the math module for ceiling-based day rounding.
from collections import defaultdict, deque
# Imports defaultdict, deque from the collections module.
from typing import Any, Dict, List, Set, cast
# Imports Any, Dict, List, Set, cast from the typing module.

from fastapi import APIRouter, Depends, HTTPException
# Imports APIRouter, Depends, HTTPException from the fastapi module.
from sqlalchemy.orm import Session
# Imports Session from the sqlalchemy.orm module.

from database import (
# Imports ( from the database module.
    ActivityModel,
    # Continues constructing the data structure or argument list.
    StepDependencyModel,
    # Continues constructing the data structure or argument list.
    StepModel,
    # Continues constructing the data structure or argument list.
    TaskModel,
    # Continues constructing the data structure or argument list.
    get_db,
    # Continues constructing the data structure or argument list.
)
# Closes the surrounding data structure or expression.

router = APIRouter(prefix="/pert", tags=["PERT Network & Critical Path Analytics"])


@router.get("/task/{task_id}")
def get_task_pert_network(task_id: int, db: Session = Depends(get_db)):
# Defines the get_task_pert_network function.
    """Calculate schedule dates, slack, critical steps, and edges for a task."""
    task = db.query(TaskModel).filter(TaskModel.Task_Id == task_id).first()
    # Stores the computed value in task.
    if not task:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found.")
        # Raises an exception to report an error.

    steps: List[StepModel] = (
    # Continues the surrounding application logic.
        db.query(StepModel)
        # Calls db.query and processes the operation.
        .filter(StepModel.Task_Id == task_id)
        # Continues the surrounding application logic.
        .order_by(StepModel.STEP_ID.asc())
        # Continues the surrounding application logic.
        .all()
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.
    if not steps:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail=f"No steps found for Task {task_id}.")
        # Raises an exception to report an error.

    # Extract pure Python primitives so Pylance sees int/str rather than Column[...]
    step_ids: List[int] = [int(cast(int, step.STEP_ID)) for step in steps]
    # Continues the surrounding application logic.
    step_name_map: Dict[int, str] = {
    # Continues the surrounding application logic.
        int(cast(int, step.STEP_ID)): str(cast(str, step.Step_Name)) for step in steps
        # Calls int and processes the operation.
    }
    # Closes the surrounding data structure or expression.
    duration_map: Dict[int, int] = {
    # Continues the surrounding application logic.
        int(cast(int, step.STEP_ID)): max(int(cast(int, step.Duration) or 1), 1)
        # Calls int and processes the operation.
        for step in steps
        # Iterates over items from the specified collection.
    }
    # Closes the surrounding data structure or expression.
    # Actual elapsed days from completed activities feed the schedule calc.
    latest_activities = (
        db.query(ActivityModel)
        .filter(ActivityModel.Task_Id == task_id)
        .order_by(ActivityModel.Activity_Id.desc())
        .all()
    )
    status_by_step: Dict[int, str] = {}
    actual_duration_map: Dict[int, int] = {}
    for activity in latest_activities:
        step_id = int(cast(int, activity.Step_Id))
        if step_id not in status_by_step:
            raw_status = activity.Status
            status_by_step[step_id] = (
                str(cast(str, raw_status)) if raw_status is not None else "Scheduled"
            )
        # Newest-first order means the first match is the latest finished run.
        if (
            step_id not in actual_duration_map
            and activity.Status in ("Completed", "Done")
            and activity.Start is not None
            and activity.End is not None
        ):
            elapsed_seconds = (activity.End - activity.Start).total_seconds()
            actual_duration_map[step_id] = max(1, math.ceil(elapsed_seconds / 86400))
    # Completed steps schedule by real elapsed days; others use the plan.
    effective_duration_map: Dict[int, int] = {
        step_id: actual_duration_map.get(step_id, duration_map[step_id])
        for step_id in step_ids
    }
    name_to_id: Dict[str, int] = {
    # Continues the surrounding application logic.
        str(cast(str, step.Step_Name)).strip().lower(): int(cast(int, step.STEP_ID))
        # Calls str and processes the operation.
        for step in steps
        # Iterates over items from the specified collection.
    }
    # Closes the surrounding data structure or expression.
    index_to_id: Dict[str, int] = {
    # Continues the surrounding application logic.
        str(step_index + 1): int(cast(int, step.STEP_ID))
        # Calls str and processes the operation.
        for step_index, step in enumerate(steps)
        # Iterates over items from the specified collection.
    }
    # Closes the surrounding data structure or expression.

    # 1. Load normalized edges from Step_Dependency
    dep_rows = (
    # Stores the computed value in dep_rows.
        db.query(StepDependencyModel)
        # Calls db.query and processes the operation.
        .filter(StepDependencyModel.Step_Id.in_(step_ids))
        # Continues the surrounding application logic.
        .all()
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.

    predecessors: Dict[int, Set[int]] = {step_id: set() for step_id in step_ids}
    # Continues the surrounding application logic.
    successors: Dict[int, Set[int]] = {step_id: set() for step_id in step_ids}
    # Continues the surrounding application logic.

    for dependency in dep_rows:
    # Iterates over items from the specified collection.
        predecessor_id = int(cast(int, dependency.Depends_On_Step_Id))
        # Stores the computed value in predecessor_id.
        step_id = int(cast(int, dependency.Step_Id))
        # Stores the computed value in step_id.
        if predecessor_id in predecessors and step_id in predecessors and predecessor_id != step_id:
        # Checks whether the condition is true before running this branch.
            predecessors[step_id].add(predecessor_id)
            # Continues the surrounding application logic.
            successors[predecessor_id].add(step_id)
            # Continues the surrounding application logic.

    # Fallback: if Step_Dependency has no rows for an unmigrated task, parse Step.Dependencies text
    if not dep_rows:
    # Checks whether the condition is true before running this branch.
        for step in steps:
        # Iterates over items from the specified collection.
            step_id = int(cast(int, step.STEP_ID))
            # Stores the computed value in step_id.
            raw_dependencies = getattr(step, "Dependencies", None)
            dependency_text = str(
            # Stores the computed value in dependency_text.
                cast(str, raw_dependencies) if raw_dependencies is not None else ""
            ).strip()
            # Continues the surrounding application logic.
            if not dependency_text or dependency_text.lower() in {"none", "null", "n/a"}:
                continue
                # Skips to the next iteration of the current loop.
            for dependency_label in dependency_text.split(","):
                normalized_label = dependency_label.strip().lower()
                # Stores the computed value in normalized_label.
                predecessor_id = name_to_id.get(normalized_label) or index_to_id.get(normalized_label)
                # Stores the computed value in predecessor_id.
                if (
                # Checks whether the condition is true before running this branch.
                    predecessor_id is None
                    # Continues the surrounding application logic.
                    and normalized_label.isdigit()
                    # Continues the surrounding application logic.
                    and int(normalized_label) in predecessors
                    # Continues the surrounding application logic.
                ):
                # Continues constructing the data structure or argument list.
                    predecessor_id = int(normalized_label)
                    # Stores the computed value in predecessor_id.
                if predecessor_id is not None and predecessor_id != step_id:
                # Checks whether the condition is true before running this branch.
                    predecessors[step_id].add(predecessor_id)
                    # Continues the surrounding application logic.
                    successors[predecessor_id].add(step_id)
                    # Continues the surrounding application logic.

    # 2. Kahn's Topological Sort (rejects cycles)
    in_degree: Dict[int, int] = {
    # Continues the surrounding application logic.
        step_id: len(predecessors[step_id]) for step_id in step_ids
        # Continues the surrounding application logic.
    }
    # Closes the surrounding data structure or expression.
    queue: deque[int] = deque(
    # Continues the surrounding application logic.
        step_id for step_id in step_ids if in_degree[step_id] == 0
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.
    topo_order: List[int] = []
    # Continues the surrounding application logic.

    while queue:
    # Repeats this block while the condition remains true.
        current_step_id = queue.popleft()
        # Stores the computed value in current_step_id.
        topo_order.append(current_step_id)
        # Calls topo_order.append and processes the operation.
        for successor_id in sorted(successors[current_step_id]):
        # Iterates over items from the specified collection.
            in_degree[successor_id] -= 1
            # Updates in_degree[successor_id] using the current operation.
            if in_degree[successor_id] == 0:
            # Checks whether the condition is true before running this branch.
                queue.append(successor_id)
                # Calls queue.append and processes the operation.

    if len(topo_order) != len(step_ids):
    # Checks whether the condition is true before running this branch.
        raise HTTPException(
        # Raises an exception to report an error.
            status_code=400,
            # Stores the computed value in status_code.
            detail="Circular dependency detected in task steps; PERT requires a DAG.",
        )
        # Closes the surrounding data structure or expression.

    # 3. Forward Pass (ES, EF) and visual column depth (layer)
    earliest_start: Dict[int, int] = {}
    # Continues the surrounding application logic.
    earliest_finish: Dict[int, int] = {}
    # Continues the surrounding application logic.
    layer_by_step: Dict[int, int] = {}
    # Continues the surrounding application logic.

    for step_id in topo_order:
    # Iterates over items from the specified collection.
        if not predecessors[step_id]:
        # Checks whether the condition is true before running this branch.
            earliest_start[step_id] = 0
            # Stores the computed value in earliest_start[step_id].
            layer_by_step[step_id] = 0
            # Stores the computed value in layer_by_step[step_id].
        else:
        # Runs when none of the preceding branches match.
            earliest_start[step_id] = max(
            # Stores the computed value in earliest_start[step_id].
                earliest_finish[predecessor_id]
                # Continues the surrounding application logic.
                for predecessor_id in predecessors[step_id]
                # Iterates over items from the specified collection.
            )
            # Closes the surrounding data structure or expression.
            layer_by_step[step_id] = max(
            # Stores the computed value in layer_by_step[step_id].
                layer_by_step[predecessor_id]
                # Continues the surrounding application logic.
                for predecessor_id in predecessors[step_id]
                # Iterates over items from the specified collection.
            ) + 1
            # Continues the surrounding application logic.
        earliest_finish[step_id] = earliest_start[step_id] + effective_duration_map[step_id]
        # Stores the computed value in earliest_finish[step_id].

    total_duration: int = max(earliest_finish.values()) if earliest_finish else 0
    # Continues the surrounding application logic.

    # Backward pass calculates latest allowed times and schedule slack.
    latest_start: Dict[int, int] = {}
    # Continues the surrounding application logic.
    latest_finish: Dict[int, int] = {}
    # Continues the surrounding application logic.

    for step_id in reversed(topo_order):
    # Iterates over items from the specified collection.
        if not successors[step_id]:
        # Checks whether the condition is true before running this branch.
            latest_finish[step_id] = total_duration
            # Stores the computed value in latest_finish[step_id].
        else:
        # Runs when none of the preceding branches match.
            latest_finish[step_id] = min(
            # Stores the computed value in latest_finish[step_id].
                latest_start[successor_id]
                # Continues the surrounding application logic.
                for successor_id in successors[step_id]
                # Iterates over items from the specified collection.
            )
            # Closes the surrounding data structure or expression.
        latest_start[step_id] = latest_finish[step_id] - effective_duration_map[step_id]
        # Stores the computed value in latest_start[step_id].

    slack_by_step: Dict[int, int] = {
    # Continues the surrounding application logic.
        step_id: latest_start[step_id] - earliest_start[step_id]
        # Continues the surrounding application logic.
        for step_id in step_ids
        # Iterates over items from the specified collection.
    }
    # Closes the surrounding data structure or expression.
    critical_step_ids: List[int] = [
    # Continues the surrounding application logic.
        step_id for step_id in topo_order if slack_by_step[step_id] == 0
        # Continues the surrounding application logic.
    ]
    # Closes the surrounding data structure or expression.

    # 5. Assign visual lanes within each column and build nodes + edges
    layer_counts: Dict[int, int] = defaultdict(int)
    # Continues the surrounding application logic.
    nodes: List[Dict[str, Any]] = []
    # Continues the surrounding application logic.
    for step_id in topo_order:
    # Iterates over items from the specified collection.
        layer = layer_by_step[step_id]
        # Stores the computed value in layer.
        row_lane = layer_counts[layer]
        # Stores the computed value in row_lane.
        layer_counts[layer] += 1
        # Updates layer_counts[layer] using the current operation.
        nodes.append(
        # Calls nodes.append and processes the operation.
            {
            # Continues constructing the data structure or argument list.
                "step_id": step_id,
                "step_name": step_name_map[step_id],
                "duration": effective_duration_map[step_id],
                "planned_duration": duration_map[step_id],
                "actual_duration": actual_duration_map.get(step_id),
                "dependencies": [
                    step_name_map[predecessor_id]
                    # Continues the surrounding application logic.
                    for predecessor_id in sorted(predecessors[step_id])
                    # Iterates over items from the specified collection.
                ],
                # Continues constructing the data structure or argument list.
                "es": earliest_start[step_id],
                "ef": earliest_finish[step_id],
                "ls": latest_start[step_id],
                "lf": latest_finish[step_id],
                "slack": slack_by_step[step_id],
                "is_critical": slack_by_step[step_id] == 0,
                "layer": layer,
                "lane": row_lane,
                "status": status_by_step.get(step_id, "Blueprint Only"),
            }
            # Closes the surrounding data structure or expression.
        )
        # Closes the surrounding data structure or expression.

    edges: List[Dict[str, Any]] = []
    # Continues the surrounding application logic.
    for predecessor_id in topo_order:
    # Iterates over items from the specified collection.
        for successor_id in sorted(successors[predecessor_id]):
        # Iterates over items from the specified collection.
            is_critical_edge = (
            # Stores the computed value in is_critical_edge.
                slack_by_step[predecessor_id] == 0
                # Stores the computed value in slack_by_step[predecessor_id].
                and slack_by_step[successor_id] == 0
                # Continues the surrounding application logic.
                and earliest_finish[predecessor_id] == earliest_start[successor_id]
                # Continues the surrounding application logic.
            )
            # Closes the surrounding data structure or expression.
            edges.append(
            # Calls edges.append and processes the operation.
                {
                # Continues constructing the data structure or argument list.
                    "from": predecessor_id,
                    "to": successor_id,
                    "is_critical": is_critical_edge,
                }
                # Closes the surrounding data structure or expression.
            )
            # Closes the surrounding data structure or expression.

    return {
    # Returns the computed result to the caller.
        "task_id": int(cast(int, task.Task_Id)),
        "task_name": str(cast(str, task.task_name)),
        "total_duration": total_duration,
        "critical_path_step_ids": critical_step_ids,
        "nodes": nodes,
        "edges": edges,
    }
    # Closes the surrounding data structure or expression.
# End of get_task_pert_network