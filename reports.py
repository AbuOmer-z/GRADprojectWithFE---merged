"""Submit employee reports and verify completed workflow activities."""

from fastapi import APIRouter, Depends, HTTPException, status
# Imports APIRouter, Depends, HTTPException, status from the fastapi module.
from sqlalchemy.orm import Session
# Imports Session from the sqlalchemy.orm module.
from pydantic import BaseModel, Field
# Imports BaseModel, Field from the pydantic module.
from typing import Optional
# Imports Optional from the typing module.
from datetime import datetime, timezone
# Imports datetime, timezone from the datetime module.

from database import get_db, get_acting_ceo
# Imports get_db and get_acting_ceo from the database module.
from database import EmployeeModel, TaskModel, ActivityModel, AssignmentModel, ReportModel
# Imports EmployeeModel, TaskModel, ActivityModel, AssignmentModel, ReportModel from the database module.
from notifications import create_report_notifications
# Imports create_report_notifications from the notifications module.
from audit_log import log_audit_event
# Imports log_audit_event from the audit_log module.

router = APIRouter(
# Stores the computed value in router.
    prefix="/reports",
    tags=["Field Reporting & Step Verification"]
)
# Closes the surrounding data structure or expression.


class ReportCreateRequest(BaseModel):
# Defines the ReportCreateRequest class.
    """Fields for an employee report submitted against a task activity."""
    emp_id: int = Field(..., description="EMP_ID of the employee writing the report")
    activity_id: int = Field(..., description="Unique Activity_Id of the target Activity")
    report_type: str = Field(..., description="e.g., 'Submission', 'Progress', 'Suggestion', 'Blocker'")
    report_content: str = Field(..., description="Detailed text narrative of the report")
    is_assignment_submission: bool = Field(
    # Continues the surrounding application logic.
        False,
        # Continues constructing the data structure or argument list.
        description="True if this is an official step completion submission; False for general logs/suggestions."
    )
    # Closes the surrounding data structure or expression.


class StepVerifyRequest(BaseModel):
# Defines the StepVerifyRequest class.
    """Supervisor review decision and optional feedback for an activity."""
    supervisor_id: int = Field(..., description="EMP_ID of the assigned Activity Supervisor reviewing the step")
    activity_id: int = Field(..., description="Unique Activity_Id being verified")
    approved: bool = Field(..., description="True to mark activity Completed; False to keep In Progress")
    review_note: Optional[str] = Field(None, description="Optional feedback logged by the supervisor")


class CeoSignOffRequest(BaseModel):
# Defines the CeoSignOffRequest class.
    """Completed activity identifiers submitted for final CEO sign-off."""
    activity_ids: list[int] = Field(..., min_length=1, description="List of Completed Activity_Ids to mark as Done")


