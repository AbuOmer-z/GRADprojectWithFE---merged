"""Append timestamped business events to a JSON Lines text log."""

import json
# Imports the json module for use below.
import threading
# Imports the threading module for use below.
from datetime import datetime, timezone
# Imports datetime, timezone from the datetime module.
from pathlib import Path
# Imports Path from the pathlib module.
from typing import Any, Optional
# Imports Any, Optional from the typing module.


AUDIT_LOG_PATH = Path(__file__).resolve().parent.parent / "audit_log.txt"
_write_lock = threading.Lock()
# Stores the computed value in _write_lock.
AUDIT_LOG_PATH.touch(exist_ok=True)
# Calls AUDIT_LOG_PATH.touch and processes the operation.


def log_audit_event(
# Defines the log_audit_event function.
    event_type: str,
    # Continues constructing the data structure or argument list.
    *,
    # Continues constructing the data structure or argument list.
    actor_id: Optional[int] = None,
    # Continues constructing the data structure or argument list.
    actor_name: Optional[str] = None,
    # Continues constructing the data structure or argument list.
    target_type: Optional[str] = None,
    # Continues constructing the data structure or argument list.
    target_id: Optional[int | str] = None,
    # Continues constructing the data structure or argument list.
    details: Optional[dict[str, Any]] = None,
    # Continues constructing the data structure or argument list.
) -> None:
# Continues constructing the data structure or argument list.
    """Append one structured event without recording credentials or report text."""
    record: dict[str, Any] = {
    # Continues the surrounding application logic.
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "event": event_type,
    }
    # Closes the surrounding data structure or expression.
    if actor_id is not None:
    # Checks whether the condition is true before running this branch.
        record["actor"] = {"employee_id": actor_id, "name": actor_name}
    if target_type is not None:
    # Checks whether the condition is true before running this branch.
        record["target"] = {"type": target_type, "id": target_id}
    if details:
    # Checks whether the condition is true before running this branch.
        record["details"] = details

    encoded_record = json.dumps(record, ensure_ascii=False, default=str)
    # Stores the computed value in encoded_record.
    with _write_lock:
    # Manages the setup and cleanup of a resource or context.
        with AUDIT_LOG_PATH.open("a", encoding="utf-8") as audit_file:
            audit_file.write(encoded_record + "\n")
            audit_file.flush()
            # Calls audit_file.flush and processes the operation.
# End of log_audit_event
