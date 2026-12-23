"""Submit employee reports, manage the report ledger, and verify completed workflow activities."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from audit_log import log_audit_event
from database import (
    ActivityModel,
    AssignmentModel,
    EmployeeModel,
    ReportModel,
    StepModel,
    TaskModel,
    get_acting_ceo,
    get_current_employee,
    get_db,
    reset_id_sequence_to_max,
)
from notifications import create_report_notifications

router = APIRouter(
    prefix="/reports",
    tags=["Field Reporting & Step Verification"],
)


class ReportCreateRequest(BaseModel):
    """Fields for an employee report submitted against a task activity."""

    emp_id: int = Field(..., description="EMP_ID of the employee writing the report")
    activity_id: int = Field(..., description="Unique Activity_Id of the target Activity")
    report_type: str = Field(..., description="e.g., 'Submission', 'Progress', 'Suggestion', 'Blocker'")
    report_content: str = Field(..., description="Detailed text narrative of the report")
    is_assignment_submission: bool = Field(
        False,
        description="True if this is an official step completion submission; False for general logs/suggestions.",
    )


class ReportLedgerSubmitRequest(BaseModel):
    """Task, employee, report type, and content for a new report submitted from the UI ledger."""

    task_id: str | int
    emp_id: int
    report_type: str
    report_content: str
    step_id: Optional[int] = Field(None, description="Database STEP_ID of the step this report refers to")


class StepVerifyRequest(BaseModel):
    """Supervisor review decision and optional feedback for an activity."""

    supervisor_id: int = Field(..., description="EMP_ID of the assigned Activity Supervisor reviewing the step")
    activity_id: int = Field(..., description="Unique Activity_Id being verified")
    approved: bool = Field(..., description="True to mark activity Completed; False to keep In Progress")
    review_note: Optional[str] = Field(None, description="Optional feedback logged by the supervisor")


class CeoSignOffRequest(BaseModel):
    """Completed activity identifiers submitted for final CEO sign-off."""

    activity_ids: list[int] = Field(..., min_length=1, description="List of Completed Activity_Ids to mark as Done")


def _parse_numeric_task_id(raw_task_id: str | int) -> int:
    """Convert a numeric or 'TSK-' task identifier into its database ID."""
    if isinstance(raw_task_id, int):
        return raw_task_id
    cleaned = str(raw_task_id).strip().upper().replace("TSK-", "")
    if not cleaned.isdigit():
        raise HTTPException(status_code=400, detail=f"Invalid Task ID format: {raw_task_id}")
    return int(cleaned)


def _is_employee_assigned_to_task(db: Session, emp_id: int, numeric_task_id: int) -> bool:
    """Confirm emp_id is assigned to at least one activity belonging to numeric_task_id."""
    assigned_row = (
        db.query(AssignmentModel)
        .join(ActivityModel, ActivityModel.Activity_Id == AssignmentModel.Activity_Id)
        .filter(
            ActivityModel.Task_Id == numeric_task_id,
            AssignmentModel.Employee_Id == emp_id,
        )
        .first()
    )
    return assigned_row is not None


@router.get("/ledger")
def get_report_ledger(
    employee: EmployeeModel = Depends(get_current_employee),
    db: Session = Depends(get_db),
):
    """Return the signed-in employee's report ledger records.

    Scoping is enforced server-side: the ledger contains reports authored by
    the employee plus reports on tasks the employee is assigned to.
    """
    assigned_task_ids = [
        task_id
        for (task_id,) in (
            db.query(ActivityModel.Task_Id)
            .join(AssignmentModel, AssignmentModel.Activity_Id == ActivityModel.Activity_Id)
            .filter(AssignmentModel.Employee_Id == employee.EMP_ID)
            .distinct()
            .all()
        )
    ]
    scope_filter = ReportModel.EMP_ID == employee.EMP_ID
    if assigned_task_ids:
        scope_filter = or_(scope_filter, ActivityModel.Task_Id.in_(assigned_task_ids))

    rows = (
        db.query(
            ReportModel,
            ActivityModel.Task_Id,
            TaskModel.task_name,
            EmployeeModel.EMP_Name,
            StepModel.STEP_ID,
            StepModel.Step_Name,
        )
        .outerjoin(ActivityModel, ActivityModel.Activity_Id == ReportModel.Activity_Id)
        .outerjoin(StepModel, StepModel.STEP_ID == ActivityModel.Step_Id)
        .outerjoin(TaskModel, TaskModel.Task_Id == ActivityModel.Task_Id)
        .outerjoin(EmployeeModel, EmployeeModel.EMP_ID == ReportModel.EMP_ID)
        .filter(scope_filter)
        .order_by(ReportModel.Reports_Id.desc())
        .all()
    )

    # Build a STEP_ID -> "STP-XX" code map. Step codes are positional within each
    # task (ordered by STEP_ID), matching the labels shown elsewhere in the UI.
    step_rows = (
        db.query(StepModel.Task_Id, StepModel.STEP_ID)
        .order_by(StepModel.Task_Id.asc(), StepModel.STEP_ID.asc())
        .all()
    )
    step_code_by_id = {}
    count_by_task = {}
    for step_task_id, step_id in step_rows:
        count_by_task[step_task_id] = count_by_task.get(step_task_id, 0) + 1
        step_code_by_id[step_id] = f"STP-{count_by_task[step_task_id]:02d}"

    ledger = []
    for report, task_id, task_name, emp_name, step_db_id, step_name in rows:
        rtype = report.Report_Type or "Comment"
        created = report.Creation_Date
        # Send ISO 8601 timestamps; the browser formats dates for display.
        date_str = (
            created.isoformat()
            if hasattr(created, "isoformat")
            else str(created or "")
        )
        step_code = step_code_by_id.get(step_db_id)
        if step_code and step_name:
            step_label = f"{step_code}: {step_name}"
        elif step_name:
            step_label = step_name
        else:
            step_label = ""
        ledger.append(
            {
                "db_report_id": report.Reports_Id,
                "record_id": f"RPT-{report.Reports_Id}",
                "task_id": f"TSK-{task_id}" if task_id is not None else "TSK-?",
                "db_task_id": task_id,
                "task_title": task_name or (f"Task #{task_id}" if task_id is not None else "General Report"),
                "report_type": rtype,
                "step": step_label,
                "author_id": report.EMP_ID,
                "author_name": emp_name or f"Employee #{report.EMP_ID}",
                "content": report.Report_Content,
                "date": date_str,
                "status": "VERIFIED" if rtype == "Completion Sign-Off" else "SUBMITTED",
            }
        )
    return ledger


@router.post("/ledger", status_code=status.HTTP_201_CREATED)
def create_report_ledger_entry(payload: ReportLedgerSubmitRequest, db: Session = Depends(get_db)):
    """Save an assigned employee's report and notify the relevant task members."""
    numeric_task_id = _parse_numeric_task_id(payload.task_id)
    content_clean = payload.report_content.strip()
    if not content_clean:
        raise HTTPException(status_code=400, detail="Report content cannot be empty.")

    task_obj = db.query(TaskModel).filter(TaskModel.Task_Id == numeric_task_id).first()
    if not task_obj:
        raise HTTPException(status_code=404, detail=f"Task #{numeric_task_id} not found in database.")

    emp_obj = db.query(EmployeeModel).filter(EmployeeModel.EMP_ID == payload.emp_id).first()
    if not emp_obj:
        raise HTTPException(status_code=404, detail=f"Employee #{payload.emp_id} not found in database.")

    if not _is_employee_assigned_to_task(db, payload.emp_id, numeric_task_id):
        raise HTTPException(
            status_code=403,
            detail="Access denied: You can only submit reports for tasks currently assigned to you.",
        )

    # Prefer the activity matching the submitted step so the report is tied to the
    # correct step; fall back to the task's first activity when no step is given.
    target_act = None
    if payload.step_id is not None:
        target_act = (
            db.query(ActivityModel)
            .filter(
                ActivityModel.Task_Id == numeric_task_id,
                ActivityModel.Step_Id == payload.step_id,
            )
            .first()
        )
    if target_act is None:
        target_act = (
            db.query(ActivityModel)
            .filter(ActivityModel.Task_Id == numeric_task_id)
            .order_by(ActivityModel.Activity_Id.asc())
            .first()
        )
    if not target_act:
        raise HTTPException(
            status_code=400,
            detail=f"Task #{numeric_task_id} has no launched activity row.",
        )

    now_utc = datetime.now(timezone.utc)
    rtype_clean = payload.report_type.strip() or "Comment"

    try:
        new_report = ReportModel(
            EMP_ID=payload.emp_id,
            Activity_Id=target_act.Activity_Id,
            Report_Type=rtype_clean,
            Report_Content=content_clean,
            Creation_Date=now_utc,
        )
        db.add(new_report)
        create_report_notifications(db, task_obj, emp_obj, rtype_clean)
        db.commit()
        db.refresh(new_report)

        log_audit_event(
            "report.submitted",
            actor_id=emp_obj.EMP_ID,
            actor_name=emp_obj.EMP_Name,
            target_type="task",
            target_id=numeric_task_id,
            details={"report_id": new_report.Reports_Id, "report_type": rtype_clean},
        )

        return {
            "db_report_id": new_report.Reports_Id,
            "record_id": f"RPT-{new_report.Reports_Id}",
            "task_id": f"TSK-{numeric_task_id}",
            "db_task_id": numeric_task_id,
            "task_title": task_obj.task_name,
            "report_type": rtype_clean,
            "author_id": emp_obj.EMP_ID,
            "author_name": emp_obj.EMP_Name,
            "content": content_clean,
            "date": now_utc.isoformat(),
            "status": "VERIFIED" if rtype_clean == "Completion Sign-Off" else "SUBMITTED",
        }
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to submit report: {str(error)}")


