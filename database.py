"""Configure the SQLAlchemy database, ORM models, migrations, and password hashing."""

# ==============================================================================
# DATABASE CONNECTION & ORM MODELS
# ==============================================================================
import os
import base64
import binascii
# Imports the os module for use below.
import hashlib
# Imports the hashlib module for use below.
import hmac
# Imports the hmac module for use below.
from typing import List, Optional, Tuple
from fastapi import Depends, Header, HTTPException
from dotenv import load_dotenv
# Imports load_dotenv from the dotenv module.
from sqlalchemy import create_engine, inspect, Column, Integer, String, Boolean, TIMESTAMP, Text, ForeignKey, text
# Imports create_engine, inspect, Column, Integer, String, Boolean, TIMESTAMP, Text, ForeignKey, text from the sqlalchemy module.
from sqlalchemy.orm import Session, sessionmaker, declarative_base, relationship
# Imports Session, sessionmaker, declarative_base, relationship from the sqlalchemy.orm module.

load_dotenv()
# Calls load_dotenv and processes the operation.

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL environment variable is not set. "
        "Copy .env.example to .env and fill in your PostgreSQL connection string."
    )

engine = create_engine(DATABASE_URL, echo=False, pool_pre_ping=True)
# Stores the computed value in engine.
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
# Stores the computed value in SessionLocal.
Base = declarative_base()
# Stores the computed value in Base.


# ------------------------------------------------------------------------------
# Resolve the REAL table / column names that exist in PostgreSQL (case-insensitive).
# Fixes the mismatch between a lowercase schema (employee.emp_id) and the quoted
# CamelCase names the models used before ("Employee"."EMP_ID"), which made the ORM
# read an empty duplicate table and reject valid executives.
# ------------------------------------------------------------------------------
_SCHEMA_COLUMNS_BY_TABLE = {}
# Stores the computed value in _SCHEMA_COLUMNS_BY_TABLE.


def _load_database_schema() -> None:
# Defines the _load_database_schema function.
    """Cache public-schema table and column names for case-insensitive mapping."""
    try:
    # Starts guarded logic that may raise an exception.
        with engine.connect() as connection:
        # Manages the setup and cleanup of a resource or context.
            schema_columns = connection.execute(text(
            # Stores the computed value in schema_columns.
                "SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_schema = 'public'"
            )).all()
            # Continues the surrounding application logic.
    except Exception:
    # Handles the specified exception without stopping the application abruptly.
        return
        # Ends the function and returns no value.
    for table_name, column_name in schema_columns:
    # Iterates over items from the specified collection.
        _SCHEMA_COLUMNS_BY_TABLE.setdefault(table_name, set()).add(column_name)
        # Calls _SCHEMA_COLUMNS_BY_TABLE.setdefault and processes the operation.
# End of _load_database_schema


_load_database_schema()
# Calls _load_database_schema and processes the operation.


def _resolve_table_name(default_name: str) -> str:
# Defines the _resolve_table_name function.
    """Resolve a table name case-insensitively, preferring lowercase duplicates."""
    matching_names = [
    # Stores the computed value in matching_names.
        table_name
        # Continues the surrounding application logic.
        for table_name in _SCHEMA_COLUMNS_BY_TABLE
        # Iterates over items from the specified collection.
        if table_name.lower() == default_name.lower()
        # Checks whether the condition is true before running this branch.
    ]
    # Closes the surrounding data structure or expression.
    if not matching_names:
    # Checks whether the condition is true before running this branch.
        return default_name
        # Returns the computed result to the caller.
    lowercase_names = [
    # Stores the computed value in lowercase_names.
        table_name for table_name in matching_names if table_name == table_name.lower()
        # Continues the surrounding application logic.
    ]
    # Closes the surrounding data structure or expression.
    return lowercase_names[0] if lowercase_names else matching_names[0]
    # Returns the computed result to the caller.
# End of _resolve_table_name


