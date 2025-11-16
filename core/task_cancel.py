# core/task_cancel.py
"""
Cancellation helpers for Task objects.

- attach_cancel_flag(task): attach an asyncio.Event to the task (idempotent).
- request_cancel(task or task_id, task_registry=None): set cancel flag OR return False.
- is_cancel_requested(task): check flag.
- clear_cancel_flag(task): clear flag (for reuse, if desired).

This file intentionally does not know about the TaskManager internals (queue/wrappers).
It only provides utilities to attach and signal cancel flags on Task-like objects that
have .id attribute.
"""

import asyncio
from typing import Any

def attach_cancel_flag(task: Any):
    """
    Ensure the given task object has a cancel_flag asyncio.Event.
    Idempotent: safe to call multiple times.
    """
    if getattr(task, "cancel_flag", None) is None:
        # create event attached to the task
        task.cancel_flag = asyncio.Event()
    return task.cancel_flag

def request_cancel_on_task(task: Any) -> bool:
    """
    Request cancellation for a specific task object by setting its cancel_flag.
    Returns True if flag was set, False if task had no flag to set.
    """
    ev = getattr(task, "cancel_flag", None)
    if ev is None:
        # not attached -> attach and set
        ev = asyncio.Event()
        task.cancel_flag = ev
    # set it
    try:
        ev.set()
        return True
    except Exception:
        return False

def is_cancel_requested(task: Any) -> bool:
    ev = getattr(task, "cancel_flag", None)
    if ev is None:
        return False
    return ev.is_set()

def clear_cancel_flag(task: Any) -> bool:
    """
    Clear the cancel flag if present. Note: asyncio.Event has no clear() method prior to Python 3.11,
    so we recreate the event to 'clear' it.
    """
    if getattr(task, "cancel_flag", None) is None:
        return False
    try:
        task.cancel_flag = asyncio.Event()
        return True
    except Exception:
        return False
