"""Create, read, update, and delete reusable workflow blueprints."""

from fastapi import APIRouter, Depends, HTTPException, status
# Imports APIRouter, Depends, HTTPException, status from the fastapi module.
from sqlalchemy.orm import Session
# Imports Session from the sqlalchemy.orm module.
from typing import List, Optional
# Imports List, Optional from the typing module.
from pydantic import BaseModel, Field
# Imports BaseModel, Field from the pydantic module.

from database import get_db, get_acting_ceo
# Imports get_db and get_acting_ceo from the database module.
from database import EmployeeModel, TaskModel, StepModel, reset_id_sequence_to_max, sync_step_dependency_rows
# Imports EmployeeModel, TaskModel, StepModel from the database module.
from sequential_generator import compute_pert_network
# Imports compute_pert_network from the sequential_generator module.
from audit_log import log_audit_event
# Imports log_audit_event from the audit_log module.

router = APIRouter(
# Stores the computed value in router.
    prefix="/factory",
    tags=["Master Blueprints"]
)
# Closes the surrounding data structure or expression.


class StepCreate(BaseModel):
# Defines the StepCreate class.
    """Input data for one new blueprint step."""
    step_name: str = Field(..., min_length=1, description="Name of the step")
    dependencies: Optional[str] = Field("None", description="Step dependencies")
    duration: Optional[int] = Field(1, description="Estimated duration in days")


class BlueprintCreateRequest(BaseModel):
# Defines the BlueprintCreateRequest class.
    """Input data for creating a blueprint and its ordered steps."""
    blueprint_name: str = Field(..., min_length=1, description="Name of the master business process blueprint")
    description: Optional[str] = Field("", description="Optional blueprint description")
    steps: List[StepCreate] = Field(..., min_length=1, description="Ordered steps")


class BlueprintUpdateStep(BaseModel):
# Defines the BlueprintUpdateStep class.
    """Optional updates to one existing blueprint step."""
    step_name: Optional[str] = Field("", description="Name of the step")
    dependencies: Optional[str] = Field("None", description="Step dependencies")
    duration: Optional[int] = Field(1, description="Estimated duration in days")


class BlueprintUpdateRequest(BaseModel):
# Defines the BlueprintUpdateRequest class.
    """Input data for updating a blueprint and its ordered steps."""
    blueprint_name: Optional[str] = Field("", description="Updated name of the master blueprint")
    description: Optional[str] = Field(None, description="Optional blueprint description")
    steps: List[BlueprintUpdateStep] = Field(default_factory=list, description="Ordered steps")


def _normalize_step_fields(step_index: int, step_data) -> tuple[str, str, int]:
# Defines the _normalize_step_fields function.
    """Normalize a step's name, earlier-step dependencies, and positive duration."""
    clean_step_name = (step_data.step_name or "").strip()
    # First step never has a dependency; later steps may only depend on earlier steps
    valid_prior_codes = {f"STP-{step_number + 1:02d}" for step_number in range(step_index)}
    # Stores the computed value in valid_prior_codes.
    dependency_codes = [
    # Stores the computed value in dependency_codes.
        dependency.strip().upper()
        # Calls dependency.strip and processes the operation.
        for dependency in (step_data.dependencies or "").split(",")
        if dependency.strip() and dependency.strip().lower() != "none"
    ]
    # Closes the surrounding data structure or expression.
    valid_dependency_codes = [
    # Stores the computed value in valid_dependency_codes.
        dependency_code
        # Continues the surrounding application logic.
        for dependency_code in dependency_codes
        # Iterates over items from the specified collection.
        if dependency_code in valid_prior_codes
        # Checks whether the condition is true before running this branch.
    ]
    # Closes the surrounding data structure or expression.
    normalized_dependencies = (
    # Stores the computed value in normalized_dependencies.
        "None"
        if step_index == 0 or not valid_dependency_codes
        # Checks whether the condition is true before running this branch.
        else ",".join(valid_dependency_codes)
    )
    # Closes the surrounding data structure or expression.
    normalized_duration = max(1, int(step_data.duration or 1))
    # Stores the computed value in normalized_duration.
    return clean_step_name, normalized_dependencies, normalized_duration
    # Returns the computed result to the caller.
# End of _normalize_step_fields