def _resolve_column_name(table_name: str, default_column_name: str) -> str:
# Defines the _resolve_column_name function.
    """Resolve a column name case-insensitively within its database table."""
    column_names = _SCHEMA_COLUMNS_BY_TABLE.get(_resolve_table_name(table_name), set())
    # Stores the computed value in column_names.
    for column_name in column_names:
    # Iterates over items from the specified collection.
        if column_name.lower() == default_column_name.lower():
        # Checks whether the condition is true before running this branch.
            return column_name
            # Returns the computed result to the caller.
    if table_name.lower() == "task" and default_column_name.lower() == "task_name":
        for column_name in column_names:
            if column_name.lower() == "name":
                return column_name
    return default_column_name
    # Returns the computed result to the caller.
# End of _resolve_column_name


EMPLOYEE_TABLE = _resolve_table_name("Employee")
TASK_TABLE = _resolve_table_name("Task")
STEP_TABLE = _resolve_table_name("Step")
STEP_DEPENDENCY_TABLE = _resolve_table_name("Step_Dependency")
ACTIVITY_TABLE = _resolve_table_name("Activity")
ASSIGNMENT_TABLE = _resolve_table_name("Assignment")
REPORT_TABLE = _resolve_table_name("Report")
NOTIFICATION_TABLE = _resolve_table_name("Notification")


def hash_password(plain_password: str) -> str:
# Defines the hash_password function.
    """Create an MD5 password hash for database storage."""
    password = plain_password.strip()
    # Stores the computed value in password.
    return hashlib.md5(password.encode("utf-8")).hexdigest()
    # Returns the computed result to the caller.
# End of hash_password


def verify_password(plain_password: str, stored_password: str) -> bool:
# Defines the verify_password function.
    """Verify a plain-text password against legacy MD5 or PBKDF2-SHA256 hashes."""
    password = plain_password.strip()
    # Stores the computed value in password.
    stored_hash = (stored_password or "").strip()
    # Stores the computed value in stored_hash.
    if len(stored_hash) == 32:
    # Checks whether the condition is true before running this branch.
        return hmac.compare_digest(stored_hash.lower(), hash_password(password))
        # Returns the computed result to the caller.

    hash_parts = stored_hash.split("$")
    if len(hash_parts) != 4 or hash_parts[0] != "pbkdf2_sha256":
    # Checks whether the condition is true before running this branch.
        return False
        # Returns the computed result to the caller.

    try:
        iterations = int(hash_parts[1])
    except ValueError:
        return False
    if not 1 <= iterations <= 2_000_000 or not hash_parts[2]:
        return False

    encoded_digest = hash_parts[3]
    if len(encoded_digest) == hashlib.sha256().digest_size * 2 and all(
        character in "0123456789abcdefABCDEF" for character in encoded_digest
    ):
        expected_digest = bytes.fromhex(encoded_digest)
    else:
        try:
            expected_digest = base64.b64decode(encoded_digest, validate=True)
        except (binascii.Error, ValueError):
            return False
    if len(expected_digest) != hashlib.sha256().digest_size:
        return False

    actual_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        hash_parts[2].encode("utf-8"),
        iterations,
    )
    return hmac.compare_digest(actual_digest, expected_digest)
    # Returns the computed result to the caller.
# End of verify_password


class EmployeeModel(Base):
# Defines the EmployeeModel class.
    """ORM representation of an employee account and its assignments."""

    __tablename__ = EMPLOYEE_TABLE
    # Stores the computed value in __tablename__.

    EMP_ID = Column(_resolve_column_name("Employee", "EMP_ID"), Integer, primary_key=True, index=True, autoincrement=True)
    EMP_Name = Column(_resolve_column_name("Employee", "EMP_Name"), String(100), nullable=False)
    EMP_Email = Column(_resolve_column_name("Employee", "EMP_Email"), String(150), nullable=False, unique=True)
    Job_Title = Column(_resolve_column_name("Employee", "Job_Title"), String(100))
    EMP_PWD = Column(_resolve_column_name("Employee", "EMP_PWD"), String(255), nullable=False)
    create_task = Column(_resolve_column_name("Employee", "create_task"), Boolean, default=False)

    tasks = relationship("TaskModel", back_populates="ceo")
    assignments = relationship("AssignmentModel", back_populates="employee")
    reports = relationship("ReportModel", back_populates="employee")


