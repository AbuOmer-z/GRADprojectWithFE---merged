"""Configure the FastAPI application and expose core workflow endpoints."""

# ==============================================================================
# MAIN APPLICATION ENTRYPOINT
# ==============================================================================
import mimetypes
import logging
import math
import os
from pathlib import Path

# Windows can map .css/.js to text/plain via the registry, which makes browsers refuse
# the stylesheet/script (page shows unstyled with a giant SVG). Force correct types.
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/javascript", ".js")

from datetime import datetime, timedelta, timezone
from typing import List, Optional
from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
import uvicorn

from database import (
    engine,
    Base,
    get_db,
    get_acting_ceo,
    verify_password,
    EmployeeModel,
    TaskModel,
    StepModel,
    StepDependencyModel,
    ActivityModel,
    AssignmentModel,
    ReportModel,
    NotificationModel,
    reset_id_sequence_to_max,
    sync_step_dependency_rows,
    ensure_notification_task_reference_migration,
    ensure_task_description_migration,
    ensure_task_blueprint_flag_migration,
    ensure_step_dependency_backfill,
    _inspect_table,
)
import blueprints
import activity
import reports
import assignments
import notifications
import rag
from notifications import (
    create_report_notifications,
    create_task_assignment_notifications,
    create_task_deleted_notifications,
)
from pert import compute_pert_network
from audit_log import log_audit_event

# Build the database schema and apply small compatibility migrations before routes start.
Base.metadata.create_all(bind=engine)
ensure_task_blueprint_flag_migration()
ensure_task_description_migration()
ensure_notification_task_reference_migration()
ensure_step_dependency_backfill()

app = FastAPI(
    title="Report-Centric Workflow Management API",
    description="Core local backend for managing factory workflows, tasks, step blueprints, and PERT diagrams.",
    version="1.6.1",
)
logger = logging.getLogger(__name__)


@app.middleware("http")
async def disable_frontend_asset_cache(request: Request, call_next) -> Response:
    """Prevent browser caching of frontend files that may change during development."""
    response = await call_next(request)
    path = request.url.path.lower()
    if path == "/" or path.endswith((".html", ".css", ".js")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request, validation_error: RequestValidationError):
    """Always return `detail` as a readable string so the UI never shows [object Object]."""
    parts = []
    for validation_issue in validation_error.errors():
        field_path = ".".join(str(part) for part in validation_issue.get("loc", [])[1:])
        message = validation_issue.get("msg")
        parts.append(f"{field_path}: {message}" if field_path else str(message))
    return JSONResponse(status_code=422, content={"detail": " | ".join(parts) or "Invalid request."})


app.include_router(blueprints.router)
app.include_router(activity.router)
app.include_router(reports.router)
app.include_router(assignments.router)
app.include_router(notifications.router)
app.include_router(rag.router)


class LoginRequest(BaseModel):
    """Email address and password submitted to the login endpoint."""

    email: str
    password: str


class TaskStepEditRequest(BaseModel):
    """Step edits and assignee changes included in a task update."""

    step_id: Optional[int] = None
    activity_id: Optional[int] = None
    step_name: Optional[str] = None
    duration: Optional[int] = 1
    dependencies: Optional[str] = "None"
    add_employee_ids: List[int] = Field(default_factory=list)
    remove_employee_ids: List[int] = Field(default_factory=list)


class TaskEditRequest(BaseModel):
    """New task title and replacement step list."""

    title: Optional[str] = None
    steps: List[TaskStepEditRequest] = Field(default_factory=list)


class StepCompletionReportRequest(BaseModel):
    """Required report content submitted when completing a task step."""

    report_content: str = Field(..., min_length=1, description="Required report details for completing the current step")





