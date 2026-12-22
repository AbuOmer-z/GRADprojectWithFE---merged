"""Legacy-compatible FastAPI routes used by the browser frontend.

This module contains read and write endpoints that present SQLAlchemy models in
the small JSON shapes expected by older frontend code.  New endpoints should
be added to the feature-specific modules (for example ``blueprints`` or
``reports``) when possible; keep these routes only for legacy compatibility.
"""

from datetime import datetime
# Imports datetime from the datetime module.
from typing import Any, Dict, List, Optional, Set, Tuple, cast
# Imports Any, Dict, List, Optional, Set, Tuple, cast from the typing module.

from fastapi import APIRouter, Depends, HTTPException
# Imports APIRouter, Depends, HTTPException from the fastapi module.
from pydantic import BaseModel
# Imports BaseModel from the pydantic module.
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
    ReportModel,
    # Continues constructing the data structure or argument list.
    StepDependencyModel,
    # Continues constructing the data structure or argument list.
    StepModel,
    # Continues constructing the data structure or argument list.
    TaskModel,
    # Continues constructing the data structure or argument list.
    verify_password,
    # Continues constructing the data structure or argument list.
    get_db,
    # Continues constructing the data structure or argument list.
)
# Closes the surrounding data structure or expression.

router = APIRouter(tags=["Frontend API"])


class LoginRequest(BaseModel):
# Defines the LoginRequest class.
    """Credentials accepted by the login endpoint."""

    email: Optional[str] = None
    # Continues the surrounding application logic.
    emp_name: Optional[str] = None
    # Continues the surrounding application logic.
    password: Optional[str] = None
    # Continues the surrounding application logic.


class BlueprintStepIn(BaseModel):
# Defines the BlueprintStepIn class.
    """One step in a blueprint creation request."""

    step_name: str
    # Continues the surrounding application logic.
    duration: int = 1
    # Continues the surrounding application logic.
    dependencies: Optional[str] = "None"


class BlueprintCreateIn(BaseModel):
# Defines the BlueprintCreateIn class.
    """Blueprint details and steps submitted by a frontend client."""

    task_name: str
    # Continues the surrounding application logic.
    created_by: Optional[int] = None
    # Continues the surrounding application logic.
    steps: List[BlueprintStepIn]
    # Continues the surrounding application logic.


# ==============================================================================
# Serialization helpers
# ==============================================================================
# These helpers keep route functions focused on database queries and business
# rules.  They also protect JSON responses from nullable ORM values.


def _has_datetime(value: Any) -> bool:
# Defines the _has_datetime function.
    """Return whether a database value is a datetime instance."""
    return value is not None and isinstance(value, datetime)
    # Returns the computed result to the caller.
# End of _has_datetime


def _as_bool(value: Any) -> bool:
# Defines the _as_bool function.
    """Convert a nullable database value to a boolean."""
    return bool(value) if value is not None else False
    # Returns the computed result to the caller.
# End of _as_bool


def _as_int(value: Any, default: int = 0) -> int:
# Defines the _as_int function.
    """Convert a nullable database value to an integer with a default."""
    if value is None:
    # Checks whether the condition is true before running this branch.
        return default
        # Returns the computed result to the caller.
    return int(cast(int, value))
    # Returns the computed result to the caller.
# End of _as_int


def _as_str(value: Any, default: str = "") -> str:
    """Convert a nullable database value to a string with a default."""
    if value is None:
    # Checks whether the condition is true before running this branch.
        return default
        # Returns the computed result to the caller.
    return str(cast(str, value))
    # Returns the computed result to the caller.
# End of _as_str


def _employee_id(employee: EmployeeModel) -> int:
# Defines the _employee_id function.
    """Read the employee primary key consistently for API responses."""
    return _as_int(getattr(employee, "EMP_ID", getattr(employee, "Employee_Id", 0)))
# End of _employee_id


def _employee_name(employee: EmployeeModel) -> str:
# Defines the _employee_name function.
    """Read an employee name without depending on legacy attribute names."""
    return _as_str(getattr(employee, "EMP_Name", getattr(employee, "Emp_Name", "Employee")))
# End of _employee_name


def _employee_role(employee: EmployeeModel) -> str:
# Defines the _employee_role function.
    """Read an employee role or fall back to the legacy staff label."""
    return _as_str(getattr(employee, "Job_Title", getattr(employee, "Role", "Staff")))