class TaskModel(Base):
# Defines the TaskModel class.
    """ORM representation of a blueprint or launched workflow task."""

    __tablename__ = TASK_TABLE
    # Stores the computed value in __tablename__.

    Task_Id = Column(_resolve_column_name("Task", "Task_Id"), Integer, primary_key=True, index=True, autoincrement=True)
    task_name = Column(_resolve_column_name("Task", "task_name"), String(150), nullable=False)
    CEO_ID = Column(_resolve_column_name("Task", "CEO_ID"), Integer, ForeignKey(f"{EMPLOYEE_TABLE}.{_resolve_column_name('Employee', 'EMP_ID')}"), nullable=False)
    Is_Blueprint = Column(_resolve_column_name("Task", "Is_Blueprint"), Boolean, nullable=False, default=True, server_default=text("TRUE"))
    Description = Column(_resolve_column_name("Task", "Description"), Text, nullable=True)

    ceo = relationship("EmployeeModel", back_populates="tasks")
    steps = relationship("StepModel", back_populates="task", cascade="all, delete-orphan")
    activities = relationship("ActivityModel", back_populates="task", cascade="all, delete-orphan")


class StepModel(Base):
# Defines the StepModel class.
    """ORM representation of one ordered task or blueprint step."""

    __tablename__ = STEP_TABLE
    # Stores the computed value in __tablename__.

    STEP_ID = Column(_resolve_column_name("Step", "STEP_ID"), Integer, primary_key=True, index=True, autoincrement=True)
    Step_Name = Column(_resolve_column_name("Step", "Step_Name"), String(150), nullable=False)
    Dependencies = Column(_resolve_column_name("Step", "Dependencies"), Text, nullable=True)
    Duration = Column(_resolve_column_name("Step", "Duration"), Integer, nullable=True)
    Task_Id = Column(_resolve_column_name("Step", "Task_Id"), Integer, ForeignKey(f"{TASK_TABLE}.{_resolve_column_name('Task', 'Task_Id')}"), nullable=False)

    task = relationship("TaskModel", back_populates="steps")
    activities = relationship("ActivityModel", back_populates="step", cascade="all, delete-orphan")


class StepDependencyModel(Base):
    """ORM representation of one normalized step-to-step dependency edge."""

    __tablename__ = STEP_DEPENDENCY_TABLE

    Step_Id = Column(
        _resolve_column_name("Step_Dependency", "Step_Id"),
        Integer,
        ForeignKey(f"{STEP_TABLE}.{_resolve_column_name('Step', 'STEP_ID')}", ondelete="CASCADE"),
        primary_key=True,
    )
    Depends_On_Step_Id = Column(
        _resolve_column_name("Step_Dependency", "Depends_On_Step_Id"),
        Integer,
        ForeignKey(f"{STEP_TABLE}.{_resolve_column_name('Step', 'STEP_ID')}", ondelete="CASCADE"),
        primary_key=True,
    )