@router.delete("/ledger/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_report_ledger_entry(
    report_id: int,
    ceo: EmployeeModel = Depends(get_acting_ceo),
    db: Session = Depends(get_db),
):
    """Delete one report record by its database identifier after CEO authorization."""
    report = db.query(ReportModel).filter(ReportModel.Reports_Id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail=f"Report #{report_id} not found.")

    try:
        db.delete(report)
        db.flush()
        reset_id_sequence_to_max(db, ReportModel.__tablename__, ReportModel.Reports_Id.name)
        db.commit()
        log_audit_event(
            "report.deleted",
            target_type="report",
            target_id=report_id,
        )
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to delete report: {str(error)}")


@router.post("/submit", status_code=status.HTTP_201_CREATED)
def submit_report(data: ReportCreateRequest, db: Session = Depends(get_db)):
    """Save an employee report and update the activity when appropriate."""
    employee = db.query(EmployeeModel).filter(EmployeeModel.EMP_ID == data.emp_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found.")

    activity = db.query(ActivityModel).filter(ActivityModel.Activity_Id == data.activity_id).first()
    if not activity:
        raise HTTPException(status_code=404, detail="Target Activity does not exist.")

    has_supervisor = False
    if data.is_assignment_submission:
        assignment = (
            db.query(AssignmentModel)
            .filter(
                AssignmentModel.Activity_Id == data.activity_id,
                AssignmentModel.Employee_Id == data.emp_id,
            )
            .first()
        )
        if not assignment:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized: You do not have an active Assignment for this Activity.",
            )

        has_supervisor = (
            db.query(AssignmentModel)
            .filter(
                AssignmentModel.Activity_Id == data.activity_id,
                AssignmentModel.Role.ilike("supervisor"),
            )
            .first()
            is not None
        )

        if has_supervisor:
            setattr(activity, "Status", "In Progress")
        else:
            setattr(activity, "Status", "Completed")
            setattr(activity, "End", datetime.now(timezone.utc))
    else:
        if getattr(activity, "Status", "") == "Scheduled":
            setattr(activity, "Status", "In Progress")

    try:
        new_report = ReportModel(
            EMP_ID=data.emp_id,
            Activity_Id=data.activity_id,
            Report_Type=data.report_type,
            Report_Content=data.report_content,
        )
        db.add(new_report)
        task = db.query(TaskModel).filter(TaskModel.Task_Id == activity.Task_Id).first()
        if task:
            create_report_notifications(db, task, employee, data.report_type)
        db.commit()
        db.refresh(new_report)

        log_audit_event(
            "report.submitted",
            actor_id=employee.EMP_ID,
            actor_name=employee.EMP_Name,
            target_type="activity",
            target_id=activity.Activity_Id,
            details={
                "report_id": new_report.Reports_Id,
                "report_type": data.report_type,
                "task_id": activity.Task_Id,
            },
        )

        return {
            "status": "success",
            "report_id": new_report.Reports_Id,
            "activity_id": data.activity_id,
            "activity_status": activity.Status,
            "message": (
                "Submission logged; awaiting Supervisor approval."
                if data.is_assignment_submission and has_supervisor
                else "Activity marked Completed!"
                if data.is_assignment_submission
                else "General activity report logged successfully."
            ),
        }
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to submit report: {str(error)}")


