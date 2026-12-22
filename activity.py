"""Create workflow task instances and their step activities from blueprints."""

from fastapi import APIRouter, Depends, HTTPException, status
# Imports APIRouter, Depends, HTTPException, status from the fastapi module.
from sqlalchemy.orm import Session
# Imports Session from the sqlalchemy.orm module.
from pydantic import BaseModel, Field
# Imports BaseModel, Field from the pydantic module.
from typing import List, Literal
# Imports List, Literal from the typing module.
from datetime import date, datetime, time, timedelta, timezone
# Imports date, datetime, time, timedelta, timezone from the datetime module.

from database import get_db, get_acting_ceo
# Imports get_db and get_acting_ceo from the database module.
from database import EmployeeModel, TaskModel, StepModel, ActivityModel, AssignmentModel, sync_step_dependency_rows
# Imports EmployeeModel, TaskModel, StepModel, ActivityModel, AssignmentModel from the database module.
from notifications import create_task_assignment_notifications
# Imports create_task_assignment_notifications from the notifications module.
from sequential_generator import compute_pert_network
# Imports compute_pert_network from the sequential_generator module.
from audit_log import log_audit_event
# Imports log_audit_event from the audit_log module.

router = APIRouter(
# Stores the computed value in router.
    prefix="/activity",
    tags=["Operational Execution & Activity Spawning"]
)
# Closes the surrounding data structure or expression.


class EmployeeAssignment(BaseModel):
# Defines the EmployeeAssignment class.
    """Employee and role assigned to a launched task's activities."""

    employee_id: int
    # Continues the surrounding application logic.
    role: Literal["Supervisor", "Worker"] = "Worker"


class TaskStepAssignment(BaseModel):
# Defines the TaskStepAssignment class.
    """Employees assigned only to one blueprint step."""

    step_id: int = Field(..., description="Database step ID from the selected blueprint")
    employee_ids: List[int] = Field(default_factory=list, description="Employees assigned only to this step")
    assignments: List[EmployeeAssignment] = Field(
    # Continues the surrounding application logic.
        default_factory=list,
        # Stores the computed value in default_factory.
        description="Employees and explicit operational roles assigned only to this step",
    )
    # Closes the surrounding data structure or expression.


class TaskLaunchRequest(BaseModel):
# Defines the TaskLaunchRequest class.
    """Input fields required to create a live task from a blueprint."""

    task_id: int = Field(..., description="The ID of the existing task/blueprint to initialize activities for")
    task_name: str = Field(..., min_length=1, description="Name for the launched task instance")
    start_date: date = Field(..., description="The scheduled start date selected by the CEO")
    employee_ids: List[int] = Field(default_factory=list, description="Optional employee IDs to assign to every step")
    employee_assignments: List[EmployeeAssignment] = Field(
    # Continues the surrounding application logic.
        default_factory=list,
        # Stores the computed value in default_factory.
        description="Optional employees and explicit operational roles to assign to every step",
    )
    # Closes the surrounding data structure or expression.
    step_assignments: List[TaskStepAssignment] = Field(
    # Continues the surrounding application logic.
        default_factory=list,
        # Stores the computed value in default_factory.
        description="Optional employee IDs assigned only to selected blueprint steps",
    )
    # Closes the surrounding data structure or expression.


