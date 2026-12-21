"""Manage task activity assignments and employee operational roles."""

from fastapi import APIRouter, Depends, HTTPException, status
# Imports APIRouter, Depends, HTTPException, status from the fastapi module.
from sqlalchemy.orm import Session
# Imports Session from the sqlalchemy.orm module.
from pydantic import BaseModel, Field
# Imports BaseModel, Field from the pydantic module.
from typing import List
# Imports List from the typing module.

from database import get_db, get_acting_ceo
# Imports get_db and get_acting_ceo from the database module.
from database import EmployeeModel, TaskModel, ActivityModel, AssignmentModel
# Imports EmployeeModel, TaskModel, ActivityModel, AssignmentModel from the database module.
from notifications import create_task_assignment_notifications
# Imports create_task_assignment_notifications from the notifications module.
from audit_log import log_audit_event
# Imports log_audit_event from the audit_log module.

router = APIRouter(
# Stores the computed value in router.
    prefix="/assignments",
    tags=["Dynamic Role Assignments"]
)
# Closes the surrounding data structure or expression.

# ==============================================================================
# PYDANTIC SCHEMAS (DTOs)
# ==============================================================================

class AssignmentItem(BaseModel):
# Defines the AssignmentItem class.
    """One employee-to-activity assignment request."""

    activity_id: int = Field(..., description="Unique ID of the target Activity")
    employee_id: int = Field(..., description="EMP_ID of the employee being assigned")
    role: str = Field(..., description="Operational role for this activity (e.g., 'Worker' or 'Supervisor')")

class BatchAssignmentRequest(BaseModel):
# Defines the BatchAssignmentRequest class.
    """One or more assignments to create in a single request."""

    assignments: List[AssignmentItem] = Field(..., min_length=1, description="List of one or more employee assignments")

# ==============================================================================
# ENDPOINTS
# ==============================================================================