@router.patch("/verify", status_code=status.HTTP_200_OK)
def verify_activity_step(data: StepVerifyRequest, db: Session = Depends(get_db)):
    """Record an assigned supervisor's approval or rejection of an activity."""
    reviewer = db.query(EmployeeModel).filter(EmployeeModel.EMP_ID == data.supervisor_id).first()
    if not reviewer:
        raise HTTPException(status_code=404, detail="Reviewer employee record not found.")

    is_step_supervisor = (
        db.query(AssignmentModel)
        .filter(
            AssignmentModel.Activity_Id == data.activity_id,
            AssignmentModel.Employee_Id == data.supervisor_id,
            AssignmentModel.Role.ilike("supervisor"),
        )
        .first()
    )
    if not is_step_supervisor:
        raise HTTPException(
            status_code=403,
            detail="Unauthorized: Only an employee assigned as 'Supervisor' on this Activity can approve it.",
        )

    activity = db.query(ActivityModel).filter(ActivityModel.Activity_Id == data.activity_id).first()
    if not activity:
        raise HTTPException(status_code=404, detail="Activity not found.")

    try:
        if data.approved:
            setattr(activity, "Status", "Completed")
            setattr(activity, "End", datetime.now(timezone.utc))
        else:
            setattr(activity, "Status", "In Progress")
            setattr(activity, "End", None)

        if data.review_note:
            audit_report = ReportModel(
                EMP_ID=data.supervisor_id,
                Activity_Id=data.activity_id,
                Report_Type="Verification" if data.approved else "Rejection",
                Report_Content=data.review_note,
            )
            db.add(audit_report)
            task = db.query(TaskModel).filter(TaskModel.Task_Id == activity.Task_Id).first()
            if task:
                create_report_notifications(
                    db,
                    task,
                    reviewer,
                    "Verification" if data.approved else "Rejection",
                )

        db.commit()
        log_audit_event(
            "activity.reviewed" if data.approved else "activity.rejected",
            actor_id=reviewer.EMP_ID,
            actor_name=reviewer.EMP_Name,
            target_type="activity",
            target_id=activity.Activity_Id,
            details={"task_id": activity.Task_Id, "approved": data.approved},
        )

        return {
            "status": "success",
            "activity_id": data.activity_id,
            "new_activity_status": activity.Status,
            "end_timestamp": activity.End,
        }
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Verification failed: {str(error)}")