def _serialize_blueprint(
# Defines the _serialize_blueprint function.
    blueprint: TaskModel,
    # Continues constructing the data structure or argument list.
    steps_override: Optional[List[StepModel]] = None,
    # Continues constructing the data structure or argument list.
) -> dict:
# Continues constructing the data structure or argument list.
    """Convert a blueprint and its ordered steps to the frontend response format."""
    ordered_steps = (
    # Stores the computed value in ordered_steps.
        steps_override
        # Continues the surrounding application logic.
        if steps_override is not None
        # Checks whether the condition is true before running this branch.
        else sorted(blueprint.steps, key=lambda step: step.STEP_ID)
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.
    serialized_steps = []
    # Stores the computed value in serialized_steps.
    for step_index, step in enumerate(ordered_steps):
    # Iterates over items from the specified collection.
        dependency_value = (
        # Stores the computed value in dependency_value.
            "None"
            if step_index == 0
            # Checks whether the condition is true before running this branch.
            else (step.Dependencies if step.Dependencies and step.Dependencies != "None" else "None")
        )
        # Closes the surrounding data structure or expression.
        serialized_steps.append({
        # Calls serialized_steps.append and processes the operation.
            "db_step_id": step.STEP_ID,
            "step_id": f"STP-{step_index + 1:02d}",
            "step_name": step.Step_Name,
            "duration_days": step.Duration or 1,
            "dependency": "" if dependency_value == "None" else dependency_value
        })
        # Continues the surrounding application logic.
    return {
    # Returns the computed result to the caller.
        "task_id": blueprint.Task_Id,
        "task_name": blueprint.task_name,
        "description": blueprint.Description or "",
        "ceo_id": blueprint.CEO_ID,
        "project_duration_days": compute_pert_network(serialized_steps)["project_duration_days"],
        "steps": serialized_steps
    }
    # Closes the surrounding data structure or expression.
# End of _serialize_blueprint


@router.get("/blueprints")
def list_master_blueprints(db: Session = Depends(get_db)):
# Defines the list_master_blueprints function.
    """Return all saved blueprints with their ordered steps."""
    blueprints = (
    # Stores the computed value in blueprints.
        db.query(TaskModel)
        # Calls db.query and processes the operation.
        .filter(TaskModel.Is_Blueprint.is_(True))
        # Continues the surrounding application logic.
        .order_by(TaskModel.Task_Id.asc())
        # Continues the surrounding application logic.
        .all()
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.
    return [_serialize_blueprint(blueprint) for blueprint in blueprints]
    # Returns the computed result to the caller.
# End of list_master_blueprints


@router.post("/blueprints", status_code=status.HTTP_201_CREATED)
def create_master_blueprint(
# Defines the create_master_blueprint function.
    data: BlueprintCreateRequest,
    # Continues constructing the data structure or argument list.
    ceo: EmployeeModel = Depends(get_acting_ceo),
    # Continues constructing the data structure or argument list.
    db: Session = Depends(get_db),
    # Continues constructing the data structure or argument list.
):
# Continues constructing the data structure or argument list.
    """Create a blueprint and persist its validated steps."""

    clean_name = data.blueprint_name.strip()
    # Stores the computed value in clean_name.
    if not clean_name:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=400, detail="Blueprint name cannot be empty.")

    valid_steps = [
    # Stores the computed value in valid_steps.
        step_data
        # Continues the surrounding application logic.
        for step_data in data.steps
        # Iterates over items from the specified collection.
        if step_data.step_name and step_data.step_name.strip()
        # Checks whether the condition is true before running this branch.
    ]
    # Closes the surrounding data structure or expression.
    if not valid_steps:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=400, detail="At least one step with a name is required.")

    try:
    # Starts guarded logic that may raise an exception.
        master_task = TaskModel(
            task_name=clean_name,
            Description=(data.description or "").strip(),
            CEO_ID=ceo.EMP_ID,
            Is_Blueprint=True,
        )
        # Stores the computed value in master_task.
        db.add(master_task)
        # Calls db.add and processes the operation.
        db.flush()
        # Calls db.flush and processes the operation.

        created_steps = []
        created_steps_count = 0
        # Stores the computed value in created_steps_count.
        for step_index, step_data in enumerate(valid_steps):
        # Iterates over items from the specified collection.
            clean_step_name, dependencies, duration = _normalize_step_fields(
            # Continues the surrounding application logic.
                step_index,
                # Continues constructing the data structure or argument list.
                step_data,
                # Continues constructing the data structure or argument list.
            )
            # Closes the surrounding data structure or expression.
            new_step = StepModel(
            # Stores the computed value in new_step.
                Step_Name=clean_step_name,
                # Stores the computed value in Step_Name.
                Dependencies=dependencies,
                # Stores the computed value in Dependencies.
                Duration=duration,
                # Stores the computed value in Duration.
                Task_Id=master_task.Task_Id
                # Stores the computed value in Task_Id.
            )
            # Closes the surrounding data structure or expression.
            db.add(new_step)
            # Calls db.add and processes the operation.
            created_steps.append(new_step)
            created_steps_count += 1
            # Updates created_steps_count using the current operation.

        db.flush()
        sync_step_dependency_rows(db, created_steps)
        db.commit()
        # Calls db.commit and processes the operation.
        db.refresh(master_task)
        # Calls db.refresh and processes the operation.
        log_audit_event(
        # Calls log_audit_event and processes the operation.
            "blueprint.created",
            actor_id=ceo.EMP_ID,
            # Stores the computed value in actor_id.
            actor_name=ceo.EMP_Name,
            # Stores the computed value in actor_name.
            target_type="blueprint",
            target_id=master_task.Task_Id,
            # Stores the computed value in target_id.
            details={"blueprint_name": master_task.task_name, "step_count": created_steps_count},
        )
        # Closes the surrounding data structure or expression.

        return {
        # Returns the computed result to the caller.
            "status": "success",
            "message": "Master blueprint successfully created and saved.",
            "blueprint_id": master_task.Task_Id,
            "blueprint_name": master_task.task_name,
            "total_steps": created_steps_count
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
        raise HTTPException(status_code=500, detail=f"Failed to create blueprint: {str(error)}")
        # Raises an exception to report an error.
# End of create_master_blueprint


@router.put(
# Decorates the following function or class with router.put.
    "/blueprints/{task_id}",
    status_code=status.HTTP_200_OK,
    # Stores the computed value in status_code.
)
# Closes the surrounding data structure or expression.
def update_master_blueprint(
# Defines the update_master_blueprint function.
    task_id: int,
    # Continues constructing the data structure or argument list.
    data: BlueprintUpdateRequest,
    # Continues constructing the data structure or argument list.
    ceo: EmployeeModel = Depends(get_acting_ceo),
    # Continues constructing the data structure or argument list.
    db: Session = Depends(get_db),
    # Continues constructing the data structure or argument list.
):
# Continues constructing the data structure or argument list.
    """Update an existing blueprint's name and ordered step records."""

    clean_name = (data.blueprint_name or "").strip()
    if not clean_name:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=400, detail="Blueprint name cannot be empty.")

    valid_steps = [step for step in (data.steps or []) if step.step_name and step.step_name.strip()]
    # Stores the computed value in valid_steps.
    if not valid_steps:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=400, detail="At least one step with a name is required.")

    task = (
    # Stores the computed value in task.
        db.query(TaskModel)
        # Calls db.query and processes the operation.
        .filter(TaskModel.Task_Id == task_id, TaskModel.Is_Blueprint.is_(True))
        # Continues the surrounding application logic.
        .first()
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.
    if not task:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail="Blueprint not found.")

    try:
    # Starts guarded logic that may raise an exception.
        task.task_name = clean_name
        if data.description is not None:
            task.Description = data.description.strip()
        # Continues the surrounding application logic.
        existing_steps = sorted(task.steps, key=lambda step: step.STEP_ID)
        # Stores the computed value in existing_steps.
        removed_steps = existing_steps[len(valid_steps):]
        # Stores the computed value in removed_steps.
        if any(step.activities for step in removed_steps):
        # Checks whether the condition is true before running this branch.
            raise HTTPException(
            # Raises an exception to report an error.
                status_code=409,
                # Stores the computed value in status_code.
                detail="Cannot remove steps that are already used by workflow activities."
            )
            # Closes the surrounding data structure or expression.

        for step_index, step_data in enumerate(valid_steps):
        # Iterates over items from the specified collection.
            clean_step_name, dependencies, duration = _normalize_step_fields(
            # Continues the surrounding application logic.
                step_index,
                # Continues constructing the data structure or argument list.
                step_data,
                # Continues constructing the data structure or argument list.
            )
            # Closes the surrounding data structure or expression.

            if step_index < len(existing_steps):
            # Checks whether the condition is true before running this branch.
                db_step = existing_steps[step_index]
                # Stores the computed value in db_step.
                db_step.Step_Name = clean_step_name
                # Continues the surrounding application logic.
                db_step.Dependencies = dependencies
                # Continues the surrounding application logic.
                db_step.Duration = duration
                # Continues the surrounding application logic.
            else:
            # Runs when none of the preceding branches match.
                db.add(StepModel(
                # Calls db.add and processes the operation.
                    Step_Name=clean_step_name,
                    # Stores the computed value in Step_Name.
                    Dependencies=dependencies,
                    # Stores the computed value in Dependencies.
                    Duration=duration,
                    # Stores the computed value in Duration.
                    Task_Id=task.Task_Id
                    # Stores the computed value in Task_Id.
                ))
                # Continues the surrounding application logic.

        for db_step in removed_steps:
        # Iterates over items from the specified collection.
            db.delete(db_step)
            # Calls db.delete and processes the operation.

        db.flush()
        # Calls db.flush and processes the operation.

        persisted_steps = (
        # Stores the computed value in persisted_steps.
            db.query(StepModel)
            # Calls db.query and processes the operation.
            .filter(StepModel.Task_Id == task.Task_Id)
            # Continues the surrounding application logic.
            .order_by(StepModel.STEP_ID.asc())
            # Continues the surrounding application logic.
            .all()
            # Continues the surrounding application logic.
        )
        # Closes the surrounding data structure or expression.
        sync_step_dependency_rows(db, persisted_steps)
        serialized = _serialize_blueprint(task, persisted_steps)
        # Stores the computed value in serialized.
        response = {
        # Stores the computed value in response.
            "status": "success",
            "message": "Master blueprint successfully updated.",
            "blueprint_id": task.Task_Id,
            "blueprint_name": task.task_name,
            "total_steps": len(serialized["steps"]),
            **serialized
            # Continues the surrounding application logic.
        }
        # Closes the surrounding data structure or expression.
        db.commit()
        # Calls db.commit and processes the operation.
        log_audit_event(
        # Calls log_audit_event and processes the operation.
            "blueprint.updated",
            actor_id=ceo.EMP_ID,
            # Stores the computed value in actor_id.
            actor_name=ceo.EMP_Name,
            # Stores the computed value in actor_name.
            target_type="blueprint",
            target_id=task.Task_Id,
            # Stores the computed value in target_id.
            details={"blueprint_name": task.task_name, "step_count": len(serialized["steps"])},
        )
        # Closes the surrounding data structure or expression.
        return response
        # Returns the computed result to the caller.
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
        raise HTTPException(status_code=500, detail=f"Failed to update blueprint: {str(error)}")
        # Raises an exception to report an error.