def _resolve_dependency_edges(steps: List[StepModel]) -> List[Tuple[int, int]]:
    """Resolve step dependency text into (step_id, predecessor_id) pairs.

    Dependency labels may be positional step codes (``STP-01``), step names, or
    numeric positions, matching the legacy text fallback used by the PERT modules.
    """
    ordered_steps = sorted(steps, key=lambda step: int(step.STEP_ID))
    step_ids = [int(step.STEP_ID) for step in ordered_steps]
    code_to_step_id = {
        f"STP-{position + 1:02d}": step_id
        for position, step_id in enumerate(step_ids)
    }
    name_to_step_id = {
        str(step.Step_Name or "").strip().lower(): step_id
        for step_id, step in zip(step_ids, ordered_steps)
    }
    position_to_step_id = {
        str(position + 1): step_id
        for position, step_id in enumerate(step_ids)
    }
    known_step_ids = set(step_ids)

    edges: List[Tuple[int, int]] = []
    seen_edges = set()
    for step_id, step in zip(step_ids, ordered_steps):
        dependency_text = str(step.Dependencies or "").strip()
        if not dependency_text or dependency_text.lower() in {"none", "null", "n/a"}:
            continue
        for dependency_label in dependency_text.split(","):
            normalized_label = dependency_label.strip().lower()
            if not normalized_label or normalized_label in {"none", "null"}:
                continue
            numeric_label = int(normalized_label) if normalized_label.isdigit() else None
            predecessor_step_id = (
                code_to_step_id.get(dependency_label.strip().upper())
                or name_to_step_id.get(normalized_label)
                or position_to_step_id.get(normalized_label)
            )
            if predecessor_step_id is None and numeric_label is not None and numeric_label in known_step_ids:
                predecessor_step_id = numeric_label
            if predecessor_step_id is None or predecessor_step_id == step_id:
                continue
            edge = (step_id, predecessor_step_id)
            if edge not in seen_edges:
                seen_edges.add(edge)
                edges.append(edge)
    return edges


def sync_step_dependency_rows(db: Session, steps: List[StepModel]) -> None:
    """Rebuild the normalized Step_Dependency rows for a task's steps.

    Existing rows for these steps are deleted first so the table mirrors the
    current ``Dependencies`` text. The caller controls the surrounding transaction.
    """
    step_ids = [int(step.STEP_ID) for step in steps]
    if not step_ids:
        return

    db.query(StepDependencyModel).filter(
        StepDependencyModel.Step_Id.in_(step_ids)
    ).delete(synchronize_session=False)
    for step_id, predecessor_step_id in _resolve_dependency_edges(steps):
        db.add(StepDependencyModel(Step_Id=step_id, Depends_On_Step_Id=predecessor_step_id))


class ActivityModel(Base):
# Defines the ActivityModel class.
    """ORM representation of a scheduled or completed step activity."""

    __tablename__ = ACTIVITY_TABLE
    # Stores the computed value in __tablename__.

    Activity_Id = Column(_resolve_column_name("Activity", "Activity_Id"), Integer, primary_key=True, index=True, autoincrement=True)
    Task_Id = Column(_resolve_column_name("Activity", "Task_Id"), Integer, ForeignKey(f"{TASK_TABLE}.{_resolve_column_name('Task', 'Task_Id')}", ondelete="CASCADE"), nullable=False)
    Step_Id = Column(_resolve_column_name("Activity", "Step_Id"), Integer, ForeignKey(f"{STEP_TABLE}.{_resolve_column_name('Step', 'STEP_ID')}", ondelete="CASCADE"), nullable=False)
    Start = Column(_resolve_column_name("Activity", "Start"), TIMESTAMP(timezone=True), nullable=True)
    Status = Column(_resolve_column_name("Activity", "Status"), String(50), default="Scheduled")
    End = Column(_resolve_column_name("Activity", "End"), TIMESTAMP(timezone=True), nullable=True)

    task = relationship("TaskModel", back_populates="activities")
    step = relationship("StepModel", back_populates="activities")
    assignments = relationship("AssignmentModel", back_populates="activity", cascade="all, delete-orphan")
    reports = relationship("ReportModel", back_populates="activity", cascade="all, delete-orphan")