@router.post(
# Decorates the following function or class with router.post.
    "/",
    status_code=status.HTTP_201_CREATED,
    # Stores the computed value in status_code.
)
# Closes the surrounding data structure or expression.
def create_assignments(
# Defines the create_assignments function.
    data: BatchAssignmentRequest,
    # Continues constructing the data structure or argument list.
    ceo: EmployeeModel = Depends(get_acting_ceo),
    # Continues constructing the data structure or argument list.
    db: Session = Depends(get_db),
    # Continues constructing the data structure or argument list.
):
# Continues constructing the data structure or argument list.
    """
    Create activity assignments after validating every activity and employee.

    The operation is CEO-only and commits the batch atomically.
    """
    created_records = []
    # Stores the computed value in created_records.
    notification_recipients_by_task = {}
    # Stores the computed value in notification_recipients_by_task.

    try:
    # Starts guarded logic that may raise an exception.
        for item in data.assignments:
        # Iterates over items from the specified collection.
            # 2. Verify Activity exists
            activity = db.query(ActivityModel).filter(ActivityModel.Activity_Id == item.activity_id).first()
            # Stores the computed value in activity.
            if not activity:
            # Checks whether the condition is true before running this branch.
                raise HTTPException(
                # Raises an exception to report an error.
                    status_code=status.HTTP_404_NOT_FOUND,
                    # Stores the computed value in status_code.
                    detail=f"Activity ID {item.activity_id} not found."
                    # Stores the computed value in detail.
                )
                # Closes the surrounding data structure or expression.

            # 3. Verify Employee exists
            emp = db.query(EmployeeModel).filter(EmployeeModel.EMP_ID == item.employee_id).first()
            # Stores the computed value in emp.
            if not emp:
            # Checks whether the condition is true before running this branch.
                raise HTTPException(
                # Raises an exception to report an error.
                    status_code=status.HTTP_404_NOT_FOUND,
                    # Stores the computed value in status_code.
                    detail=f"Employee ID {item.employee_id} not found."
                    # Stores the computed value in detail.
                )
                # Closes the surrounding data structure or expression.

            # 4. Rule B: Ensure employee is not already assigned to this Activity
            existing = db.query(AssignmentModel).filter(
            # Stores the computed value in existing.
                AssignmentModel.Activity_Id == item.activity_id,
                # Continues constructing the data structure or argument list.
                AssignmentModel.Employee_Id == item.employee_id
                # Continues the surrounding application logic.
            ).first()
            # Continues the surrounding application logic.
            if existing:
            # Checks whether the condition is true before running this branch.
                raise HTTPException(
                # Raises an exception to report an error.
                    status_code=status.HTTP_400_BAD_REQUEST,
                    # Stores the computed value in status_code.
                    detail=f"Employee ID {item.employee_id} is already assigned to Activity ID {item.activity_id} as '{existing.Role}'."
                    # Stores the computed value in detail.
                )
                # Closes the surrounding data structure or expression.

            new_assignment = AssignmentModel(
            # Stores the computed value in new_assignment.
                Activity_Id=item.activity_id,
                # Stores the computed value in Activity_Id.
                Employee_Id=item.employee_id,
                # Stores the computed value in Employee_Id.
                Role=item.role.strip()
                # Stores the computed value in Role.
            )
            # Closes the surrounding data structure or expression.
            db.add(new_assignment)
            # Calls db.add and processes the operation.
            notification_recipients_by_task.setdefault(activity.Task_Id, set()).add(emp.EMP_ID)
            # Calls notification_recipients_by_task.setdefault and processes the operation.
            created_records.append({
            # Calls created_records.append and processes the operation.
                "activity_id": item.activity_id,
                "employee_id": item.employee_id,
                "employee_name": emp.EMP_Name,
                "role": new_assignment.Role
            })
            # Continues the surrounding application logic.

        if notification_recipients_by_task:
        # Checks whether the condition is true before running this branch.
            tasks = (
            # Stores the computed value in tasks.
                db.query(TaskModel)
                # Calls db.query and processes the operation.
                .filter(TaskModel.Task_Id.in_(notification_recipients_by_task))
                # Continues the surrounding application logic.
                .all()
                # Continues the surrounding application logic.
            )
            # Closes the surrounding data structure or expression.
            for task in tasks:
            # Iterates over items from the specified collection.
                create_task_assignment_notifications(
                # Calls create_task_assignment_notifications and processes the operation.
                    db,
                    # Continues constructing the data structure or argument list.
                    task,
                    # Continues constructing the data structure or argument list.
                    notification_recipients_by_task[task.Task_Id],
                    # Continues constructing the data structure or argument list.
                )
                # Closes the surrounding data structure or expression.

        db.commit()
        # Calls db.commit and processes the operation.
        log_audit_event(
        # Calls log_audit_event and processes the operation.
            "assignment.created",
            actor_id=ceo.EMP_ID,
            # Stores the computed value in actor_id.
            actor_name=ceo.EMP_Name,
            # Stores the computed value in actor_name.
            target_type="assignments",
            details={"assignments": created_records},
        )
        # Closes the surrounding data structure or expression.

        return {
        # Returns the computed result to the caller.
            "status": "success",
            "message": f"Successfully created {len(created_records)} assignment(s).",
            "assignments": created_records
        }
        # Closes the surrounding data structure or expression.

    except HTTPException:
    # Handles the specified exception without stopping the application abruptly.
        db.rollback()
        # Calls db.rollback and processes the operation.
        raise
        # Continues the surrounding application logic.
    except Exception as error:
    # Handles the specified exception without stopping the application abruptly.
        db.rollback()
        # Calls db.rollback and processes the operation.
        raise HTTPException(status_code=500, detail=f"Failed to create assignments: {str(error)}")
        # Raises an exception to report an error.
# End of create_assignments