def _resolve_report_metadata(db: Session) -> dict:
    """Resolve report table columns and its task/activity relationship."""
    report_table = _inspect_table(db, "Report")
    report_columns = report_table["raw_cols"]

    report_id_column = report_columns.get("reports_id") or report_columns.get("report_id") or report_columns.get("id") or "Reports_Id"
    created_at_column = report_columns.get("creation_date") or report_columns.get("created_at") or report_columns.get("date") or "Creation_Date"
    content_column = report_columns.get("report_content") or report_columns.get("content") or "Report_Content"
    report_type_column = report_columns.get("report_type") or report_columns.get("type") or "Report_Type"
    employee_id_column = report_columns.get("emp_id") or report_columns.get("employee_id") or "EMP_ID"

    task_id_column = report_columns.get("task_id")
    activity_id_column = report_columns.get("activity_id")

    return {
        "table": report_table["table"],
        "raw_table": report_table["raw_table"],
        "id": f'"{report_id_column}"',
        "raw_id": report_id_column,
        "date": f'"{created_at_column}"',
        "content": f'"{content_column}"',
        "type": f'"{report_type_column}"',
        "emp": f'"{employee_id_column}"',
        "task": f'"{task_id_column}"' if task_id_column else None,
        "activity": f'"{activity_id_column}"' if activity_id_column else None,
    }


@app.get("/test-db-connection")
def test_db_connection(db: Session = Depends(get_db)):
    """Run a minimal query to verify the configured PostgreSQL connection."""
    try:
        result = db.execute(text("SELECT 1")).scalar()
        if result == 1:
            return {"status": "success", "message": "PostgreSQL database connection verified!"}
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Database connection failed: {str(error)}")


@app.post("/auth/login")
def login_employee(
    credentials: LoginRequest,
    db: Session = Depends(get_db),
):
    """Validate credentials against the stored MD5 password hash and return the employee profile."""
    employee_table = _inspect_table(db, "employee")
    employee_columns = employee_table["raw_cols"]

    employee_id_column = f'"{employee_columns.get("emp_id", "emp_id")}"'
    employee_name_column = f'"{employee_columns.get("emp_name", "emp_name")}"'
    employee_email_column = f'"{employee_columns.get("emp_email", "emp_email")}"'
    job_title_column = f'"{employee_columns.get("job_title", "job_title")}"'
    password_column = f'"{employee_columns.get("emp_pwd", "emp_pwd")}"'
    create_task_column = f'"{employee_columns.get("create_task", "create_task")}"'

    employee_record = db.execute(
        text(
            f"""
            SELECT
                {employee_id_column} AS emp_id,
                {employee_name_column} AS emp_name,
                {employee_email_column} AS emp_email,
                {job_title_column} AS job_title,
                {password_column} AS emp_pwd,
                {create_task_column} AS create_task
            FROM {employee_table["table"]}
            WHERE lower(trim({employee_email_column})) = lower(trim(:email))
            LIMIT 1
            """
        ),
        {"email": credentials.email},
    ).mappings().first()

    if not employee_record:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    stored_password = (employee_record["emp_pwd"] or "").strip()
    submitted_password = credentials.password.strip()
    password_valid = verify_password(submitted_password, stored_password)

    if not password_valid:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    is_ceo = bool(employee_record["create_task"])
    employee_id = int(employee_record["emp_id"])
    log_audit_event(
        "employee.login",
        actor_id=employee_id,
        actor_name=employee_record["emp_name"],
        target_type="employee",
        target_id=employee_id,
        details={"role": "CEO" if is_ceo else (employee_record["job_title"] or "Employee")},
    )
    return {
        "emp_id": employee_record["emp_id"],
        "name": employee_record["emp_name"],
        "email": employee_record["emp_email"],
        "role": "CEO" if is_ceo else (employee_record["job_title"] or "Employee"),
        "job_title": employee_record["job_title"],
        "create_task": is_ceo,
    }


@app.get("/employees")
def get_all_employees(db: Session = Depends(get_db)):
    """Return employee profiles used to populate workspace and assignment views."""
    employees = db.query(EmployeeModel).order_by(EmployeeModel.EMP_ID.asc()).all()
    return [
        {
            "emp_id": employee.EMP_ID,
            "name": employee.EMP_Name,
            "email": employee.EMP_Email,
            "role": "CEO" if getattr(employee, "create_task", False) else (employee.Job_Title or "Employee"),
            "job_title": employee.Job_Title or "Employee",
            "create_task": bool(employee.create_task),
        }
        for employee in employees
    ]