class AssignmentModel(Base):
# Defines the AssignmentModel class.
    """ORM representation of an employee assignment to an activity."""

    __tablename__ = ASSIGNMENT_TABLE
    # Stores the computed value in __tablename__.

    Activity_Id = Column(_resolve_column_name("Assignment", "Activity_Id"), Integer, ForeignKey(f"{ACTIVITY_TABLE}.{_resolve_column_name('Activity', 'Activity_Id')}", ondelete="CASCADE"), primary_key=True)
    Employee_Id = Column(_resolve_column_name("Assignment", "Employee_Id"), Integer, ForeignKey(f"{EMPLOYEE_TABLE}.{_resolve_column_name('Employee', 'EMP_ID')}", ondelete="CASCADE"), primary_key=True)
    Role = Column(_resolve_column_name("Assignment", "Role"), String(100), nullable=False)

    employee = relationship("EmployeeModel", back_populates="assignments")
    activity = relationship("ActivityModel", back_populates="assignments")


class ReportModel(Base):
# Defines the ReportModel class.
    """ORM representation of an employee-submitted activity report."""

    __tablename__ = REPORT_TABLE
    # Stores the computed value in __tablename__.

    Reports_Id = Column(_resolve_column_name("Report", "Reports_Id"), Integer, primary_key=True, index=True, autoincrement=True)
    Creation_Date = Column(_resolve_column_name("Report", "Creation_Date"), TIMESTAMP(timezone=True), server_default=text("CURRENT_TIMESTAMP"))
    Report_Content = Column(_resolve_column_name("Report", "Report_Content"), Text, nullable=False)
    Report_Type = Column(_resolve_column_name("Report", "Report_Type"), String(50), nullable=False)

    EMP_ID = Column(_resolve_column_name("Report", "EMP_ID"), Integer, ForeignKey(f"{EMPLOYEE_TABLE}.{_resolve_column_name('Employee', 'EMP_ID')}", ondelete="CASCADE"), nullable=False)
    Activity_Id = Column(_resolve_column_name("Report", "Activity_Id"), Integer, ForeignKey(f"{ACTIVITY_TABLE}.{_resolve_column_name('Activity', 'Activity_Id')}", ondelete="CASCADE"), nullable=False)

    employee = relationship("EmployeeModel", back_populates="reports")
    activity = relationship("ActivityModel", back_populates="reports")


class NotificationModel(Base):
# Defines the NotificationModel class.
    """ORM representation of a notification shown to an employee."""

    __tablename__ = NOTIFICATION_TABLE
    # Stores the computed value in __tablename__.

    Notification_Id = Column(_resolve_column_name("Notification", "Notification_Id"), Integer, primary_key=True, index=True, autoincrement=True)
    Employee_Id = Column(
    # Stores the computed value in Employee_Id.
        _resolve_column_name("Notification", "Employee_Id"),
        Integer,
        # Continues constructing the data structure or argument list.
        ForeignKey(f"{EMPLOYEE_TABLE}.{_resolve_column_name('Employee', 'EMP_ID')}", ondelete="CASCADE"),
        nullable=False,
        # Stores the computed value in nullable.
        index=True,
        # Stores the computed value in index.
    )
    # Closes the surrounding data structure or expression.
    Task_Id = Column(
    # Stores the computed value in Task_Id.
        _resolve_column_name("Notification", "Task_Id"),
        Integer,
        # Continues constructing the data structure or argument list.
        ForeignKey(f"{TASK_TABLE}.{_resolve_column_name('Task', 'Task_Id')}", ondelete="SET NULL"),
        nullable=True,
        # Stores the computed value in nullable.
        index=True,
        # Stores the computed value in index.
    )
    # Closes the surrounding data structure or expression.
    Notification_Type = Column(_resolve_column_name("Notification", "Notification_Type"), String(40), nullable=False)
    Message = Column(_resolve_column_name("Notification", "Message"), Text, nullable=False)
    Is_Read = Column(_resolve_column_name("Notification", "Is_Read"), Boolean, nullable=False, default=False)
    Created_At = Column(
    # Stores the computed value in Created_At.
        _resolve_column_name("Notification", "Created_At"),
        TIMESTAMP(timezone=True),
        # Calls TIMESTAMP and processes the operation.
        nullable=False,
        # Stores the computed value in nullable.
        server_default=text("CURRENT_TIMESTAMP"),
        index=True,
        # Stores the computed value in index.
    )
    # Closes the surrounding data structure or expression.