@router.get("/activity/{activity_id}")
def get_activity_assignments(activity_id: int, db: Session = Depends(get_db)):
# Defines the get_activity_assignments function.
    """Return the employees and roles assigned to one activity."""
    """
    Fetch all employees and their assigned roles for a specific Activity.
    """
    activity = db.query(ActivityModel).filter(ActivityModel.Activity_Id == activity_id).first()
    # Stores the computed value in activity.
    if not activity:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail="Activity not found.")

    rows = (
    # Stores the computed value in rows.
        db.query(AssignmentModel, EmployeeModel)
        # Calls db.query and processes the operation.
        .join(EmployeeModel, AssignmentModel.Employee_Id == EmployeeModel.EMP_ID)
        # Continues the surrounding application logic.
        .filter(AssignmentModel.Activity_Id == activity_id)
        # Continues the surrounding application logic.
        .all()
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.

    return {
    # Returns the computed result to the caller.
        "activity_id": activity_id,
        "task_id": activity.Task_Id,
        "step_id": activity.Step_Id,
        "activity_status": activity.Status,
        "total_assigned": len(rows),
        "team": [
            {
            # Continues constructing the data structure or argument list.
                "employee_id": emp.EMP_ID,
                "employee_name": emp.EMP_Name,
                "job_title": emp.Job_Title,
                "assigned_role": assign.Role
            }
            # Closes the surrounding data structure or expression.
            for assign, emp in rows
            # Iterates over items from the specified collection.
        ]
        # Closes the surrounding data structure or expression.
    }
    # Closes the surrounding data structure or expression.
# End of get_activity_assignments


@router.get("/employee/{emp_id}")
def get_employee_queue(emp_id: int, db: Session = Depends(get_db)):
# Defines the get_employee_queue function.
    """Return the activity queue and assigned roles for one employee."""
    """
    Fetch all active/historical Activities assigned to a specific employee ('My Queue').
    """
    emp = db.query(EmployeeModel).filter(EmployeeModel.EMP_ID == emp_id).first()
    # Stores the computed value in emp.
    if not emp:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail="Employee not found.")

    rows = (
    # Stores the computed value in rows.
        db.query(AssignmentModel, ActivityModel)
        # Calls db.query and processes the operation.
        .join(ActivityModel, AssignmentModel.Activity_Id == ActivityModel.Activity_Id)
        # Continues the surrounding application logic.
        .filter(AssignmentModel.Employee_Id == emp_id)
        # Continues the surrounding application logic.
        .all()
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.

    return {
    # Returns the computed result to the caller.
        "employee_id": emp.EMP_ID,
        "employee_name": emp.EMP_Name,
        "total_assignments": len(rows),
        "queue": [
            {
            # Continues constructing the data structure or argument list.
                "activity_id": act.Activity_Id,
                "task_id": act.Task_Id,
                "step_id": act.Step_Id,
                "role": assign.Role,
                "status": act.Status,
                "start": act.Start,
                "end": act.End
            }
            # Closes the surrounding data structure or expression.
            for assign, act in rows
            # Iterates over items from the specified collection.
        ]
        # Closes the surrounding data structure or expression.
    }
    # Closes the surrounding data structure or expression.
# End of get_employee_queue


@router.delete(
# Decorates the following function or class with router.delete.
    "/{activity_id}/{emp_id}",
    status_code=status.HTTP_200_OK,
    # Stores the computed value in status_code.
)
# Closes the surrounding data structure or expression.
def remove_assignment(
# Defines the remove_assignment function.
    activity_id: int,
    # Continues constructing the data structure or argument list.
    emp_id: int,
    # Continues constructing the data structure or argument list.
    ceo: EmployeeModel = Depends(get_acting_ceo),
    # Continues constructing the data structure or argument list.
    db: Session = Depends(get_db),
    # Continues constructing the data structure or argument list.
):
# Continues constructing the data structure or argument list.
    """
    Remove one activity assignment without deleting its historical reports.
    """
    assignment = db.query(AssignmentModel).filter(
    # Stores the computed value in assignment.
        AssignmentModel.Activity_Id == activity_id,
        # Continues constructing the data structure or argument list.
        AssignmentModel.Employee_Id == emp_id
        # Continues the surrounding application logic.
    ).first()
    # Continues the surrounding application logic.
    if not assignment:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail="Assignment not found.")

    activity = db.query(ActivityModel).filter(ActivityModel.Activity_Id == activity_id).first()
    # Stores the computed value in activity.
    employee = db.query(EmployeeModel).filter(EmployeeModel.EMP_ID == emp_id).first()
    # Stores the computed value in employee.
    role = assignment.Role
    # Stores the computed value in role.
    try:
    # Starts guarded logic that may raise an exception.
        db.delete(assignment)
        # Calls db.delete and processes the operation.
        db.commit()
        # Calls db.commit and processes the operation.
        log_audit_event(
        # Calls log_audit_event and processes the operation.
            "assignment.removed",
            actor_id=ceo.EMP_ID,
            # Stores the computed value in actor_id.
            actor_name=ceo.EMP_Name,
            # Stores the computed value in actor_name.
            target_type="activity",
            target_id=activity_id,
            # Stores the computed value in target_id.
            details={
            # Stores the computed value in details.
                "employee_id": emp_id,
                "employee_name": employee.EMP_Name if employee else None,
                "role": role,
                "task_id": activity.Task_Id if activity else None,
            },
            # Continues constructing the data structure or argument list.
        )
        # Closes the surrounding data structure or expression.
        return {
        # Returns the computed result to the caller.
            "status": "success",
            "message": f"Employee ID {emp_id} unassigned from Activity ID {activity_id}. Historical reports preserved."
        }
        # Closes the surrounding data structure or expression.
    except Exception as error:
    # Handles the specified exception without stopping the application abruptly.
        db.rollback()
        # Calls db.rollback and processes the operation.
        raise HTTPException(status_code=500, detail=f"Failed to remove assignment: {str(error)}")
        # Raises an exception to report an error.
# End of remove_assignment