@router.patch("/ceo-signoff", status_code=status.HTTP_200_OK)
def ceo_final_signoff(
    data: CeoSignOffRequest,
    ceo: EmployeeModel = Depends(get_acting_ceo),
    db: Session = Depends(get_db),
):
    """Mark completed activities as fully signed off by a CEO."""
    try:
        updated_ids = []
        for act_id in data.activity_ids:
            activity = db.query(ActivityModel).filter(ActivityModel.Activity_Id == act_id).first()
            if not activity:
                raise HTTPException(status_code=404, detail=f"Activity ID {act_id} not found.")
            if getattr(activity, "Status", "") != "Completed":
                raise HTTPException(
                    status_code=400,
                    detail=f"Activity ID {act_id} is '{activity.Status}' and must be 'Completed' before marking 'Done'.",
                )
            setattr(activity, "Status", "Done")
            updated_ids.append(act_id)

        db.commit()
        log_audit_event(
            "activity.ceo_signoff",
            actor_id=ceo.EMP_ID,
            actor_name=ceo.EMP_Name,
            target_type="activities",
            details={"activity_ids": updated_ids},
        )
        return {
            "status": "success",
            "message": f"Marked {len(updated_ids)} activity/activities as Done.",
            "done_activity_ids": updated_ids,
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Final sign-off failed: {str(error)}")


@router.get("/activity/{activity_id}")
def get_activity_reports(activity_id: int, db: Session = Depends(get_db)):
    """Return reports submitted for one activity in chronological order."""
    reports = (
        db.query(ReportModel)
        .filter(ReportModel.Activity_Id == activity_id)
        .order_by(ReportModel.Creation_Date.asc())
        .all()
    )

    return {
        "activity_id": activity_id,
        "total_reports": len(reports),
        "reports": [
            {
                "report_id": report.Reports_Id,
                "author_emp_id": report.EMP_ID,
                "type": report.Report_Type,
                "content": report.Report_Content,
                "created_at": report.Creation_Date,
            }
            for report in reports
        ],
    }