# End of update_master_blueprint


@router.delete(
# Decorates the following function or class with router.delete.
    "/blueprints/{task_id}",
    status_code=status.HTTP_200_OK,
    # Stores the computed value in status_code.
)
# Closes the surrounding data structure or expression.
def delete_master_blueprint(
# Defines the delete_master_blueprint function.
    task_id: int,
    # Continues constructing the data structure or argument list.
    ceo: EmployeeModel = Depends(get_acting_ceo),
    # Continues constructing the data structure or argument list.
    db: Session = Depends(get_db),
    # Continues constructing the data structure or argument list.
):
# Continues constructing the data structure or argument list.
    """Delete a saved blueprint and its associated steps."""
    task = (
    # Stores the computed value in task.
        db.query(TaskModel)
        # Calls db.query and processes the operation.
        .filter(TaskModel.Task_Id == task_id, TaskModel.Is_Blueprint.is_(True))
        # Continues the surrounding application logic.
        .first()
        # Continues the surrounding application logic.
    )
    # Closes the surrounding data structure or expression.
    if not task:
    # Checks whether the condition is true before running this branch.
        raise HTTPException(status_code=404, detail="Blueprint not found.")
    try:
    # Starts guarded logic that may raise an exception.
        blueprint_name = task.task_name
        # Stores the computed value in blueprint_name.
        db.delete(task)
        # Calls db.delete and processes the operation.
        reset_id_sequence_to_max(
            db,
            TaskModel.__tablename__,
            TaskModel.Task_Id.name,
        )
        db.commit()
        # Calls db.commit and processes the operation.
        log_audit_event(
        # Calls log_audit_event and processes the operation.
            "blueprint.deleted",
            actor_id=ceo.EMP_ID,
            # Stores the computed value in actor_id.
            actor_name=ceo.EMP_Name,
            # Stores the computed value in actor_name.
            target_type="blueprint",
            target_id=task_id,
            # Stores the computed value in target_id.
            details={"blueprint_name": blueprint_name},
        )
        # Closes the surrounding data structure or expression.
        return {"status": "success", "deleted_id": task_id}
    except Exception as error:
    # Handles the specified exception without stopping the application abruptly.
        db.rollback()
        # Calls db.rollback and processes the operation.
        raise HTTPException(status_code=500, detail=str(error))
        # Raises an exception to report an error.
# End of delete_master_blueprint