_CANONICAL_ACTIVITY_STATUSES = {
    "COMPLETED": "COMPLETED",
    "DONE": "COMPLETED",
    "VERIFIED": "COMPLETED",
    "IN PROGRESS": "IN_PROGRESS",
    "IN_PROGRESS": "IN_PROGRESS",
    "INPROGRESS": "IN_PROGRESS",
    "ACTIVE": "IN_PROGRESS",
    "RUNNING": "IN_PROGRESS",
    "STARTED": "IN_PROGRESS",
    "SCHEDULED": "SCHEDULED",
    "PENDING": "SCHEDULED",
}


def _canonical_activity_status(raw_status: object) -> str:
    """Map stored activity statuses to the canonical API tokens used by the UI."""
    token = str(raw_status or "").strip().upper().replace("-", "_")
    return _CANONICAL_ACTIVITY_STATUSES.get(token, token or "SCHEDULED")


def _build_live_tasks_list(db: Session, filter_emp_id: Optional[int] = None):
    """Build live task responses with ordered steps, assignees, and PERT data."""
    task_query = db.query(TaskModel)
    if filter_emp_id is not None:
        assigned_task_ids = (
            db.query(ActivityModel.Task_Id)
            .join(AssignmentModel, AssignmentModel.Activity_Id == ActivityModel.Activity_Id)
            .filter(AssignmentModel.Employee_Id == filter_emp_id)
            .distinct()
            .all()
        )
        task_ids = [task_id for (task_id,) in assigned_task_ids]
        task_query = task_query.filter(TaskModel.Task_Id.in_(task_ids))
    tasks = task_query.order_by(TaskModel.Task_Id.asc()).all()
    employee_name_by_id = {
        employee.EMP_ID: employee.EMP_Name
        for employee in db.query(EmployeeModel).all()
    }
    predecessor_ids_by_step = {}
    for dependency_row in db.query(StepDependencyModel).all():
        predecessor_ids_by_step.setdefault(int(dependency_row.Step_Id), set()).add(
            int(dependency_row.Depends_On_Step_Id)
        )
    task_results = []

    for task in tasks:
        ordered_steps = sorted(task.steps, key=lambda step: step.STEP_ID)
        task_uses_dependency_rows = any(
            int(step.STEP_ID) in predecessor_ids_by_step for step in ordered_steps
        )
        position_by_step_id = {
            int(step.STEP_ID): step_index for step_index, step in enumerate(ordered_steps)
        }
        activities = (
            db.query(ActivityModel)
            .filter(ActivityModel.Task_Id == task.Task_Id)
            .order_by(ActivityModel.Activity_Id.asc())
            .all()
        )
        if not activities:
            continue

        task_ceo_id = getattr(task, "CEO_ID", None)
        ceo_name = (
            employee_name_by_id.get(task_ceo_id, f"Emp #{task_ceo_id}")
            if task_ceo_id is not None
            else "CEO"
        )
        activity_by_step_id = {
            activity.Step_Id: activity for activity in activities
        }
        all_assignees_by_id = {}
        steps_payload = []
        completed_count = 0
        current_step_index = 0
        found_current_step = False

        for step_index, step in enumerate(ordered_steps):
            activity = activity_by_step_id.get(step.STEP_ID)
            primary_assignee = None
            step_assignees = []
            raw_status = activity.Status if activity and activity.Status else "Pending"

            # Completed activities feed their real elapsed days back into the
            # PERT schedule (rounded up to whole days, minimum one day).
            actual_duration_days = None
            if (
                activity
                and raw_status in ("Completed", "Done")
                and activity.Start is not None
                and activity.End is not None
            ):
                elapsed_seconds = (activity.End - activity.Start).total_seconds()
                actual_duration_days = max(1, math.ceil(elapsed_seconds / 86400))

            if activity:
                if raw_status in ("Completed", "Done"):
                    completed_count += 1
                elif not found_current_step:
                    current_step_index = step_index
                    found_current_step = True

                assignments_for_activity = (
                    db.query(AssignmentModel)
                    .filter(AssignmentModel.Activity_Id == activity.Activity_Id)
                    .all()
                )
                for assignment in assignments_for_activity:
                    employee_name = employee_name_by_id.get(
                        assignment.Employee_Id,
                        f"Emp #{assignment.Employee_Id}",
                    )
                    all_assignees_by_id[assignment.Employee_Id] = {
                        "emp_id": assignment.Employee_Id,
                        "name": employee_name,
                    }
                    step_assignees.append({
                        "emp_id": assignment.Employee_Id,
                        "name": employee_name,
                        "role": assignment.Role,
                    })
                    if not primary_assignee:
                        primary_assignee = {
                            "emp_id": assignment.Employee_Id,
                            "name": employee_name,
                        }

            steps_payload.append(
                {
                    "db_step_id": step.STEP_ID,
                    "activity_id": activity.Activity_Id if activity else None,
                    "step_id": f"STP-{step_index + 1:02d}",
                    "step_name": step.Step_Name,
                    "duration_days": step.Duration or 1,
                    "actual_duration_days": actual_duration_days,
                    "dependency": (
                        ",".join(
                            f"STP-{position_by_step_id[predecessor_id] + 1:02d}"
                            for predecessor_id in sorted(predecessor_ids_by_step.get(int(step.STEP_ID), set()))
                            if predecessor_id in position_by_step_id
                        )
                        if task_uses_dependency_rows
                        else ("None" if step_index == 0 else (step.Dependencies if (step.Dependencies and step.Dependencies != "None") else ""))
                    ),
                    "status": _canonical_activity_status(raw_status),
                    "assignee": primary_assignee,
                    "assignees": step_assignees,
                }
            )

        if filter_emp_id is not None and filter_emp_id not in all_assignees_by_id:
            continue

        if completed_count == len(ordered_steps) and len(ordered_steps) > 0:
            current_step_index = len(ordered_steps) - 1
            overall_status = "COMPLETED"
            stage_text = f"Completed ({completed_count}/{len(ordered_steps)})"
        else:
            overall_status = "IN_PROGRESS"
            stage_text = f"Step {current_step_index + 1} of {max(1, len(ordered_steps))}"

        current_step = (
            steps_payload[current_step_index]
            if steps_payload
            else {"step_id": "STP-01", "step_name": "Step 1"}
        )
        pert_data = compute_pert_network(steps_payload)
        scheduled_start = next(
            (activity.Start for activity in activities if activity.Start is not None),
            None,
        )
        start_date = scheduled_start.date() if scheduled_start else None
        end_date = (
            start_date + timedelta(days=pert_data["project_duration_days"])
            if start_date
            else None
        )

        task_results.append(
            {
                "db_task_id": task.Task_Id,
                "task_id": f"TSK-{task.Task_Id}",
                "title": task.task_name,
                "ceo_name": ceo_name,
                "current_step_index": current_step_index,
                "steps": steps_payload,
                "current_step": f"{current_step['step_id']}: {current_step['step_name']}",
                "stage": stage_text,
                "status": overall_status,
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": end_date.isoformat() if end_date else None,
                "assignees": list(all_assignees_by_id.values()),
                "pert": pert_data,
            }
        )

    return task_results


