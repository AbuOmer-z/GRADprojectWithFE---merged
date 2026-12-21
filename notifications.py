"""Create and manage task, report, and employee notification records."""

from fastapi import APIRouter, Depends, HTTPException
# Imports APIRouter, Depends, HTTPException from the fastapi module.
from sqlalchemy.orm import Session
# Imports Session from the sqlalchemy.orm module.

from database import (
# Imports ( from the database module.
    ActivityModel,
    # Continues constructing the data structure or argument list.
    AssignmentModel,
    # Continues constructing the data structure or argument list.
    EmployeeModel,
    # Continues constructing the data structure or argument list.
    NotificationModel,
    # Continues constructing the data structure or argument list.
    TaskModel,
    # Continues constructing the data structure or argument list.
    get_db,
    # Continues constructing the data structure or argument list.
)
# Closes the surrounding data structure or expression.
from audit_log import log_audit_event
# Imports log_audit_event from the audit_log module.

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def create_task_assignment_notifications(db: Session, task: TaskModel, employee_ids: set[int]) -> None:
# Defines the create_task_assignment_notifications function.
    """Queue one assignment notification for each newly assigned employee."""
    message = f'You have been assigned to "{task.task_name}".'
    # Stores the computed value in message.
    db.add_all(
    # Calls db.add_all and processes the operation.
        NotificationModel(
        # Calls NotificationModel and processes the operation.
            Employee_Id=employee_id,
            # Stores the computed value in Employee_Id.
            Task_Id=task.Task_Id,
            # Stores the computed value in Task_Id.
            Notification_Type="TASK_ASSIGNED",
            Message=message,
            # Stores the computed value in Message.
        )
        # Closes the surrounding data structure or expression.
        for employee_id in employee_ids
        # Iterates over items from the specified collection.
    )
    # Closes the surrounding data structure or expression.
# End of create_task_assignment_notifications


def create_task_deleted_notifications(db: Session, task_name: str, employee_ids: set[int]) -> None:
# Defines the create_task_deleted_notifications function.
    """Queue a task-deleted notification for every affected employee."""
    message = f'Task "{task_name}" was deleted by a CEO.'
    # Stores the computed value in message.
    db.add_all(
    # Calls db.add_all and processes the operation.
        NotificationModel(
        # Calls NotificationModel and processes the operation.
            Employee_Id=employee_id,
            # Stores the computed value in Employee_Id.
            Task_Id=None,
            # Stores the computed value in Task_Id.
            Notification_Type="TASK_DELETED",
            Message=message,
            # Stores the computed value in Message.
        )
        # Closes the surrounding data structure or expression.
        for employee_id in employee_ids
        # Iterates over items from the specified collection.
    )
    # Closes the surrounding data structure or expression.
# End of create_task_deleted_notifications


def create_report_notifications(
# Defines the create_report_notifications function.
    db: Session,
    # Continues constructing the data structure or argument list.
    task: TaskModel,
    # Continues constructing the data structure or argument list.
    author: EmployeeModel,
    # Continues constructing the data structure or argument list.
    report_type: str,
    # Continues constructing the data structure or argument list.
) -> None:
# Continues constructing the data structure or argument list.
    """Notify the task owner and assigned employees about a new report."""
    recipient_ids = {task.CEO_ID}
    # Stores the computed value in recipient_ids.
    assigned_employees = (
    # Stores the computed value in assigned_employees.
        db.query(AssignmentModel.Employee_Id)
        # Calls db.query and processes the operation.
        .join(ActivityModel, ActivityModel.Activity_Id == AssignmentModel.Activity_Id)
        # Continues the surrounding application logic.
        .filter(ActivityModel.Task_Id == task.Task_Id)
        # Continues the surrounding application logic.
        .distinct()
        # Continues the surrounding application logic.
        .all()
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.
    recipient_ids.update(employee_id for (employee_id,) in assigned_employees)
    # Calls recipient_ids.update and processes the operation.
    recipient_ids.discard(author.EMP_ID)
    # Calls recipient_ids.discard and processes the operation.

    message = f'{author.EMP_Name} submitted a {report_type} report for "{task.task_name}".'
    # Stores the computed value in message.
    db.add_all(
    # Calls db.add_all and processes the operation.
        NotificationModel(
        # Calls NotificationModel and processes the operation.
            Employee_Id=employee_id,
            # Stores the computed value in Employee_Id.
            Task_Id=task.Task_Id,
            # Stores the computed value in Task_Id.
            Notification_Type="REPORT_SUBMITTED",
            Message=message,
            # Stores the computed value in Message.
        )
        # Closes the surrounding data structure or expression.
        for employee_id in recipient_ids
        # Iterates over items from the specified collection.
    )
    # Closes the surrounding data structure or expression.
# End of create_report_notifications


def _require_employee(db: Session, emp_id: int) -> EmployeeModel:
# Defines the _require_employee function.
    """Return an employee or raise 404 when the record does not exist."""
    employee = db.query(EmployeeModel).filter(EmployeeModel.EMP_ID == emp_id).first()
    # Stores the computed value in employee.
    if not employee:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail="Employee not found.")
    return employee
    # Returns the computed result to the caller.