# End of _employee_role


def _task_id(task: TaskModel) -> int:
# Defines the _task_id function.
    """Read a task primary key consistently for API responses."""
    return _as_int(getattr(task, "Task_Id", 0))
# End of _task_id


def _task_name(task: TaskModel) -> str:
# Defines the _task_name function.
    """Read a task name from the current or legacy task model attribute."""
    task_id = _task_id(task)
    # Stores the computed value in task_id.
    return _as_str(getattr(task, "task_name", f"Task #{task_id}"))
# End of _task_name


def _datetime_iso(value: Any) -> Optional[str]:
# Defines the _datetime_iso function.
    """Serialize a datetime value to ISO 8601, or return ``None``."""
    return value.isoformat() if _has_datetime(value) else None
    # Returns the computed result to the caller.
# End of _datetime_iso


# ==============================================================================
# Authentication
# ==============================================================================

@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
# Defines the login function.
    """Authenticate a legacy frontend client and migrate its password hash."""
    employees = db.query(EmployeeModel).all()
    # Stores the computed value in employees.
    login_identifier = (payload.email or payload.emp_name or "").strip().lower()

    for employee in employees:
    # Iterates over items from the specified collection.
        employee_email = _as_str(getattr(employee, "EMP_Email", None)).strip().lower()
        employee_name = _employee_name(employee).strip().lower()
        # Stores the computed value in employee_name.
        stored_password = _as_str(getattr(employee, "EMP_PWD", None))

        matched_user = bool(login_identifier) and (
        # Stores the computed value in matched_user.
            login_identifier == employee_email or login_identifier == employee_name
            # Stores the computed value in login_identifier.
        )
        # Closes the surrounding data structure or expression.
        password_valid = bool(payload.password) and verify_password(payload.password, stored_password)
        # Stores the computed value in password_valid.

        if matched_user and password_valid:
        # Checks whether the condition is true before running this branch.
            can_create_tasks = _as_bool(getattr(employee, "create_task", False))
            return {
            # Returns the computed result to the caller.
                "authenticated": True,
                "employee": {
                    "employee_id": _employee_id(employee),
                    "name": _employee_name(employee),
                    "role": _employee_role(employee),
                    "create_task": can_create_tasks,
                },
                # Continues constructing the data structure or argument list.
            }
            # Closes the surrounding data structure or expression.

    raise HTTPException(status_code=401, detail="Invalid credentials.")
# End of login


# ==============================================================================
# Employees
# ==============================================================================