@app.get("/tasks")
def get_live_tasks(emp_id: Optional[int] = Query(default=None), db: Session = Depends(get_db)):
    """Return live tasks, optionally limited to tasks assigned to one employee."""
    return _build_live_tasks_list(db, filter_emp_id=emp_id)


@app.delete("/tasks/{task_id}")
def delete_live_task(
    task_id: int,
    ceo: EmployeeModel = Depends(get_acting_ceo),
    db: Session = Depends(get_db),
):
    """Delete a task and its dependent records after CEO authorization."""
    task = db.query(TaskModel).filter(TaskModel.Task_Id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    task_name = task.task_name

    assigned_employee_ids = {
        employee_id
        for (employee_id,) in (
            db.query(AssignmentModel.Employee_Id)
            .join(ActivityModel, ActivityModel.Activity_Id == AssignmentModel.Activity_Id)
            .filter(ActivityModel.Task_Id == task_id)
            .distinct()
            .all()
        )
    }

    try:
        create_task_deleted_notifications(db, task.task_name, assigned_employee_ids)
        report_meta = _resolve_report_metadata(db)
        report_conditions = []
        if report_meta["task"]:
            report_conditions.append(f'{report_meta["task"]} = :task_id')
        if report_meta["activity"]:
            activity_meta = _inspect_table(db, "Activity")
            activity_id_col = f'"{activity_meta["raw_cols"].get("activity_id", "Activity_Id")}"'
            activity_task_col = f'"{activity_meta["raw_cols"].get("task_id", "Task_Id")}"'
            report_conditions.append(
                f'{report_meta["activity"]} IN ('
                f'SELECT {activity_id_col} FROM {activity_meta["table"]} '
                f'WHERE {activity_task_col} = :task_id)'
            )
        if report_conditions:
            deleted_report_ids = db.execute(
                text(
                    f'SELECT {report_meta["id"]} FROM {report_meta["table"]} '
                    f'WHERE {" OR ".join(report_conditions)}'
                ),
                {"task_id": task_id},
            ).scalars().all()
            db.execute(
                text(
                    f'DELETE FROM {report_meta["table"]} '
                    f'WHERE {" OR ".join(report_conditions)}'
                ),
                {"task_id": task_id},
            )
            if deleted_report_ids:
                reset_id_sequence_to_max(
                    db,
                    report_meta["raw_table"],
                    report_meta["raw_id"],
                )

        task_activity_ids = db.query(ActivityModel.Activity_Id).filter(ActivityModel.Task_Id == task_id)
        db.query(AssignmentModel).filter(
            AssignmentModel.Activity_Id.in_(task_activity_ids)
        ).delete(synchronize_session=False)
        db.query(ActivityModel).filter(
            ActivityModel.Task_Id == task_id
        ).delete(synchronize_session=False)
        db.query(StepModel).filter(
            StepModel.Task_Id == task_id
        ).delete(synchronize_session=False)
        db.query(TaskModel).filter(
            TaskModel.Task_Id == task_id
        ).delete(synchronize_session=False)
        reset_id_sequence_to_max(
            db,
            TaskModel.__tablename__,
            TaskModel.Task_Id.name,
        )
        db.commit()
        log_audit_event(
            "task.deleted",
            actor_id=ceo.EMP_ID,
            actor_name=ceo.EMP_Name,
            target_type="task",
            target_id=task_id,
            details={"task_name": task_name},
        )
        return {"status": "success", "task_id": task_id}
    except Exception:
        db.rollback()
        logger.exception("Failed to delete task %s", task_id)
        raise HTTPException(status_code=500, detail="Failed to delete task.")


@app.put("/tasks/{task_id}")
def edit_live_task(
    task_id: int,
    data: TaskEditRequest,
    ceo: EmployeeModel = Depends(get_acting_ceo),
    db: Session = Depends(get_db),
):
    """Update a live task's title, steps, dependencies, and assignments."""
    clean_title = (data.title or "").strip()
    if not clean_title:
        raise HTTPException(status_code=400, detail="Task title cannot be empty.")

    valid_steps = [step for step in data.steps if step.step_name and step.step_name.strip()]
    if not valid_steps:
        raise HTTPException(status_code=400, detail="A task must contain at least one named step.")

    task = db.query(TaskModel).filter(TaskModel.Task_Id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")

    existing_steps = sorted(task.steps, key=lambda step: step.STEP_ID)
    existing_by_id = {step.STEP_ID: step for step in existing_steps}
    requested_step_ids = [step.step_id for step in valid_steps if step.step_id is not None]
    if len(requested_step_ids) != len(set(requested_step_ids)):
        raise HTTPException(status_code=400, detail="A step cannot appear more than once.")
    if any(step_id not in existing_by_id for step_id in requested_step_ids):
        raise HTTPException(status_code=400, detail="A step does not belong to this task.")

    removed_steps = [step for step in existing_steps if step.STEP_ID not in requested_step_ids]
    if any(step.activities for step in removed_steps):
        raise HTTPException(
            status_code=409,
            detail="Cannot remove a step that has workflow activity history."
        )

    activities = (
        db.query(ActivityModel)
        .filter(ActivityModel.Task_Id == task.Task_Id)
        .order_by(ActivityModel.Activity_Id.asc())
        .all()
    )
    activities_by_step = {}
    for activity_row in activities:
        activities_by_step.setdefault(activity_row.Step_Id, []).append(activity_row)

    employees_to_add = {
        employee_id
        for step in valid_steps
        for employee_id in step.add_employee_ids
    }
    existing_employee_rows = (
        db.query(EmployeeModel)
        .filter(EmployeeModel.EMP_ID.in_(employees_to_add))
        .all()
        if employees_to_add
        else []
    )
    employee_by_id = {employee.EMP_ID: employee for employee in existing_employee_rows}
    missing_employee_ids = employees_to_add.difference(employee_by_id)
    if missing_employee_ids:
        raise HTTPException(
            status_code=404,
            detail=f"Employee ID {min(missing_employee_ids)} not found."
        )

    for step in valid_steps:
        if (
            len(step.add_employee_ids) != len(set(step.add_employee_ids))
            or len(step.remove_employee_ids) != len(set(step.remove_employee_ids))
        ):
            raise HTTPException(status_code=400, detail="Duplicate employee IDs are not allowed.")
        if set(step.add_employee_ids).intersection(step.remove_employee_ids):
            raise HTTPException(
                status_code=400,
                detail="An employee cannot be added and removed from the same step."
            )
        if step.step_id is None and step.activity_id is not None:
            raise HTTPException(status_code=400, detail="New steps cannot reference an existing activity.")
        if step.step_id is not None:
            step_activities = activities_by_step.get(step.step_id, [])
            activity_ids = {activity_row.Activity_Id for activity_row in step_activities}
            if step_activities and step.activity_id not in activity_ids:
                raise HTTPException(status_code=400, detail="Activity does not belong to the selected step.")
            if not step_activities and step.activity_id is not None:
                raise HTTPException(status_code=400, detail="The selected step has no matching activity.")

    activity_template = activities[0] if activities else None
    new_steps = []
    newly_assigned_employee_ids = set()
    try:
        task.task_name = clean_title
        activity_targets = []

        for idx, step_data in enumerate(valid_steps):
            clean_step_name = step_data.step_name.strip()
            valid_prior = {f"STP-{prior + 1:02d}" for prior in range(idx)}
            dependency_tokens = [
                token.strip().upper()
                for token in (step_data.dependencies or "").split(",")
                if token.strip() and token.strip().lower() != "none"
            ]
            dependency_tokens = [token for token in dependency_tokens if token in valid_prior]
            dependency = "None" if idx == 0 or not dependency_tokens else ",".join(dependency_tokens)
            new_step = StepModel(
                Step_Name=clean_step_name,
                Dependencies=dependency,
                Duration=max(1, int(step_data.duration or 1)),
                Task_Id=task.Task_Id,
            )
            db.add(new_step)
            db.flush()
            new_steps.append(new_step)

            old_step = existing_by_id.get(step_data.step_id) if step_data.step_id is not None else None
            old_activities = activities_by_step.get(old_step.STEP_ID, []) if old_step else []
            if old_activities:
                for old_activity in old_activities:
                    old_activity.step = new_step
                target_activity = next(
                    activity_row
                    for activity_row in old_activities
                    if activity_row.Activity_Id == step_data.activity_id
                )
            else:
                target_activity = ActivityModel(
                    Task_Id=task.Task_Id,
                    Step_Id=new_step.STEP_ID,
                    Start=activity_template.Start if activity_template else None,
                    End=None,
                    Status="Scheduled",
                )
                db.add(target_activity)
                db.flush()
            activity_targets.append((step_data, target_activity))

        db.flush()
        for old_step in existing_steps:
            db.delete(old_step)

        sync_step_dependency_rows(db, new_steps)

        for step_data, target_activity in activity_targets:
            current_assignments = {
                assignment.Employee_Id: assignment
                for assignment in db.query(AssignmentModel)
                .filter(AssignmentModel.Activity_Id == target_activity.Activity_Id)
                .all()
            }
            for employee_id in step_data.remove_employee_ids:
                assignment = current_assignments.get(employee_id)
                if assignment:
                    db.delete(assignment)
            for employee_id in step_data.add_employee_ids:
                if employee_id in current_assignments:
                    continue
                employee = employee_by_id[employee_id]
                db.add(AssignmentModel(
                    Activity_Id=target_activity.Activity_Id,
                    Employee_Id=employee_id,
                    Role=employee.Job_Title or "Worker",
                ))
                newly_assigned_employee_ids.add(employee_id)

        if newly_assigned_employee_ids:
            create_task_assignment_notifications(db, task, newly_assigned_employee_ids)
        response = {
            "status": "success",
            "task_id": task.Task_Id,
            "title": clean_title,
            "total_steps": len(new_steps),
        }
        db.commit()
        log_audit_event(
            "task.updated",
            actor_id=ceo.EMP_ID,
            actor_name=ceo.EMP_Name,
            target_type="task",
            target_id=task.Task_Id,
            details={"task_name": clean_title, "step_count": len(new_steps)},
        )
        return response
    except HTTPException:
        db.rollback()
        raise
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to update task: {str(error)}")


@app.get("/pert/{task_id}")
def get_task_pert_diagram(task_id: str, db: Session = Depends(get_db)):
    """Return PERT diagram data for one live task."""
    numeric_id = _parse_numeric_task_id(task_id)
    live_tasks = _build_live_tasks_list(db)
    for task in live_tasks:
        if task["db_task_id"] == numeric_id:
            return {
                "task_id": task["task_id"],
                "title": task["title"],
                **task["pert"],
            }
    raise HTTPException(status_code=404, detail=f"Task #{numeric_id} not found or has no active steps.")


@app.post("/tasks/{task_id}/advance")
def advance_task_step(
    task_id: str,
    data: StepCompletionReportRequest,
    emp_id: int = Query(...),
    db: Session = Depends(get_db),
):
    """Save a step-completion report and advance the task to its next step."""
    numeric_id = _parse_numeric_task_id(task_id)
    task_obj = db.query(TaskModel).filter(TaskModel.Task_Id == numeric_id).first()
    if not task_obj:
        raise HTTPException(status_code=404, detail=f"Task #{numeric_id} not found.")

    report_content = data.report_content.strip()
    if not report_content:
        raise HTTPException(status_code=400, detail="Report details are required to complete a step.")

    employee = db.query(EmployeeModel).filter(EmployeeModel.EMP_ID == emp_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found.")

    sorted_steps = sorted(
        task_obj.steps,
        key=lambda step: step.STEP_ID,
    )
    activities = (
        db.query(ActivityModel)
        .filter(ActivityModel.Task_Id == numeric_id)
        .order_by(ActivityModel.Activity_Id.asc())
        .all()
    )
    activity_by_step_id = {
        activity.Step_Id: activity
        for activity in activities
    }

    active_step_index = None
    active_step = None
    active_activity = None
    for step_index, step in enumerate(sorted_steps):
        activity = activity_by_step_id.get(step.STEP_ID)
        if activity and activity.Status not in ("Completed", "Done"):
            active_step_index = step_index
            active_step = step
            active_activity = activity
            break

    if active_step is None or active_activity is None or active_step_index is None:
        raise HTTPException(status_code=400, detail="All steps for this task are already completed.")

    assignment = db.query(AssignmentModel).filter(
        AssignmentModel.Activity_Id == active_activity.Activity_Id,
        AssignmentModel.Employee_Id == emp_id,
    ).first()
    if not assignment:
        raise HTTPException(
            status_code=403,
            detail="You must be assigned to the current step to submit its completion report.",
        )

    report_type = (
        "Completion Sign-Off"
        if active_step_index == len(sorted_steps) - 1
        else "Progress Update"
    )
    try:
        completion_report = ReportModel(
            EMP_ID=emp_id,
            Activity_Id=active_activity.Activity_Id,
            Report_Type=report_type,
            Report_Content=report_content,
        )
        db.add(completion_report)
        create_report_notifications(db, task_obj, employee, report_type)

        active_activity.Status = "Completed"
        active_activity.End = datetime.now(timezone.utc)
        if active_step_index + 1 < len(sorted_steps):
            next_activity = activity_by_step_id.get(
                sorted_steps[active_step_index + 1].STEP_ID
            )
            if next_activity and next_activity.Status not in ("Completed", "Done"):
                next_activity.Status = "In Progress"

        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to save the completion report and update the step.",
        ) from exc

    log_audit_event(
        "activity.step_completed",
        actor_id=employee.EMP_ID,
        actor_name=employee.EMP_Name,
        target_type="task",
        target_id=task_obj.Task_Id,
        details={
            "activity_id": active_activity.Activity_Id,
            "step_id": active_step.STEP_ID,
            "step_name": active_step.Step_Name,
            "report_type": report_type,
        },
    )

    updated = [
        task
        for task in _build_live_tasks_list(db)
        if task["db_task_id"] == numeric_id
    ]
    result = updated[0] if updated else {"status": "ok"}
    result["completion_report_type"] = report_type
    result["report_id"] = completion_report.Reports_Id
    return result


@app.get("/dashboard/summary")
def get_dashboard_summary(db: Session = Depends(get_db)):
    """Calculate dashboard totals and employee workload summaries."""
    live_tasks = _build_live_tasks_list(db)
    employees = db.query(EmployeeModel).order_by(EmployeeModel.EMP_ID.asc()).all()
    all_activities = db.query(ActivityModel).all()

    rep = _resolve_report_metadata(db)
    total_reports = db.execute(text(f"SELECT COUNT(*) FROM {rep['table']}")).scalar() or 0
    verified_reports = (
        db.execute(
            text(f"SELECT COUNT(*) FROM {rep['table']} WHERE {rep['type']} = 'Completion Sign-Off'")
        ).scalar()
        or 0
    )

    completed_activities = sum(
        1
        for activity in all_activities
        if (activity.Status or "") in ("Completed", "Done")
    )
    pending_activities = sum(
        1
        for activity in all_activities
        if (activity.Status or "") not in ("Completed", "Done")
    )
    total_pert_nodes = sum(len(task["steps"]) for task in live_tasks)

    team_load = []
    assigned_emp_ids = set()
    for emp in employees:
        emp_tasks = [
            task["task_id"]
            for task in live_tasks
            if any(
                assignee["emp_id"] == emp.EMP_ID
                for assignee in task["assignees"]
            )
        ]
        if emp_tasks:
            assigned_emp_ids.add(emp.EMP_ID)
        team_load.append(
            {
                "emp_id": emp.EMP_ID,
                "name": emp.EMP_Name,
                "role": "CEO" if getattr(emp, "create_task", False) else (emp.Job_Title or "Employee"),
                "task_ids": emp_tasks,
                "active_count": len(emp_tasks),
            }
        )

    return {
        "total_workflows": len(live_tasks),
        "total_pert_nodes": total_pert_nodes,
        "completed_steps": completed_activities,
        "pending_steps": pending_activities,
        "total_employees": len(employees),
        "assigned_employees_count": len(assigned_emp_ids),
        "total_reports": total_reports,
        "verified_reports": verified_reports,
        "team_load": team_load,
    }


def _parse_numeric_task_id(raw_task_id: str | int) -> int:
    """Convert a numeric or ``TSK-`` task identifier into its database ID."""
    if isinstance(raw_task_id, int):
        return raw_task_id
    cleaned = str(raw_task_id).strip().upper().replace("TSK-", "")
    if not cleaned.isdigit():
        raise HTTPException(status_code=400, detail=f"Invalid Task ID format: {raw_task_id}")
    return int(cleaned)


BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8090"))
    uvicorn.run(app, host="127.0.0.1", port=port)