# core/task_manager.py
"""
Enhanced TaskManager with cancellation helpers integrated.

- attach_cancel_flag ensures every Task has a cancel_flag (asyncio.Event).
- request_cancel() requests cancellation for running or queued tasks.
- _run_task_wrapper checks cancel_flag before/after heavy ops and responds gracefully.
"""

import asyncio
import uuid
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable

# use the reflect function you already have
from .reflection import reflect

# cancellation helpers (relative import within core package)
from .task_cancel import attach_cancel_flag, request_cancel_on_task

# Simple in-process event bus
_event_listeners: List[Callable[[dict], None]] = []


def register_event_listener(fn: Callable[[dict], None]):
    """Register a callback to receive TaskManager events."""
    _event_listeners.append(fn)


def _emit(evt: dict):
    for fn in list(_event_listeners):
        try:
            fn(evt)
        except Exception:
            # avoid bubbling listener errors
            pass


@dataclass(order=True)
class Task:
    # Priority queue ordering: lower numeric value = higher priority
    priority: int
    created_at: float = field(default_factory=time.time, compare=False)
    id: str = field(default_factory=lambda: str(uuid.uuid4()), compare=False)
    plan: List[dict] = field(default_factory=list, compare=False)  # list of steps
    metadata: Dict[str, Any] = field(default_factory=dict, compare=False)
    status: str = field(default="queued", compare=False)
    result: Optional[Any] = field(default=None, compare=False)
    # cancel_flag is attached at enqueue time via attach_cancel_flag()
    cancel_flag: Optional[Any] = field(default=None, compare=False)
    started_at: Optional[float] = field(default=None, compare=False)
    finished_at: Optional[float] = field(default=None, compare=False)