@router.get("/employees")
def list_employees(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
# Defines the list_employees function.
    """Return employee summaries and active assignment counts."""
    employees = db.query(EmployeeModel).all()
    # Stores the computed value in employees.
    assignments = db.query(AssignmentModel).all()
    # Stores the computed value in assignments.

    active_by_emp: Dict[int, int] = {}
    # Continues the surrounding application logic.
    for assignment in assignments:
    # Iterates over items from the specified collection.
        employee_id = _as_int(getattr(assignment, "Employee_Id", 0))
        if employee_id > 0:
        # Checks whether the condition is true before running this branch.
            active_by_emp[employee_id] = active_by_emp.get(employee_id, 0) + 1
            # Stores the computed value in active_by_emp[employee_id].

    result = []
    # Stores the computed value in result.
    for employee in employees:
    # Iterates over items from the specified collection.
        employee_id = _employee_id(employee)
        # Stores the computed value in employee_id.
        result.append(
        # Calls result.append and processes the operation.
            {
            # Continues constructing the data structure or argument list.
                "employee_id": employee_id,
                "name": _employee_name(employee),
                "role": _employee_role(employee),
                "create_task": _as_bool(getattr(employee, "create_task", False)),
                "active_assignments": active_by_emp.get(employee_id, 0),
            }
            # Closes the surrounding data structure or expression.
        )
        # Closes the surrounding data structure or expression.
    return result
    # Returns the computed result to the caller.
# End of list_employees


# ==============================================================================
# Blueprints
# ==============================================================================

@router.get("/factory/blueprints")
def get_blueprints(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
# Defines the get_blueprints function.
    """Return saved task templates and their ordered steps."""
    tasks = db.query(TaskModel).order_by(TaskModel.Task_Id.desc()).all()
    # Stores the computed value in tasks.
    output = []
    # Stores the computed value in output.

    for task in tasks:
    # Iterates over items from the specified collection.
        task_id = _task_id(task)
        # Stores the computed value in task_id.
        steps = (
        # Stores the computed value in steps.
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
        total_duration = sum(
        # Stores the computed value in total_duration.
            max(_as_int(getattr(step, "Duration", 1), 1), 1)
            for step in steps
            # Iterates over items from the specified collection.
        )
        # Closes the surrounding data structure or expression.
        output.append(
        # Calls output.append and processes the operation.
            {
            # Continues constructing the data structure or argument list.
                "task_id": task_id,
                "task_name": _task_name(task),
                "total_duration": total_duration,
                "step_count": len(steps),
                "steps": [
                    {
                    # Continues constructing the data structure or argument list.
                        "step_id": _as_int(getattr(step, "STEP_ID", 0)),
                        "step_name": _as_str(getattr(step, "Step_Name", "")),
                        "duration": _as_int(getattr(step, "Duration", 1), 1),
                        "dependencies": _as_str(getattr(step, "Dependencies", "None")),
                    }
                    # Closes the surrounding data structure or expression.
                    for step in steps
                    # Iterates over items from the specified collection.
                ],
                # Continues constructing the data structure or argument list.
            }
            # Closes the surrounding data structure or expression.
        )
        # Closes the surrounding data structure or expression.
    return output
    # Returns the computed result to the caller.
# End of get_blueprints


@router.post("/factory/blueprints")
def create_blueprint(payload: BlueprintCreateIn, db: Session = Depends(get_db)) -> Dict[str, Any]:
# Defines the create_blueprint function.
    """Create a blueprint and persist its steps and dependency relationships."""
    if not payload.task_name.strip():
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=400, detail="Task name is required.")
    if not payload.steps:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=400, detail="At least one step is required.")

    creator = None
    # Stores the computed value in creator.
    if payload.created_by is not None:
    # Checks whether the condition is true before running this branch.
        creator = db.query(EmployeeModel).filter(EmployeeModel.EMP_ID == payload.created_by).first()
        # Stores the computed value in creator.
    if creator is None:
    # Checks whether the condition is true before running this branch.
        creator = db.query(EmployeeModel).order_by(EmployeeModel.EMP_ID.asc()).first()
        # Stores the computed value in creator.
    if creator is None:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=400, detail="At least one employee is required to create a task.")

    new_task = TaskModel(
    # Stores the computed value in new_task.
        task_name=payload.task_name.strip(),
        # Stores the computed value in Name.
        CEO_ID=_employee_id(creator),
        # Stores the computed value in CEO_ID.
        Is_Blueprint=True,
        # Stores the computed value in Is_Blueprint.
    )
    # Closes the surrounding data structure or expression.
    db.add(new_task)
    # Calls db.add and processes the operation.
    db.flush()
    # Calls db.flush and processes the operation.

    task_id = _as_int(getattr(new_task, "Task_Id", 0))
    created_steps: List[StepModel] = []
    # Continues the surrounding application logic.

    for step_input in payload.steps:
    # Iterates over items from the specified collection.
        step_obj = StepModel(
        # Stores the computed value in step_obj.
            Task_Id=task_id,
            # Stores the computed value in Task_Id.
            Step_Name=step_input.step_name.strip(),
            # Stores the computed value in Step_Name.
            Duration=max(int(step_input.duration), 1),
            # Stores the computed value in Duration.
            Dependencies=(step_input.dependencies or "None").strip(),
        )
        # Closes the surrounding data structure or expression.
        db.add(step_obj)
        # Calls db.add and processes the operation.
        created_steps.append(step_obj)
        # Calls created_steps.append and processes the operation.

    db.flush()
    # Calls db.flush and processes the operation.

    step_id_by_name = {
    # Stores the computed value in step_id_by_name.
        _as_str(getattr(step, "Step_Name", "")).strip().lower(): _as_int(getattr(step, "STEP_ID", 0))
        for step in created_steps
        # Iterates over items from the specified collection.
    }
    # Closes the surrounding data structure or expression.
    step_id_by_position = {
    # Stores the computed value in step_id_by_position.
        str(step_index + 1): _as_int(getattr(step, "STEP_ID", 0))
        for step_index, step in enumerate(created_steps)
        # Iterates over items from the specified collection.
    }
    # Closes the surrounding data structure or expression.

    seen_dependency_edges: Set[Tuple[int, int]] = set()
    # Continues the surrounding application logic.
    for step in created_steps:
    # Iterates over items from the specified collection.
        dependency_text = _as_str(getattr(step, "Dependencies", "")).strip()
        if not dependency_text or dependency_text.lower() in {"none", "null", "n/a"}:
            continue
            # Skips to the next iteration of the current loop.

        step_id = _as_int(getattr(step, "STEP_ID", 0))
        for dependency_label in dependency_text.split(","):
            normalized_dependency = dependency_label.strip().lower()
            # Stores the computed value in normalized_dependency.
            if not normalized_dependency or normalized_dependency in {"none", "null"}:
                continue
                # Skips to the next iteration of the current loop.
            predecessor_step_id = (
            # Stores the computed value in predecessor_step_id.
                step_id_by_name.get(normalized_dependency)
                # Calls step_id_by_name.get and processes the operation.
                or step_id_by_position.get(normalized_dependency)
                # Continues the surrounding application logic.
            )
            # Closes the surrounding data structure or expression.
            if predecessor_step_id and predecessor_step_id != step_id:
            # Checks whether the condition is true before running this branch.
                dependency_edge = (step_id, predecessor_step_id)
                # Stores the computed value in dependency_edge.
                if dependency_edge not in seen_dependency_edges:
                # Checks whether the condition is true before running this branch.
                    seen_dependency_edges.add(dependency_edge)
                    # Calls seen_dependency_edges.add and processes the operation.
                    db.add(
                    # Calls db.add and processes the operation.
                        StepDependencyModel(
                        # Calls StepDependencyModel and processes the operation.
                            Step_Id=step_id,
                            # Stores the computed value in Step_Id.
                            Depends_On_Step_Id=predecessor_step_id,
                            # Stores the computed value in Depends_On_Step_Id.
                        )
                        # Closes the surrounding data structure or expression.
                    )
                    # Closes the surrounding data structure or expression.

    db.commit()
    # Calls db.commit and processes the operation.
    return {"task_id": task_id, "task_name": payload.task_name.strip(), "steps_created": len(created_steps)}