# End of _require_employee


@router.get("")
def get_notifications(emp_id: int, db: Session = Depends(get_db)):
# Defines the get_notifications function.
    """Return one employee's notifications and unread count."""
    _require_employee(db, emp_id)
    # Calls _require_employee and processes the operation.
    notifications = (
    # Stores the computed value in notifications.
        db.query(NotificationModel)
        # Calls db.query and processes the operation.
        .filter(NotificationModel.Employee_Id == emp_id)
        # Continues the surrounding application logic.
        .order_by(NotificationModel.Created_At.desc(), NotificationModel.Notification_Id.desc())
        # Continues the surrounding application logic.
        .all()
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.
    unread_count = sum(not notification.Is_Read for notification in notifications)
    # Stores the computed value in unread_count.
    return {
    # Returns the computed result to the caller.
        "notifications": [
            {
            # Continues constructing the data structure or argument list.
                "id": notification.Notification_Id,
                "task_id": notification.Task_Id,
                "type": notification.Notification_Type,
                "message": notification.Message,
                "is_read": notification.Is_Read,
                "created_at": notification.Created_At.isoformat() if notification.Created_At else "",
            }
            # Closes the surrounding data structure or expression.
            for notification in notifications
            # Iterates over items from the specified collection.
        ],
        # Continues constructing the data structure or argument list.
        "unread_count": unread_count,
    }
    # Closes the surrounding data structure or expression.
# End of get_notifications


@router.post("/read")
def mark_notifications_read(emp_id: int, db: Session = Depends(get_db)):
# Defines the mark_notifications_read function.
    """Mark all notifications belonging to one employee as read."""
    employee = _require_employee(db, emp_id)
    # Stores the computed value in employee.
    try:
    # Starts guarded logic that may raise an exception.
        updated_count = (
        # Stores the computed value in updated_count.
            db.query(NotificationModel)
            # Calls db.query and processes the operation.
            .filter(
            # Continues the surrounding application logic.
                NotificationModel.Employee_Id == emp_id,
                # Continues constructing the data structure or argument list.
                NotificationModel.Is_Read.is_(False),
                # Calls NotificationModel.Is_Read.is_ and processes the operation.
            )
            # Closes the surrounding data structure or expression.
            .update({NotificationModel.Is_Read: True}, synchronize_session=False)
            # Continues the surrounding application logic.
        )
        # Closes the surrounding data structure or expression.
        db.commit()
        # Calls db.commit and processes the operation.
        if updated_count:
        # Checks whether the condition is true before running this branch.
            log_audit_event(
            # Calls log_audit_event and processes the operation.
                "notifications.read",
                actor_id=employee.EMP_ID,
                # Stores the computed value in actor_id.
                actor_name=employee.EMP_Name,
                # Stores the computed value in actor_name.
                target_type="employee_notifications",
                target_id=employee.EMP_ID,
                # Stores the computed value in target_id.
                details={"updated_count": updated_count},
            )
            # Closes the surrounding data structure or expression.
        return {"status": "success", "updated_count": updated_count}
    except Exception as exc:
    # Handles the specified exception without stopping the application abruptly.
        db.rollback()
        # Calls db.rollback and processes the operation.
        raise HTTPException(status_code=500, detail="Failed to mark notifications as read.") from exc
# End of mark_notifications_read


@router.delete("")
def clear_notifications(emp_id: int, db: Session = Depends(get_db)):
# Defines the clear_notifications function.
    """Delete all notifications belonging to one employee."""
    employee = _require_employee(db, emp_id)
    # Stores the computed value in employee.
    try:
    # Starts guarded logic that may raise an exception.
        deleted_count = (
        # Stores the computed value in deleted_count.
            db.query(NotificationModel)
            # Calls db.query and processes the operation.
            .filter(NotificationModel.Employee_Id == emp_id)
            # Continues the surrounding application logic.
            .delete(synchronize_session=False)
            # Continues the surrounding application logic.
        )
        # Closes the surrounding data structure or expression.
        db.commit()
        # Calls db.commit and processes the operation.
        if deleted_count:
        # Checks whether the condition is true before running this branch.
            log_audit_event(
            # Calls log_audit_event and processes the operation.
                "notifications.cleared",
                actor_id=employee.EMP_ID,
                # Stores the computed value in actor_id.
                actor_name=employee.EMP_Name,
                # Stores the computed value in actor_name.
                target_type="employee_notifications",
                target_id=employee.EMP_ID,
                # Stores the computed value in target_id.
                details={"deleted_count": deleted_count},
            )
            # Closes the surrounding data structure or expression.
        return {"status": "success", "deleted_count": deleted_count}
    except Exception as exc:
    # Handles the specified exception without stopping the application abruptly.
        db.rollback()
        # Calls db.rollback and processes the operation.
        raise HTTPException(status_code=500, detail="Failed to clear notifications.") from exc
# End of clear_notifications