class TaskManager:
    def __init__(self, agent_pool, max_workers: int = 3):
        """
        agent_pool: an object exposing execute(step: dict) -> result (sync).
        max_workers: number of concurrent worker coroutines.
        """
        self.agent_pool = agent_pool
        self.max_workers = max_workers
        self._queue: "asyncio.PriorityQueue[Task]" = asyncio.PriorityQueue()
        self._workers: List[asyncio.Task] = []
        self.running_wrappers: Dict[str, asyncio.Task] = {}  # task_id -> asyncio.Task wrapper
        self._shutdown = False

    # ---------------------
    # Backwards-compatible synchronous run_plan (keeps original behavior)
    # ---------------------
    def run_plan(self, plan: List[dict]) -> List[Any]:
        """
        Synchronous execution of a plan (same semantics as old code).
        Uses reflect() to decide retry/stop after each step.
        """
        results = []
        for idx, step in enumerate(plan):
            try:
                res = self.agent_pool.execute(step)
                results.append(res)
            except Exception as e:
                results.append({"ok": False, "error": str(e)})
                # reflect on the error result so the old flow still gets a chance to decide
                try:
                    ref = reflect(results[-1])
                except Exception:
                    # If reflect fails, stop
                    break
                if getattr(ref, "decision", None) == "retry":
                    try:
                        res = self.agent_pool.execute(step)
                        results.append(res)
                    except Exception as e2:
                        results.append({"ok": False, "error": str(e2)})
                        break
                if getattr(ref, "decision", None) == "stop":
                    break
                # continue to next step on other decisions
            else:
                # normal path: consult reflect() for retry/stop
                try:
                    ref = reflect(res)
                    if getattr(ref, "decision", None) == "retry":
                        # single retry attempt as before
                        try:
                            res2 = self.agent_pool.execute(step)
                            results.append(res2)
                        except Exception as e3:
                            results.append({"ok": False, "error": str(e3)})
                            break
                    if getattr(ref, "decision", None) == "stop":
                        break
                except Exception:
                    # if reflect fails, continue gracefully
                    pass
        return results

    # ---------------------
    # Async multitasking API
    # ---------------------
    async def start(self):
        """Start worker pool."""
        self._shutdown = False
        for i in range(self.max_workers):
            w = asyncio.create_task(self._worker_loop(i))
            self._workers.append(w)
        _emit({"type": "manager_started", "max_workers": self.max_workers})

    async def shutdown(self):
        """Shutdown workers and cancel running wrappers."""
        self._shutdown = True
        # cancel running wrappers (these are asyncio Tasks)
        for t in list(self.running_wrappers.values()):
            try:
                t.cancel()
            except Exception:
                pass
        # cancel worker loops
        for w in self._workers:
            try:
                w.cancel()
            except Exception:
                pass
        # wait for them to finish
        await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers = []
        _emit({"type": "manager_shutdown"})

    async def enqueue(self, plan: List[dict], priority: int = 50, metadata: Dict[str, Any] = None) -> str:
        """
        Enqueue a plan (list of step dicts). Returns task_id.
        Attaches a cancel_flag to the Task so it can be cancelled later.
        """
        metadata = metadata or {}
        task = Task(priority=priority, plan=plan, metadata=metadata)
        # ensure cancel_flag exists (idempotent)
        try:
            attach_cancel_flag(task)
        except Exception:
            # attach best-effort; proceed even if attach fails
            pass
        await self._queue.put(task)
        _emit({"type": "task_enqueued", "task_id": task.id, "priority": priority, "metadata": metadata, "plan_len": len(plan)})
        return task.id

    def cancel_task(self, task_id: str) -> bool:
        """
        Backwards-compatible cancel: cancels wrapper if running, or removes from queue.
        Keeps old behaviour but does NOT set task.cancel_flag on queued tasks.
        Prefer using request_cancel() below.
        """
        # 1) if running, cancel wrapper
        wrapper = self.running_wrappers.get(task_id)
        if wrapper and not wrapper.done():
            wrapper.cancel()
            _emit({"type": "task_cancel_requested", "task_id": task_id})
            return True

        # 2) try to remove from queue (PriorityQueue has no removal API)
        removed = False
        temp: List[Task] = []
        try:
            while not self._queue.empty():
                t: Task = self._queue.get_nowait()
                if t.id == task_id:
                    removed = True
                    self._queue.task_done()
                    _emit({"type": "task_removed_from_queue", "task_id": task_id})
                    continue
                temp.append(t)
                self._queue.task_done()
        except Exception:
            # ignore empty queue / race conditions
            pass

        # put back remaining items
        for t in temp:
            try:
                self._queue.put_nowait(t)
            except Exception:
                pass

        return removed

    def request_cancel(self, task_id: str) -> bool:
        """
        Request cancellation of a task by id.
        - If running: set the task.cancel_flag (via wrapper._task_obj) and cancel the asyncio wrapper.
        - If queued: remove it from queue and set its cancel_flag.
        Returns True if cancellation requested/removed, False if not found.
        """
        # 1) If running, find wrapper and underlying task object
        wrapper = self.running_wrappers.get(task_id)
        if wrapper:
            # try to fetch the attached task object we stored earlier
            tobj = getattr(wrapper, "_task_obj", None)
            if tobj:
                try:
                    request_cancel_on_task(tobj)
                except Exception:
                    pass
            # also cancel the wrapper so it wakes up quickly
            try:
                wrapper.cancel()
            except Exception:
                pass
            _emit({"type": "task_cancel_requested", "task_id": task_id})
            return True

        # 2) If not running, try to remove from queue and set cancel_flag on the removed task
        removed = False
        temp = []
        try:
            while not self._queue.empty():
                t = self._queue.get_nowait()
                if t.id == task_id:
                    removed = True
                    try:
                        request_cancel_on_task(t)
                    except Exception:
                        pass
                    self._queue.task_done()
                    _emit({"type": "task_removed_from_queue", "task_id": task_id})
                    continue
                temp.append(t)
                self._queue.task_done()
        except Exception:
            pass

        # put back remaining items
        for t in temp:
            try:
                self._queue.put_nowait(t)
            except Exception:
                pass

        return removed

    # ---------------------
    # Internal worker loop
    # ---------------------
    async def _worker_loop(self, worker_index: int):
        loop = asyncio.get_running_loop()
        while not self._shutdown:
            try:
                task: Task = await self._queue.get()
            except asyncio.CancelledError:
                return
            if task is None:
                self._queue.task_done()
                continue

            # run the task in a wrapper so we can cancel it via running_wrappers
            wrapper = asyncio.create_task(self._run_task_wrapper(task, worker_index))
            # attach original task object to wrapper so external canceler can set its cancel_flag
            try:
                wrapper._task_obj = task
            except Exception:
                pass
            self.running_wrappers[task.id] = wrapper
            try:
                await wrapper
            except asyncio.CancelledError:
                _emit({"type": "task_cancelled", "task_id": task.id})
            except Exception as e:
                _emit({"type": "task_error", "task_id": task.id, "error": str(e)})
            finally:
                self.running_wrappers.pop(task.id, None)
                self._queue.task_done()

    async def _run_task_wrapper(self, task: Task, worker_index: int):
        """
        Executes a Task.plan step-by-step using agent_pool.execute inside a threadpool
        (because agent_pool.execute is expected to be synchronous).
        Respects reflect() decisions (retry/stop) and handles cancellation requests.
        """
        task.status = "running"
        task.started_at = time.time()
        _emit({"type": "task_started", "task_id": task.id, "worker": worker_index, "plan_len": len(task.plan)})

        loop = asyncio.get_running_loop()
        results = []

        try:
            for idx, step in enumerate(task.plan):
                # --- check cancellation BEFORE starting the step ---
                if getattr(task, "cancel_flag", None) and task.cancel_flag.is_set():
                    task.status = "cancelled"
                    task.finished_at = time.time()
                    _emit({"type": "task_cancelled", "task_id": task.id, "at_step": idx})
                    task.result = {"ok": False, "error": "cancelled"}
                    return

                # emit progress
                _emit({"type": "task_progress", "task_id": task.id, "step_index": idx, "step": step})

                # Execute the step using agent_pool.execute in executor to avoid blocking event loop
                try:
                    res = await loop.run_in_executor(None, self.agent_pool.execute, step)
                except asyncio.CancelledError:
                    # wrapper was cancelled by cancel_task/request_cancel; propagate as cancelled
                    task.status = "cancelled"
                    task.finished_at = time.time()
                    _emit({"type": "task_cancelled", "task_id": task.id, "at_step": idx})
                    task.result = {"ok": False, "error": "cancelled"}
                    return
                except Exception as e:
                    res = {"ok": False, "error": str(e)}

                # --- check cancellation AFTER heavy op ---
                if getattr(task, "cancel_flag", None) and task.cancel_flag.is_set():
                    task.status = "cancelled"
                    task.finished_at = time.time()
                    _emit({"type": "task_cancelled_postrun", "task_id": task.id, "at_step": idx})
                    task.result = {"ok": False, "error": "cancelled"}
                    return

                results.append(res)
                _emit({"type": "task_progress", "task_id": task.id, "step_index": idx, "step_result": res})

                # reflect on result
                try:
                    ref = reflect(res)
                except Exception as e:
                    # If reflect fails, log and continue
                    _emit({"type": "task_reflect_error", "task_id": task.id, "step_index": idx, "error": str(e)})
                    ref = None

                # decision handling
                decision = getattr(ref, "decision", None) if ref is not None else None
                if decision == "retry":
                    _emit({"type": "task_retrying", "task_id": task.id, "step_index": idx})
                    # single retry attempt (like original)
                    try:
                        retry_res = await loop.run_in_executor(None, self.agent_pool.execute, step)
                    except asyncio.CancelledError:
                        task.status = "cancelled"
                        task.finished_at = time.time()
                        _emit({"type": "task_cancelled", "task_id": task.id, "during_retry_step": idx})
                        task.result = {"ok": False, "error": "cancelled"}
                        return
                    except Exception as e:
                        retry_res = {"ok": False, "error": str(e)}
                    # check cancel after retry run
                    if getattr(task, "cancel_flag", None) and task.cancel_flag.is_set():
                        task.status = "cancelled"
                        task.finished_at = time.time()
                        _emit({"type": "task_cancelled_postrun", "task_id": task.id, "at_step": idx})
                        task.result = {"ok": False, "error": "cancelled"}
                        return

                    results.append(retry_res)
                    _emit({"type": "task_progress", "task_id": task.id, "step_index": idx, "retry_result": retry_res})
                    # after retry, continue to next step unless reflect says otherwise on retry result
                    try:
                        ref2 = reflect(retry_res)
                        if getattr(ref2, "decision", None) == "stop":
                            _emit({"type": "task_stopped_by_reflect", "task_id": task.id, "at_step": idx})
                            task.status = "finished"
                            task.finished_at = time.time()
                            task.result = results
                            _emit({"type": "task_finished", "task_id": task.id, "result": results})
                            return
                    except Exception:
                        pass

                elif decision == "stop":
                    _emit({"type": "task_stopped_by_reflect", "task_id": task.id, "at_step": idx})
                    task.status = "finished"
                    task.finished_at = time.time()
                    task.result = results
                    _emit({"type": "task_finished", "task_id": task.id, "result": results})
                    return

                # continue to next step

            # finished all steps
            task.status = "finished"
            task.finished_at = time.time()
            task.result = results
            _emit({"type": "task_finished", "task_id": task.id, "result": results})
            return

        except Exception as e:
            task.status = "error"
            task.finished_at = time.time()
            task.result = {"ok": False, "error": str(e)}
            _emit({"type": "task_error", "task_id": task.id, "error": str(e)})
            return

    # Convenience: run a single-step "prompt" as a plan with one step
    async def run_prompt(self, prompt: str, priority: int = 50, metadata: Dict[str, Any] = None) -> str:
        """
        Enqueue a single-step plan and return the task id.
        Use this if you want to run a plain prompt via agent_pool (which should handle step structure).
        """
        step = {"type": "prompt", "prompt": prompt}
        return await self.enqueue([step], priority=priority, metadata=metadata)