class RagRecommendationModel(Base):
    """A proposed workflow improvement awaiting a CEO decision."""

    __tablename__ = "rag_recommendations"

    Recommendation_Id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    CEO_Id = Column(
        Integer,
        ForeignKey(f"{EMPLOYEE_TABLE}.{_resolve_column_name('Employee', 'EMP_ID')}", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    Task_Id = Column(
        Integer,
        ForeignKey(f"{TASK_TABLE}.{_resolve_column_name('Task', 'Task_Id')}", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    Target_Type = Column(String(20), nullable=False)
    Summary = Column(Text, nullable=False)
    Before_State = Column(Text, nullable=False)
    After_State = Column(Text, nullable=False)
    Status = Column(String(20), nullable=False, default="PENDING", index=True)
    Created_At = Column(TIMESTAMP(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    Resolved_At = Column(TIMESTAMP(timezone=True), nullable=True)


def ensure_notification_task_reference_migration() -> None:
# Defines the ensure_notification_task_reference_migration function.
    """Ensure notification task references can be cleared when tasks are deleted."""
    if engine.dialect.name != "postgresql":
        return
        # Ends the function and returns no value.

    table_name = NotificationModel.__tablename__
    # Stores the computed value in table_name.
    task_column = NotificationModel.Task_Id.name
    # Stores the computed value in task_column.
    inspector = inspect(engine)
    # Stores the computed value in inspector.
    columns = {column["name"]: column for column in inspector.get_columns(table_name)}
    column = columns.get(task_column)
    # Stores the computed value in column.
    if column is None:
    # Checks whether the condition is true before running this branch.
        raise RuntimeError(f"Notification table is missing the {task_column} column.")
        # Raises an exception to report an error.

    task_foreign_keys = [
    # Stores the computed value in task_foreign_keys.
        foreign_key
        # Continues the surrounding application logic.
        for foreign_key in inspector.get_foreign_keys(table_name)
        # Iterates over items from the specified collection.
        if foreign_key.get("constrained_columns") == [task_column]
    ]
    # Closes the surrounding data structure or expression.
    has_set_null_foreign_key = any(
    # Stores the computed value in has_set_null_foreign_key.
        foreign_key.get("referred_table") == TaskModel.__tablename__
        and (foreign_key.get("options") or {}).get("ondelete", "").upper() == "SET NULL"
        for foreign_key in task_foreign_keys
        # Iterates over items from the specified collection.
    )
    # Closes the surrounding data structure or expression.
    if column["nullable"] and has_set_null_foreign_key:
        return
        # Ends the function and returns no value.

    preparer = engine.dialect.identifier_preparer
    # Stores the computed value in preparer.
    quoted_table = preparer.quote(table_name)
    # Stores the computed value in quoted_table.
    quoted_column = preparer.quote(task_column)
    # Stores the computed value in quoted_column.
    quoted_task_table = preparer.quote(TaskModel.__tablename__)
    # Stores the computed value in quoted_task_table.
    quoted_task_id = preparer.quote(TaskModel.Task_Id.name)
    # Stores the computed value in quoted_task_id.
    with engine.begin() as connection:
    # Manages the setup and cleanup of a resource or context.
        if not column["nullable"]:
            connection.execute(text(f"ALTER TABLE {quoted_table} ALTER COLUMN {quoted_column} DROP NOT NULL"))
            # Calls connection.execute and processes the operation.
        for foreign_key in task_foreign_keys:
        # Iterates over items from the specified collection.
            constraint_name = foreign_key.get("name")
            if constraint_name:
            # Checks whether the condition is true before running this branch.
                quoted_constraint = preparer.quote(constraint_name)
                # Stores the computed value in quoted_constraint.
                connection.execute(text(f"ALTER TABLE {quoted_table} DROP CONSTRAINT {quoted_constraint}"))
                # Calls connection.execute and processes the operation.
        connection.execute(
        # Calls connection.execute and processes the operation.
            text(
            # Calls text and processes the operation.
                f"ALTER TABLE {quoted_table} ADD CONSTRAINT fk_notification_task_set_null "
                # Continues the surrounding application logic.
                f"FOREIGN KEY ({quoted_column}) REFERENCES {quoted_task_table} ({quoted_task_id}) ON DELETE SET NULL"
                # Continues the surrounding application logic.
            )
            # Closes the surrounding data structure or expression.
        )
        # Closes the surrounding data structure or expression.
# End of ensure_notification_task_reference_migration


def ensure_task_blueprint_flag_migration() -> None:
# Defines the ensure_task_blueprint_flag_migration function.
    """Add the blueprint marker column when an existing database lacks it."""
    table_name = TaskModel.__tablename__
    # Stores the computed value in table_name.
    inspector = inspect(engine)
    # Stores the computed value in inspector.
    columns = {column["name"] for column in inspector.get_columns(table_name)}
    column_name = TaskModel.Is_Blueprint.name
    # Stores the computed value in column_name.
    if column_name in columns:
    # Checks whether the condition is true before running this branch.
        return
        # Ends the function and returns no value.

    preparer = engine.dialect.identifier_preparer
    # Stores the computed value in preparer.
    quoted_table = preparer.quote(table_name)
    # Stores the computed value in quoted_table.
    quoted_column = preparer.quote(column_name)
    # Stores the computed value in quoted_column.
    with engine.begin() as connection:
    # Manages the setup and cleanup of a resource or context.
        connection.execute(
        # Calls connection.execute and processes the operation.
            text(
            # Calls text and processes the operation.
                f"ALTER TABLE {quoted_table} ADD COLUMN {quoted_column} "
                # Continues the surrounding application logic.
                "BOOLEAN NOT NULL DEFAULT TRUE"
            )
            # Closes the surrounding data structure or expression.
        )
        # Closes the surrounding data structure or expression.
# End of ensure_task_blueprint_flag_migration


def ensure_task_description_migration() -> None:
    """Add the optional task description column when upgrading an existing database."""
    table_name = TaskModel.__tablename__
    column_name = TaskModel.Description.name
    inspector = inspect(engine)
    columns = {column["name"] for column in inspector.get_columns(table_name)}
    if column_name in columns:
        return

    preparer = engine.dialect.identifier_preparer
    quoted_table = preparer.quote(table_name)
    quoted_column = preparer.quote(column_name)
    with engine.begin() as connection:
        connection.execute(
            text(f"ALTER TABLE {quoted_table} ADD COLUMN {quoted_column} TEXT")
        )


def ensure_step_dependency_backfill() -> None:
    """Insert Step_Dependency rows implied by legacy Step.Dependencies text.

    Only missing edges are added, so rows already present stay authoritative.
    The backfill is non-fatal: PERT readers fall back to the text column when
    the normalized table has no rows for a task.
    """
    try:
        inspector = inspect(engine)
        table_names = {name.lower() for name in inspector.get_table_names()}
        if STEP_DEPENDENCY_TABLE.lower() not in table_names:
            return

        db = SessionLocal()
        try:
            existing_edges = {
                (int(row.Step_Id), int(row.Depends_On_Step_Id))
                for row in db.query(StepDependencyModel).all()
            }
            for task in db.query(TaskModel).all():
                for step_id, predecessor_step_id in _resolve_dependency_edges(task.steps):
                    edge = (step_id, predecessor_step_id)
                    if edge not in existing_edges:
                        existing_edges.add(edge)
                        db.add(StepDependencyModel(Step_Id=step_id, Depends_On_Step_Id=predecessor_step_id))
            db.commit()
        finally:
            db.close()
    except Exception:
        # Never block application startup over the optional backfill.
        return


def reset_id_sequence_to_max(db: Session, table_name: str, id_column: str) -> None:
    """Set a PostgreSQL SERIAL sequence to the current maximum ID after deletions."""
    if engine.dialect.name != "postgresql":
        return

    preparer = engine.dialect.identifier_preparer
    quoted_table = preparer.quote(table_name)
    quoted_id = preparer.quote(id_column)
    qualified_table = f"public.{quoted_table}"

    sequence_name = db.execute(
        text("SELECT pg_get_serial_sequence(:table_name, :id_column)"),
        {"table_name": qualified_table, "id_column": id_column},
    ).scalar()
    if not sequence_name:
        return

    db.execute(
        text(
            f"SELECT setval(CAST(:sequence_name AS regclass), "
            f"COALESCE((SELECT MAX({quoted_id}) FROM {quoted_table}), 1), "
            f"(SELECT MAX({quoted_id}) FROM {quoted_table}) IS NOT NULL)"
        ),
        {"sequence_name": sequence_name},
    )


def get_db():
# Defines the get_db function.
    """Yield a database session and always close it after the request."""
    db = SessionLocal()
    # Stores the computed value in db.
    try:
    # Starts guarded logic that may raise an exception.
        yield db
        # Yields a value to the caller and resumes when requested.
    finally:
    # Runs cleanup or final logic after the guarded block.
        db.close()
        # Calls db.close and processes the operation.
# End of get_db


def get_acting_ceo(
    x_employee_id: Optional[int] = Header(default=None, alias="X-Employee-Id"),
    db: Session = Depends(get_db),
) -> EmployeeModel:
    """Resolve the acting CEO from an optional header or the first local CEO record."""
    if x_employee_id is not None:
        employee = db.query(EmployeeModel).filter(EmployeeModel.EMP_ID == x_employee_id).first()
        if not employee:
            raise HTTPException(status_code=404, detail="Employee not found.")
        if getattr(employee, "create_task", False) is not True:
            raise HTTPException(status_code=403, detail="Only CEOs can perform this action.")
        return employee

    ceo = (
        db.query(EmployeeModel)
        .filter(EmployeeModel.create_task.is_(True))
        .order_by(EmployeeModel.EMP_ID.asc())
        .first()
    )
    if not ceo:
        raise HTTPException(status_code=400, detail="No CEO employee record found.")
    return ceo


def get_current_employee(
    x_employee_id: Optional[int] = Header(default=None, alias="X-Employee-Id"),
    db: Session = Depends(get_db),
) -> EmployeeModel:
    """Resolve the signed-in employee from the X-Employee-Id header.

    Unlike ``get_acting_ceo`` this dependency never falls back to another
    account: requests without a valid employee header are rejected.
    """
    if x_employee_id is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please sign in again.",
        )
    employee = (
        db.query(EmployeeModel)
        .filter(EmployeeModel.EMP_ID == x_employee_id)
        .first()
    )
    if not employee:
        raise HTTPException(
            status_code=401,
            detail="Employee not found. Please sign in again.",
        )
    return employee


def _inspect_table(db: Session, logical_name: str) -> dict:
    """Return a quoted table name and lowercase-to-actual column-name mapping."""
    actual_table = db.execute(
        text(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public' AND lower(table_name) = lower(:tname)
            LIMIT 1
            """
        ),
        {"tname": logical_name},
    ).scalar() or logical_name

    column_names = db.execute(
        text(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = :tname
            """
        ),
        {"tname": actual_table},
    ).scalars().all()

    raw_columns = {
        column_name.lower(): column_name
        for column_name in column_names
    }
    if logical_name.lower() == "task" and "task_name" not in raw_columns:
        if "name" in raw_columns:
            raw_columns["task_name"] = raw_columns["name"]

    return {
        "table": f'"{actual_table}"',
        "raw_table": actual_table,
        "raw_cols": raw_columns,
    }