# End of create_blueprint


@router.delete("/factory/blueprints/{task_id}")
def delete_blueprint(task_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
# Defines the delete_blueprint function.
    """Delete one blueprint or task using its database identifier."""
    task = db.query(TaskModel).filter(TaskModel.Task_Id == task_id).first()
    # Stores the computed value in task.
    if not task:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail=f"Blueprint/Task {task_id} not found.")
        # Raises an exception to report an error.

    db.delete(task)
    # Calls db.delete and processes the operation.
    db.commit()
    # Calls db.commit and processes the operation.
    return {"deleted": True, "task_id": task_id}
# End of delete_blueprint


# ==============================================================================
# Tasks, dashboard, and reports
# ==============================================================================

@router.get("/tasks")
def get_tasks_with_activities(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
# Defines the get_tasks_with_activities function.
    """Return tasks with their step and activity details."""
    tasks = db.query(TaskModel).order_by(TaskModel.Task_Id.desc()).all()
    # Stores the computed value in tasks.
    items = []
    # Stores the computed value in items.

    for task in tasks:
    # Iterates over items from the specified collection.
        task_id = _task_id(task)
        # Stores the computed value in task_id.
        steps = (
        # Stores the computed value in steps.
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
        activities = (
        # Stores the computed value in activities.
            db.query(ActivityModel)
            # Calls db.query and processes the operation.
            .filter(ActivityModel.Task_Id == task_id)
            # Continues the surrounding application logic.
            .order_by(ActivityModel.Activity_Id.asc())
            # Continues the surrounding application logic.
            .all()
            # Continues the surrounding application logic.
        )
        # Closes the surrounding data structure or expression.

        total_duration = sum(
        # Stores the computed value in total_duration.
            max(_as_int(getattr(step, "Duration", 1), 1), 1)
            for step in steps
            # Iterates over items from the specified collection.
        )
        # Closes the surrounding data structure or expression.
        step_name_by_id = {
        # Stores the computed value in step_name_by_id.
            _as_int(getattr(step, "STEP_ID", 0)): _as_str(getattr(step, "Step_Name", ""))
            for step in steps
            # Iterates over items from the specified collection.
        }
        # Closes the surrounding data structure or expression.

        activity_list = []
        # Stores the computed value in activity_list.
        for activity in activities:
        # Iterates over items from the specified collection.
            raw_start = getattr(activity, "Start", None)
            raw_end = getattr(activity, "End", None)
            start_datetime = raw_start if _has_datetime(raw_start) else None
            # Stores the computed value in start_datetime.
            end_datetime = raw_end if _has_datetime(raw_end) else None
            # Stores the computed value in end_datetime.
            step_id = _as_int(getattr(activity, "Step_Id", 0))

            activity_list.append(
            # Calls activity_list.append and processes the operation.
                {
                # Continues constructing the data structure or argument list.
                    "activity_id": _as_int(getattr(activity, "Activity_Id", 0)),
                    "step_id": step_id,
                    "step_name": step_name_by_id.get(step_id, f"Step #{step_id}"),
                    "status": _as_str(getattr(activity, "Status", "Scheduled")),
                    "start": _datetime_iso(start_datetime),
                    "end": _datetime_iso(end_datetime),
                }
                # Closes the surrounding data structure or expression.
            )
            # Closes the surrounding data structure or expression.

        items.append(
        # Calls items.append and processes the operation.
            {
            # Continues constructing the data structure or argument list.
                "task_id": task_id,
                "task_name": _task_name(task),
                "total_duration": total_duration,
                "activities": activity_list,
            }
            # Closes the surrounding data structure or expression.
        )
        # Closes the surrounding data structure or expression.

    return items
    # Returns the computed result to the caller.
# End of get_tasks_with_activities


@router.get("/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db)) -> Dict[str, int]:
# Defines the dashboard_summary function.
    """Summarize task, activity-status, and report totals."""
    tasks = db.query(TaskModel).all()
    # Stores the computed value in tasks.
    activities = db.query(ActivityModel).all()
    # Stores the computed value in activities.
    reports = db.query(ReportModel).all()
    # Stores the computed value in reports.

    completed_count = 0
    # Stores the computed value in completed_count.
    in_progress_count = 0
    # Stores the computed value in in_progress_count.
    done_count = 0
    # Stores the computed value in done_count.

    for act in activities:
    # Iterates over items from the specified collection.
        activity_status = _as_str(getattr(act, "Status", "")).strip().lower()
        if activity_status == "done":
            done_count += 1
            # Updates done_count using the current operation.
        elif activity_status == "completed":
            completed_count += 1
            # Updates completed_count using the current operation.
        elif activity_status == "in progress":
            in_progress_count += 1
            # Updates in_progress_count using the current operation.

    return {
    # Returns the computed result to the caller.
        "total_blueprints_and_tasks": len(tasks),
        "total_activities": len(activities),
        "in_progress_activities": in_progress_count,
        "completed_activities": completed_count,
        "done_activities": done_count,
        "total_reports": len(reports),
    }
    # Closes the surrounding data structure or expression.
# End of dashboard_summary


@router.get("/reports/ledger")
def reports_ledger(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
# Defines the reports_ledger function.
    """Return report summaries sorted from newest to oldest."""
    reports = db.query(ReportModel).order_by(ReportModel.Reports_Id.desc()).all()
    # Stores the computed value in reports.
    rows = []
    # Stores the computed value in rows.

    for report in reports:
    # Iterates over items from the specified collection.
        submitted_value = getattr(
        # Stores the computed value in submitted_value.
            report,
            # Continues constructing the data structure or argument list.
            "Creation_Date",
            getattr(report, "Submitted_At", None),
        )
        # Closes the surrounding data structure or expression.
        submitted_at = submitted_value if _has_datetime(submitted_value) else None
        # Stores the computed value in submitted_at.
        rows.append(
        # Calls rows.append and processes the operation.
            {
            # Continues constructing the data structure or argument list.
                "report_id": _as_int(getattr(report, "Reports_Id", getattr(report, "Report_Id", 0))),
                "activity_id": _as_int(getattr(report, "Activity_Id", 0)),
                "status": _as_str(getattr(report, "Report_Type", getattr(report, "Status", "Submitted"))),
                "notes": _as_str(getattr(report, "Report_Content", getattr(report, "Notes", ""))),
                "submitted_at": _datetime_iso(submitted_at),
            }
            # Closes the surrounding data structure or expression.
        )
        # Closes the surrounding data structure or expression.
    return rows
    # Returns the computed result to the caller.
# End of reports_ledger