@router.post("/tasks/launch", status_code=status.HTTP_201_CREATED)
def launch_task_from_blueprint(
# Defines the launch_task_from_blueprint function.
    data: TaskLaunchRequest,
    # Continues constructing the data structure or argument list.
    authenticated_ceo: EmployeeModel = Depends(get_acting_ceo),
    # Continues constructing the data structure or argument list.
    db: Session = Depends(get_db),
    # Continues constructing the data structure or argument list.
):
# Continues constructing the data structure or argument list.
    """
    Create a live task and scheduled activities from an existing blueprint.

    The acting CEO is supplied by ``get_acting_ceo``. Optional task-wide
    and step-specific employee assignments are copied to the spawned activities.
    """
    if data.start_date < date.today():
    # Checks whether the condition is true before running this branch.
        raise HTTPException(
        # Raises an exception to report an error.
            status_code=400,
            # Stores the computed value in status_code.
            detail="Start date cannot be in the past. Choose today or a future date.",
        )
        # Closes the surrounding data structure or expression.

    task = db.query(TaskModel).filter(TaskModel.Task_Id == data.task_id).first()
    # Stores the computed value in task.
    if not task:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail="Blueprint not found.")
    if not task.Is_Blueprint:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=400, detail="The selected task is not a blueprint.")
    clean_task_name = data.task_name.strip()
    # Stores the computed value in clean_task_name.
    if not clean_task_name:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=400, detail="Task name cannot be empty.")

    task_steps = db.query(StepModel).filter(StepModel.Task_Id == task.Task_Id).order_by(StepModel.STEP_ID.asc()).all()
    # Stores the computed value in task_steps.
    if not task_steps:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=400, detail="This task contains no steps to initialize.")
    project_duration_days = compute_pert_network([
    # Stores the computed value in project_duration_days.
        {
        # Continues constructing the data structure or argument list.
            "step_id": f"STP-{step_index + 1:02d}",
            "step_name": step.Step_Name,
            "duration_days": max(step.Duration or 1, 1),
            "dependency": step.Dependencies or "",
        }
        # Closes the surrounding data structure or expression.
        for step_index, step in enumerate(task_steps)
        # Iterates over items from the specified collection.
    ])["project_duration_days"]
    scheduled_start = datetime.combine(data.start_date, time.min, tzinfo=timezone.utc)
    # Stores the computed value in scheduled_start.
    scheduled_end = data.start_date + timedelta(days=project_duration_days)
    # Stores the computed value in scheduled_end.

    task_step_ids = {step.STEP_ID for step in task_steps}
    # Stores the computed value in task_step_ids.
    step_employee_ids = {}
    # Stores the computed value in step_employee_ids.
    step_employee_roles = {}
    # Stores the computed value in step_employee_roles.
    for step_assignment in data.step_assignments:
    # Iterates over items from the specified collection.
        if step_assignment.step_id not in task_step_ids:
        # Checks whether the condition is true before running this branch.
            raise HTTPException(status_code=400, detail="A step assignment references a step outside this blueprint.")
        step_employee_ids.setdefault(step_assignment.step_id, set()).update(step_assignment.employee_ids)
        # Calls step_employee_ids.setdefault and processes the operation.
        for assignment in step_assignment.assignments:
        # Iterates over items from the specified collection.
            step_employee_ids.setdefault(step_assignment.step_id, set()).add(assignment.employee_id)
            # Calls step_employee_ids.setdefault and processes the operation.
            step_employee_roles.setdefault(step_assignment.step_id, {})[assignment.employee_id] = assignment.role
            # Calls step_employee_roles.setdefault and processes the operation.

    task_employee_roles = {
    # Stores the computed value in task_employee_roles.
        assignment.employee_id: assignment.role
        # Continues the surrounding application logic.
        for assignment in data.employee_assignments
        # Iterates over items from the specified collection.
    }
    # Closes the surrounding data structure or expression.
    all_employee_ids = set(data.employee_ids)
    # Stores the computed value in all_employee_ids.
    all_employee_ids.update(task_employee_roles)
    # Calls all_employee_ids.update and processes the operation.
    for employee_ids in step_employee_ids.values():
    # Iterates over items from the specified collection.
        all_employee_ids.update(employee_ids)
        # Calls all_employee_ids.update and processes the operation.
    employees = (
    # Stores the computed value in employees.
        db.query(EmployeeModel)
        # Calls db.query and processes the operation.
        .filter(EmployeeModel.EMP_ID.in_(all_employee_ids))
        # Continues the surrounding application logic.
        .all()
        # Continues the surrounding application logic.
        if all_employee_ids
        # Checks whether the condition is true before running this branch.
        else []
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.
    employees_by_id = {employee.EMP_ID: employee for employee in employees}
    # Stores the computed value in employees_by_id.
    missing_employee_ids = all_employee_ids.difference(employees_by_id)
    # Stores the computed value in missing_employee_ids.
    if missing_employee_ids:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail=f"Employee ID {min(missing_employee_ids)} not found.")
        # Raises an exception to report an error.

    try:
    # Starts guarded logic that may raise an exception.
        launched_task = TaskModel(
        # Stores the computed value in launched_task.
            task_name=clean_task_name,
            # Stores the computed value in Name.
            CEO_ID=authenticated_ceo.EMP_ID,
            # Stores the computed value in CEO_ID.
            Is_Blueprint=False,
            # Stores the computed value in Is_Blueprint.
        )
        # Closes the surrounding data structure or expression.
        db.add(launched_task)
        # Calls db.add and processes the operation.
        db.flush()
        # Calls db.flush and processes the operation.

        spawned_activities = []
        # Stores the computed value in spawned_activities.
        launched_steps = []
        assigned_employee_ids = set()
        # Stores the computed value in assigned_employee_ids.
        for step in task_steps:
        # Iterates over items from the specified collection.
            launched_step = StepModel(
            # Stores the computed value in launched_step.
                Step_Name=step.Step_Name,
                # Stores the computed value in Step_Name.
                Dependencies=step.Dependencies,
                # Stores the computed value in Dependencies.
                Duration=step.Duration,
                # Stores the computed value in Duration.
                Task_Id=launched_task.Task_Id,
                # Stores the computed value in Task_Id.
            )
            # Closes the surrounding data structure or expression.
            db.add(launched_step)
            # Calls db.add and processes the operation.
            launched_steps.append(launched_step)
            db.flush()
            # Calls db.flush and processes the operation.

            activity = ActivityModel(
            # Stores the computed value in activity.
                Task_Id=launched_task.Task_Id,
                # Stores the computed value in Task_Id.
                Step_Id=launched_step.STEP_ID,
                # Stores the computed value in Step_Id.
                Status="Scheduled",
                Start=scheduled_start,
                # Stores the computed value in Start.
            )
            # Closes the surrounding data structure or expression.
            db.add(activity)
            # Calls db.add and processes the operation.
            db.flush()
            # Calls db.flush and processes the operation.

            activity_employee_ids = set(data.employee_ids)
            # Stores the computed value in activity_employee_ids.
            activity_employee_ids.update(task_employee_roles)
            # Calls activity_employee_ids.update and processes the operation.
            activity_employee_ids.update(step_employee_ids.get(step.STEP_ID, set()))
            # Calls activity_employee_ids.update and processes the operation.
            activity_employee_roles = {
            # Stores the computed value in activity_employee_roles.
                emp_id: task_employee_roles.get(emp_id, "Worker")
                for emp_id in activity_employee_ids
                # Iterates over items from the specified collection.
            }
            # Closes the surrounding data structure or expression.
            activity_employee_roles.update(step_employee_roles.get(step.STEP_ID, {}))
            # Calls activity_employee_roles.update and processes the operation.
            for employee_id in activity_employee_ids:
            # Iterates over items from the specified collection.
                employee = employees_by_id[employee_id]
                # Stores the computed value in employee.
                db.add(AssignmentModel(
                # Calls db.add and processes the operation.
                    Activity_Id=activity.Activity_Id,
                    # Stores the computed value in Activity_Id.
                    Employee_Id=employee.EMP_ID,
                    # Stores the computed value in Employee_Id.
                    Role=activity_employee_roles.get(employee_id, "Worker")
                ))
                # Continues the surrounding application logic.
                assigned_employee_ids.add(employee.EMP_ID)
                # Calls assigned_employee_ids.add and processes the operation.

            spawned_activities.append({
            # Calls spawned_activities.append and processes the operation.
                "Activity_id": activity.Activity_Id,
                "step_id": launched_step.STEP_ID,
                "step_name": step.Step_Name
            })
            # Continues the surrounding application logic.

        sync_step_dependency_rows(db, launched_steps)
        create_task_assignment_notifications(db, launched_task, assigned_employee_ids)
        # Calls create_task_assignment_notifications and processes the operation.
        db.commit()
        # Calls db.commit and processes the operation.
        log_audit_event(
        # Calls log_audit_event and processes the operation.
            "task.created",
            actor_id=authenticated_ceo.EMP_ID,
            # Stores the computed value in actor_id.
            actor_name=authenticated_ceo.EMP_Name,
            # Stores the computed value in actor_name.
            target_type="task",
            target_id=launched_task.Task_Id,
            # Stores the computed value in target_id.
            details={
            # Stores the computed value in details.
                "task_name": launched_task.task_name,
                "blueprint_id": task.Task_Id,
                "start_date": data.start_date,
                "finish_date": scheduled_end,
                "step_count": len(spawned_activities),
                "assigned_employee_ids": sorted(assigned_employee_ids),
            },
            # Continues constructing the data structure or argument list.
        )
        # Closes the surrounding data structure or expression.

        return {
        # Returns the computed result to the caller.
            "status": "success",
            "message": f"Task '{launched_task.task_name}' successfully launched from blueprint '{task.task_name}'.",
            "task_id": launched_task.Task_Id,
            "task_name": launched_task.task_name,
            "blueprint_id": task.Task_Id,
            "scheduled_start": data.start_date,
            "scheduled_end": scheduled_end,
            "activities_initialized": len(spawned_activities),
            "activities": spawned_activities
        }
        # Closes the surrounding data structure or expression.

    except Exception as error:
    # Handles the specified exception without stopping the application abruptly.
        db.rollback()
        # Calls db.rollback and processes the operation.
        raise HTTPException(status_code=500, detail=f"Failed to initialize activities: {str(error)}")
        # Raises an exception to report an error.
# End of launch_task_from_blueprint