@router.post("/submit", status_code=status.HTTP_201_CREATED)
def submit_report(data: ReportCreateRequest, db: Session = Depends(get_db)):
# Defines the submit_report function.
    """Save an employee report and update the activity when appropriate."""
    employee = db.query(EmployeeModel).filter(EmployeeModel.EMP_ID == data.emp_id).first()
    # Stores the computed value in employee.
    if not employee:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail="Employee not found.")

    activity = db.query(ActivityModel).filter(ActivityModel.Activity_Id == data.activity_id).first()
    # Stores the computed value in activity.
    if not activity:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail="Target Activity does not exist.")

    has_supervisor = False
    # Stores the computed value in has_supervisor.
    if data.is_assignment_submission:
    # Checks whether the condition is true before running this branch.
        assignment = db.query(AssignmentModel).filter(
        # Stores the computed value in assignment.
            AssignmentModel.Activity_Id == data.activity_id,
            # Continues constructing the data structure or argument list.
            AssignmentModel.Employee_Id == data.emp_id
            # Continues the surrounding application logic.
        ).first()
        # Continues the surrounding application logic.

        if not assignment:
        # Checks whether the condition is true before running this branch.
            raise HTTPException(
            # Raises an exception to report an error.
                status_code=403,
                # Stores the computed value in status_code.
                detail="Unauthorized: You do not have an active Assignment for this Activity."
            )
            # Closes the surrounding data structure or expression.

        has_supervisor = db.query(AssignmentModel).filter(
        # Stores the computed value in has_supervisor.
            AssignmentModel.Activity_Id == data.activity_id,
            # Continues constructing the data structure or argument list.
            AssignmentModel.Role.ilike("supervisor")
        ).first() is not None
        # Continues the surrounding application logic.

        if has_supervisor:
        # Checks whether the condition is true before running this branch.
            setattr(activity, "Status", "In Progress")
        else:
        # Runs when none of the preceding branches match.
            setattr(activity, "Status", "Completed")
            setattr(activity, "End", datetime.now(timezone.utc))
    else:
    # Runs when none of the preceding branches match.
        if getattr(activity, "Status", "") == "Scheduled":
            setattr(activity, "Status", "In Progress")

    try:
    # Starts guarded logic that may raise an exception.
        new_report = ReportModel(
        # Stores the computed value in new_report.
            EMP_ID=data.emp_id,
            # Stores the computed value in EMP_ID.
            Activity_Id=data.activity_id,
            # Stores the computed value in Activity_Id.
            Report_Type=data.report_type,
            # Stores the computed value in Report_Type.
            Report_Content=data.report_content
            # Stores the computed value in Report_Content.
        )
        # Closes the surrounding data structure or expression.
        db.add(new_report)
        # Calls db.add and processes the operation.
        task = db.query(TaskModel).filter(TaskModel.Task_Id == activity.Task_Id).first()
        # Stores the computed value in task.
        if task:
        # Checks whether the condition is true before running this branch.
            create_report_notifications(db, task, employee, data.report_type)
            # Calls create_report_notifications and processes the operation.
        db.commit()
        # Calls db.commit and processes the operation.
        db.refresh(new_report)
        # Calls db.refresh and processes the operation.
        log_audit_event(
        # Calls log_audit_event and processes the operation.
            "report.submitted",
            actor_id=employee.EMP_ID,
            # Stores the computed value in actor_id.
            actor_name=employee.EMP_Name,
            # Stores the computed value in actor_name.
            target_type="activity",
            target_id=activity.Activity_Id,
            # Stores the computed value in target_id.
            details={
            # Stores the computed value in details.
                "report_id": new_report.Reports_Id,
                "report_type": data.report_type,
                "task_id": activity.Task_Id,
            },
            # Continues constructing the data structure or argument list.
        )
        # Closes the surrounding data structure or expression.

        return {
        # Returns the computed result to the caller.
            "status": "success",
            "report_id": new_report.Reports_Id,
            "activity_id": data.activity_id,
            "activity_status": activity.Status,
            "message": (
                "Submission logged; awaiting Supervisor approval."
                if data.is_assignment_submission and has_supervisor
                # Checks whether the condition is true before running this branch.
                else "Activity marked Completed!"
                if data.is_assignment_submission
                # Checks whether the condition is true before running this branch.
                else "General activity report logged successfully."
            )
            # Closes the surrounding data structure or expression.
        }
        # Closes the surrounding data structure or expression.

    except Exception as error:
    # Handles the specified exception without stopping the application abruptly.
        db.rollback()
        # Calls db.rollback and processes the operation.
        raise HTTPException(status_code=500, detail=f"Failed to submit report: {str(error)}")
        # Raises an exception to report an error.
# End of submit_report


@router.patch("/verify", status_code=status.HTTP_200_OK)
def verify_activity_step(data: StepVerifyRequest, db: Session = Depends(get_db)):
# Defines the verify_activity_step function.
    """Record an assigned supervisor's approval or rejection of an activity."""
    reviewer = db.query(EmployeeModel).filter(EmployeeModel.EMP_ID == data.supervisor_id).first()
    # Stores the computed value in reviewer.
    if not reviewer:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail="Reviewer employee record not found.")

    is_step_supervisor = db.query(AssignmentModel).filter(
    # Stores the computed value in is_step_supervisor.
        AssignmentModel.Activity_Id == data.activity_id,
        # Continues constructing the data structure or argument list.
        AssignmentModel.Employee_Id == data.supervisor_id,
        # Continues constructing the data structure or argument list.
        AssignmentModel.Role.ilike("supervisor")
    ).first()
    # Continues the surrounding application logic.

    if not is_step_supervisor:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(
        # Raises an exception to report an error.
            status_code=403,
            # Stores the computed value in status_code.
            detail="Unauthorized: Only an employee assigned as 'Supervisor' on this Activity can approve it."
        )
        # Closes the surrounding data structure or expression.

    activity = db.query(ActivityModel).filter(ActivityModel.Activity_Id == data.activity_id).first()
    # Stores the computed value in activity.
    if not activity:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail="Activity not found.")

    try:
    # Starts guarded logic that may raise an exception.
        if data.approved:
        # Checks whether the condition is true before running this branch.
            setattr(activity, "Status", "Completed")
            setattr(activity, "End", datetime.now(timezone.utc))
        else:
        # Runs when none of the preceding branches match.
            setattr(activity, "Status", "In Progress")
            setattr(activity, "End", None)

        if data.review_note:
        # Checks whether the condition is true before running this branch.
            audit_report = ReportModel(
            # Stores the computed value in audit_report.
                EMP_ID=data.supervisor_id,
                # Stores the computed value in EMP_ID.
                Activity_Id=data.activity_id,
                # Stores the computed value in Activity_Id.
                Report_Type="Verification" if data.approved else "Rejection",
                Report_Content=data.review_note
                # Stores the computed value in Report_Content.
            )
            # Closes the surrounding data structure or expression.
            db.add(audit_report)
            # Calls db.add and processes the operation.
            task = db.query(TaskModel).filter(TaskModel.Task_Id == activity.Task_Id).first()
            # Stores the computed value in task.
            if task:
            # Checks whether the condition is true before running this branch.
                create_report_notifications(
                # Calls create_report_notifications and processes the operation.
                    db,
                    # Continues constructing the data structure or argument list.
                    task,
                    # Continues constructing the data structure or argument list.
                    reviewer,
                    # Continues constructing the data structure or argument list.
                    "Verification" if data.approved else "Rejection",
                )
                # Closes the surrounding data structure or expression.

        db.commit()
        # Calls db.commit and processes the operation.
        log_audit_event(
        # Calls log_audit_event and processes the operation.
            "activity.reviewed" if data.approved else "activity.rejected",
            actor_id=reviewer.EMP_ID,
            # Stores the computed value in actor_id.
            actor_name=reviewer.EMP_Name,
            # Stores the computed value in actor_name.
            target_type="activity",
            target_id=activity.Activity_Id,
            # Stores the computed value in target_id.
            details={"task_id": activity.Task_Id, "approved": data.approved},
        )
        # Closes the surrounding data structure or expression.

        return {
        # Returns the computed result to the caller.
            "status": "success",
            "activity_id": data.activity_id,
            "new_activity_status": activity.Status,
            "end_timestamp": activity.End
        }
        # Closes the surrounding data structure or expression.

    except Exception as error:
    # Handles the specified exception without stopping the application abruptly.
        db.rollback()
        # Calls db.rollback and processes the operation.
        raise HTTPException(status_code=500, detail=f"Verification failed: {str(error)}")
        # Raises an exception to report an error.
# End of verify_activity_step


@router.patch(
# Decorates the following function or class with router.patch.
    "/ceo-signoff",
    status_code=status.HTTP_200_OK,
    # Stores the computed value in status_code.
)
# Closes the surrounding data structure or expression.
def ceo_final_signoff(
# Defines the ceo_final_signoff function.
    data: CeoSignOffRequest,
    # Continues constructing the data structure or argument list.
    ceo: EmployeeModel = Depends(get_acting_ceo),
    # Continues constructing the data structure or argument list.
    db: Session = Depends(get_db),
    # Continues constructing the data structure or argument list.
):
# Continues constructing the data structure or argument list.
    """Mark completed activities as fully signed off by a CEO."""

    try:
    # Starts guarded logic that may raise an exception.
        updated_ids = []
        # Stores the computed value in updated_ids.
        for act_id in data.activity_ids:
        # Iterates over items from the specified collection.
            activity = db.query(ActivityModel).filter(ActivityModel.Activity_Id == act_id).first()
            # Stores the computed value in activity.
            if not activity:
            # Checks whether the condition is true before running this branch.
                raise HTTPException(status_code=404, detail=f"Activity ID {act_id} not found.")
                # Raises an exception to report an error.
            if getattr(activity, "Status", "") != "Completed":
                raise HTTPException(
                # Raises an exception to report an error.
                    status_code=400,
                    # Stores the computed value in status_code.
                    detail=f"Activity ID {act_id} is '{activity.Status}' and must be 'Completed' before marking 'Done'."
                    # Stores the computed value in detail.
                )
                # Closes the surrounding data structure or expression.
            setattr(activity, "Status", "Done")
            updated_ids.append(act_id)
            # Calls updated_ids.append and processes the operation.

        db.commit()
        # Calls db.commit and processes the operation.
        log_audit_event(
        # Calls log_audit_event and processes the operation.
            "activity.ceo_signoff",
            actor_id=ceo.EMP_ID,
            # Stores the computed value in actor_id.
            actor_name=ceo.EMP_Name,
            # Stores the computed value in actor_name.
            target_type="activities",
            details={"activity_ids": updated_ids},
        )
        # Closes the surrounding data structure or expression.
        return {
        # Returns the computed result to the caller.
            "status": "success",
            "message": f"Marked {len(updated_ids)} activity/activities as Done.",
            "done_activity_ids": updated_ids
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
        raise HTTPException(status_code=500, detail=f"Final sign-off failed: {str(error)}")
        # Raises an exception to report an error.
# End of ceo_final_signoff


@router.get("/activity/{activity_id}")
def get_activity_reports(activity_id: int, db: Session = Depends(get_db)):
# Defines the get_activity_reports function.
    """Return reports submitted for one activity in chronological order."""
    reports = db.query(ReportModel).filter(
    # Stores the computed value in reports.
        ReportModel.Activity_Id == activity_id
        # Continues the surrounding application logic.
    ).order_by(ReportModel.Creation_Date.asc()).all()
    # Continues the surrounding application logic.

    return {
    # Returns the computed result to the caller.
        "activity_id": activity_id,
        "total_reports": len(reports),
        "reports": [
            {
            # Continues constructing the data structure or argument list.
                "report_id": report.Reports_Id,
                "author_emp_id": report.EMP_ID,
                "type": report.Report_Type,
                "content": report.Report_Content,
                "created_at": report.Creation_Date
            }
            # Closes the surrounding data structure or expression.
            for report in reports
            # Iterates over items from the specified collection.
        ]
        # Closes the surrounding data structure or expression.
    }
    # Closes the surrounding data structure or expression.
# End of get_activity_reports