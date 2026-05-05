# v2/aod.py
import re
import asyncio
import time
from typing import Optional

from aod_hybrid import ask_hybrid
from memory_sqlite import (
    get_db, remember, recall,
    list_notes, delete_note, wipe_notes, export_json,
    count_notes, list_trash, restore_note, empty_trash, purge_trash
)
from intent_router import route_intent
from voice import speak, listen_once

# Ensure WS/HTTP bridge import at top-level so starting the bridge is reliable
try:
    from core.ws_http_bridge import start_ws_http_bridge
except Exception:
    # will attempt to import later if unavailable; keep runtime robust
    start_ws_http_bridge = None

# Try optional settings loader
try:
    from settings import SETTINGS
except ImportError:
    class SETTINGS:
        local_model = "llama3"
        db_path = "aod_memory.sqlite"
        speech_rate = 185

# Import TimeAgent (ensure agents/time_agent.py exists) — robust: fallback to inline implementation
try:
    from agents.time_agent import TimeAgent
    _time_agent = TimeAgent()
except Exception:
    # Fallback inline TimeAgent so AOD never hallucinates time/date/news even if import fails.
    from datetime import datetime
    import json
    try:
        import requests
    except Exception:
        requests = None

    class TimeAgent:
        def can_handle(self, step):
            q = (step.get("query","") or "").lower()
            return any(x in q for x in ["time", "date", "day", "news", "headline", "headlines"])

        def run(self, step):
            q = (step.get("query","") or "").lower()

            # TIME
            if "time" in q:
                try:
                    now = datetime.now().strftime("%I:%M %p")
                    return {"ok": True, "text": f"Current time is {now}"}
                except Exception as e:
                    return {"ok": False, "error": f"time error: {e}"}

            # DATE
            if "date" in q:
                try:
                    today = datetime.now().strftime("%d %B %Y")
                    return {"ok": True, "text": f"Today's date is {today}"}
                except Exception as e:
                    return {"ok": False, "error": f"date error: {e}"}

            # NEWS (best-effort: use inshortsapi.vercel.app if requests available)
            if "news" in q:
                if not requests:
                    return {"ok": False, "error": "news unavailable (requests not installed)"}
                try:
                    # lightweight public API — country/category 'national' used as example
                    r = requests.get("https://inshortsapi.vercel.app/news?category=national", timeout=6)
                    j = r.json()
                    articles = j.get("data") or j.get("articles") or []
                    top = []
                    for a in articles[:3]:
                        # support different payload shapes
                        t = a.get("title") or a.get("headline") or a.get("newsTitle") or None
                        if not t:
                            # try common nested shapes
                            t = json.dumps(a)[:120]
                        top.append(t)
                    if not top:
                        return {"ok": False, "error": "no news items found"}
                    return {"ok": True, "text": "Top news:\n- " + "\n- ".join(top)}
                except Exception as e:
                    return {"ok": False, "error": f"news fetch failed: {e}"}

            return {"ok": False, "error": "TimeAgent couldn't understand"}

    _time_agent = TimeAgent()

# Try to import TaskManager for multitasking; fallback to None if unavailable
_task_manager_available = True
try:
    from core.task_manager import TaskManager, register_event_listener
except Exception:
    TaskManager = None
    register_event_listener = None
    _task_manager_available = False

# Optional cost estimator from cloud wrapper
try:
    from aod_cloud_multi import _estimate_cost
except Exception:
    _estimate_cost = None

# Session cache for user-friendly indexes
SESSION = {"mem_index": [], "trash_index": []}

# Configuration
CFG = {
    "persona": "AOD — student-built hybrid assistant",
    "local_model": getattr(SETTINGS, "local_model", "llama3"),
    "embed_model": "nomic-embed-text",
    "db_path": getattr(SETTINGS, "db_path", "aod_memory.sqlite"),
    "speech_rate": getattr(SETTINGS, "speech_rate", 185),
}

BANNER = """
🔵 AOD — Phase 2 (Hybrid) + Voice + Memory + Commands
type: help
"""

HELP = """
Commands:
  // chat
  say <prompt>                 -> chat (auto Local→Cloud)
  local: <prompt>              -> force local
  cloud: <prompt>              -> force cloud
  cloud(provider)!: <prompt>   -> force cloud with provider override (e.g. cloud(groq)!:)

  // memory
  remember <text>              -> store memory
  recall <query>               -> semantic search memory
  memories | mem               -> list stored memories (with #index)
  forget #<idx> | forget ~<kw> | forget <db_id>
  wipe memory                  -> move ALL memories to trash (CONFIRM)
  export memory                -> export to aod_memory_export.json

  // trash (30-day restore window)
  trash | bin                  -> list trash (with #index)
  restore #<idx> | restore <trash_id>
  empty trash                  -> permanently delete all trash (CONFIRM)
  purge trash                  -> delete only expired items

  // actions (intent)
  open <AppName>               -> open an app (macOS)
  gold [in <city>]             -> gold tool (if API set)
  search <query>               -> open Google search
  shell: <cmd>                 -> run safe shell (sandboxed)

  // voice (optional)
  speak <text>                 -> TTS
  listen                       -> STT once (needs Vosk model folder)

  // multitask control
  cancel <task_id>             -> request cancellation of a running or queued task
  status <task_id>             -> check task status (running / queued / not found)

  exit

Tips: after 'mem' use 'forget #2'  •  use 'forget ~word' for fuzzy match
"""

# Provider override regex
_PROVIDER_RE = re.compile(r'^cloud(?:\(\s*([a-zA-Z0-9_-]+)\s*\))?(!?)\s*:\s*(.*)$', re.IGNORECASE)

def clean_input(raw: str) -> str:
    """Cleans terminal noise, ANSI codes, and double prompts."""
    if not raw:
        return ""
    raw = raw.strip()
    raw = re.sub(r'^\s*AOD>\s*', '', raw, flags=re.I)
    raw = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', raw)
    return raw.strip()

def _is_time_date_news_query(text: str) -> bool:
    """Heuristic: decide if this is a time/date/news-style query."""
    q = text.lower()
    # common short patterns we want the TimeAgent to handle
    keywords = ["time", "what time", "date", "today's date", "news", "today's news", "headline", "headlines"]
    # If the user explicitly asks for 'time' or 'date' or 'news' anywhere, treat as system query
    return any(k in q for k in keywords)

def _parse_provider_override(text: str):
    """
    Parse provider override syntax:
      cloud(provider)!: prompt  -> provider, force=True, core_prompt
      cloud!: prompt           -> provider=None, force=True, core_prompt
      cloud(provider): prompt  -> provider, force=False, core_prompt
      cloud: prompt            -> None, False, core_prompt
    """
    m = _PROVIDER_RE.match(text.strip())
    if m:
        prov = m.group(1).lower() if m.group(1) else None
        force = bool(m.group(2))
        core = m.group(3) or ""
        return prov, force, core
    return None, False, text

# --------------------- Multitask CLI (preferred) ---------------------
async def _run_multitask_cli():
    """
    Start TaskManager-based CLI loop. This will enqueue inputs into the TaskManager
    so multiple tasks can run in parallel (Comet-style).
    """
    if not _task_manager_available:
        print("⚠️ TaskManager not available — falling back to single-threaded CLI.\n")
        await _run_single_threaded_cli()
        return

    tm = TaskManager(max_workers=3)

    # event printer
    def on_event(e):
        t = e.get("type")
        if t == "task_enqueued":
            # show provider and est_cost if present
            prov = e.get("metadata", {}).get("provider")
            est = e.get("metadata", {}).get("est_cost_usd")
            meta = []
            if prov:
                meta.append(f"provider={prov}")
            if est is not None:
                meta.append(f"est_cost=${est:.4f}")
            meta_str = (" [" + ", ".join(meta) + "]") if meta else ""
            print(f"[ENQ] {e.get('task_id')} → {e.get('plan_len')} steps{meta_str}")
        elif t == "task_started":
            worker = e.get("worker", "?")
            print(f"[RUN] {e.get('task_id')} on worker {worker}")
        elif t == "task_progress":
            # progress events vary; be succinct
            sidx = e.get("step_index")
            note = e.get("step_result") or e.get("step") or e.get("progress")
            print(f"[PROG] {e.get('task_id')} step {sidx} -> {str(note)[:160]}")
        elif t == "task_finished":
            res = e.get("result")
            if isinstance(res, dict) and res.get("ok") and res.get("text"):
                out = res.get("text")
            else:
                out = str(res)[:400]
            print(f"[OK] {e.get('task_id')} → {out}")
        elif t == "task_error":
            print(f"[ERR] {e.get('task_id')} → {e.get('error')}")
        elif t == "task_cancel_requested":
            print(f"[CANCEL REQUESTED] {e.get('task_id')}")
        elif t == "task_cancelled" or t == "task_cancelled_postrun":
            print(f"[CANCELLED] {e.get('task_id')}")
        elif t == "task_removed_from_queue":
            print(f"[REMOVED] {e.get('task_id')} from queue")
        elif t == "task_blocked_cost":
            print(f"[COST BLOCK] {e.get('task_id')} → est ${e.get('est_cost'):.4f}")
        else:
            # small generic print for other events if useful
            if isinstance(e, dict) and ('task_id' in e):
                print(f"[E] {e.get('type')} {e.get('task_id')}")
            # else ignore noisy events

    # register event listener (safe if register_event_listener is available)
    try:
        if register_event_listener:
            register_event_listener(on_event)
    except Exception:
        pass

    await tm.start()

    # start the WS+HTTP bridge for UI & cancel (non-blocking)
    try:
        # prefer top-level import if available, otherwise try dynamic import
        if start_ws_http_bridge is None:
            from core.ws_http_bridge import start_ws_http_bridge as _dynamic_bridge
            asyncio.create_task(_dynamic_bridge(tm, host="127.0.0.1", http_port=8766))
        else:
            asyncio.create_task(start_ws_http_bridge(tm, host="127.0.0.1", http_port=8766))
        print("UI bridge started → http://127.0.0.1:8766")
    except Exception as e:
        print(f"⚠️ UI bridge failed to start: {e}")

    print(BANNER)
    print("AOD Multitask Mode Active — type 'help' for commands. Type exit/quit to stop.\n")

    # main loop: read input, enqueue tasks
    loop = asyncio.get_event_loop()
    try:
        while True:
            # run blocking input in executor so event loop isn't blocked
            raw = await loop.run_in_executor(None, input, "AOD> ")
            raw = clean_input(raw)
            if not raw:
                continue
            raw_l = raw.lower()

            # --- FORCE DEMO ENQUEUE SNIPPET ---
            # If user types LONG_TEST or DETERMINISTIC_TEST, always enqueue and print ENQ-ID for demo/cancel
            if any(k in raw.upper() for k in ("LONG_TEST", "DETERMINISTIC_TEST")):
                try:
                    task_id = await tm.enqueue([{"type": "prompt", "prompt": raw}], priority=10, metadata={"forced_demo": True})
                    print(f"[ENQ-ID] {task_id}")
                except Exception as e:
                    print(f"⚠️ forced enqueue failed: {e}")
                continue
            # --- END FORCE SNIPPET ---

            # Exit / Help handled locally (no need to enqueue)
            if raw_l in ("exit", "quit"):
                print("bye.")
                await tm.shutdown()
                break
            if raw_l == "help":
                print(HELP)
                continue

            # Voice
            if raw_l.startswith("speak "):
                # TTS is immediate, don't enqueue
                speak(raw[6:], CFG["speech_rate"])
                print()
                continue

            if raw_l == "listen":
                print("🎙️ speak…")
                heard = listen_once()
                print("you said:", heard, "\n")
                continue

            # CLI control: cancel and status helpers
            if raw_l.startswith("cancel "):
                arg = raw.split(" ", 1)[1].strip()
                try:
                    ok = False
                    # prefer request_cancel (sets cancel_flag + cancels wrapper)
                    if hasattr(tm, "request_cancel"):
                        ok = tm.request_cancel(arg)
                    elif hasattr(tm, "cancel_task"):
                        ok = tm.cancel_task(arg)
                    if ok:
                        print(f"[OK] cancellation requested for {arg}\n")
                    else:
                        print(f"[NOT FOUND] No running/queued task with id {arg}\n")
                except Exception as e:
                    print(f"⚠️ Cancel failed: {e}\n")
                continue

            if raw_l.startswith("status "):
                arg = raw.split(" ", 1)[1].strip()
                try:
                    status = "not found"
                    if hasattr(tm, "running_wrappers") and arg in tm.running_wrappers:
                        status = "running"
                    else:
                        # scan queue non-destructively
                        found = False
                        q_items = []
                        try:
                            while not tm._queue.empty():
                                it = tm._queue.get_nowait()
                                q_items.append(it)
                                if it.id == arg:
                                    found = True
                                tm._queue.task_done()
                        except Exception:
                            pass
                        # put them back
                        for it in q_items:
                            try:
                                tm._queue.put_nowait(it)
                            except Exception:
                                pass
                        if found:
                            status = "queued"
                    print(f"[STATUS] {arg} -> {status}\n")
                except Exception as e:
                    print(f"⚠️ Status check failed: {e}\n")
                continue

            # Memory commands — handle immediately (not enqueued)
            if raw_l.startswith("remember "):
                try:
                    print(remember(get_db(CFG["db_path"]), raw[len("remember "):], CFG["embed_model"]), "\n")
                except Exception as e:
                    print(f"⚠️ Memory save failed: {e}\n")
                continue

            if raw_l.startswith("recall "):
                q = raw[len("recall "):].strip()
                try:
                    hits = recall(get_db(CFG["db_path"]), q, CFG["embed_model"], topk=5)
                    if not hits:
                        print("(no relevant memories found)\n")
                    else:
                        for s, _id, t in hits:
                            disp = min(1.0, s)
                            print(f"{disp:.3f}  {t}")
                    print()
                except Exception as e:
                    print(f"⚠️ Recall failed: {e}\n")
                continue

            if raw_l in ("memories", "mem"):
                try:
                    con = get_db(CFG["db_path"])
                    rows = list_notes(con, limit=200)
                    SESSION["mem_index"] = [rid for rid, _ in rows]
                    if not rows:
                        print("(no memories)\n")
                    else:
                        print("🧠 Stored Memories:\n")
                        for i, (rid, text) in enumerate(rows, start=1):
                            print(f" #{i:2d}  {text}")
                        print("\nTip: use 'forget #2' or 'forget ~keyword'\n")
                except Exception as e:
                    print(f"⚠️ Memory list failed: {e}\n")
                continue

            if raw_l.startswith("forget ") or raw_l.startswith("rm "):
                arg = raw.split(" ", 1)[1].strip()
                try:
                    con = get_db(CFG["db_path"])
                    # A) index-based
                    if arg.startswith("#"):
                        idx = int(arg[1:])
                        db_id = SESSION["mem_index"][idx - 1]
                        print(delete_note(con, db_id), "\n")
                        continue

                    # B) fuzzy
                    if arg.startswith("~"):
                        key = arg[1:].strip().lower()
                        rows = list_notes(con, limit=200)
                        match = next(((rid, t) for (rid, t) in rows if key in t.lower()), None)
                        if match:
                            rid, t = match
                            print(delete_note(con, rid), f"  ({t})\n")
                        else:
                            print("no match. try: mem → see indexes, or use a clearer ~keyword\n")
                        continue

                    # C) direct ID
                    nid = int(arg)
                    print(delete_note(con, nid), "\n")

                except Exception as e:
                    print(f"⚠️ Forget failed: {e}\n")
                continue

            if raw_l in ("wipe memory", "reset memory", "clear memory"):
                try:
                    con = get_db(CFG["db_path"])
                    n = count_notes(con)
                    confirm = input(f"Type CONFIRM to move ALL ({n}) memories to trash: ").strip().upper()
                    if confirm in ("CONFIRM", "YES", "Y"):
                        print(wipe_notes(con), "\n")
                    else:
                        print("❎ cancelled.\n")
                except Exception as e:
                    print(f"⚠️ Wipe failed: {e}\n")
                continue

            if raw_l.startswith("export memory"):
                try:
                    path = "aod_memory_export.json"
                    con = get_db(CFG["db_path"])
                    print(export_json(con, path), "\n")
                except Exception as e:
                    print(f"⚠️ Export failed: {e}\n")
                continue

            # Trash commands (immediate)
            if raw_l in ("trash", "bin"):
                try:
                    con = get_db(CFG["db_path"])
                    rows = list_trash(con, limit=200)
                    SESSION["trash_index"] = [tid for (tid, _nid, _txt, _left) in rows]
                    if not rows:
                        print("(trash empty)\n")
                    else:
                        print("🗑️ Trash (30-day auto-expiry):\n")
                        for i, (tid, nid, txt, days_left) in enumerate(rows, start=1):
                            print(f" #{i:2d}  (from {nid})  [{days_left:02d}d left]  {txt}")
                        print("\nTip: use 'restore #1' or 'restore <trash_id>'\n")
                except Exception as e:
                    print(f"⚠️ Trash read failed: {e}\n")
                continue

            if raw_l.startswith("restore "):
                arg = raw.split(" ", 1)[1].strip()
                try:
                    con = get_db(CFG["db_path"])
                    if arg.startswith("#"):
                        idx = int(arg[1:])
                        tid = SESSION["trash_index"][idx - 1]
                        print(restore_note(con, tid), "\n")
                    else:
                        tid = int(arg)
                        print(restore_note(con, tid), "\n")
                except Exception as e:
                    print(f"⚠️ Restore failed: {e}\n")
                continue

            if raw_l == "empty trash":
                confirm = input("Type CONFIRM to permanently delete ALL trash: ").strip().upper()
                if confirm in ("CONFIRM", "YES", "Y"):
                    try:
                        con = get_db(CFG["db_path"])
                        print(empty_trash(con), "\n")
                    except Exception as e:
                        print(f"⚠️ Empty trash failed: {e}\n")
                else:
                    print("❎ cancelled.\n")
                continue

            if raw_l == "purge trash":
                try:
                    con = get_db(CFG["db_path"])
                    print(purge_trash(con), "\n")
                except Exception as e:
                    print(f"⚠️ Purge failed: {e}\n")
                continue

            # Intents / Actions (immediate)
            if any(raw_l.startswith(p) for p in ("open ", "gold", "gold rate", "search ", "web ", "shell:")):
                try:
                    print(route_intent(raw), "\n")
                except Exception as e:
                    print(f"⚠️ Intent failed: {e}\n")
                continue

            # Time/Date/News override: prefer TimeAgent before LLM (immediate)
            if _time_agent and _is_time_date_news_query(raw):
                try:
                    res = _time_agent.run({"query": raw})
                    if isinstance(res, dict):
                        if res.get("ok", True):
                            txt = res.get("text") or res.get("message") or str(res)
                            print(txt + "\n")
                        else:
                            err = res.get("error") or res.get("message") or "unknown"
                            print(f"[TimeAgent failed: {err}]  Falling back to hybrid...\n")
                            # enqueue fallback hybrid so it's visible in task queue
                            # Use provider parsing so metadata is attached if user included cloud: prefix
                            prov, force, core_prompt = _parse_provider_override(raw)
                            try:
                                # simple metadata
                                meta = {}
                                if prov:
                                    meta["provider"] = prov
                                if force:
                                    meta["force"] = True
                                # attach cost estimate if available
                                if _estimate_cost:
                                    try:
                                        p = prov or "openai"
                                        est = _estimate_cost(p, core_prompt, max_tokens=512)
                                        meta["est_cost_usd"] = est
                                    except Exception:
                                        pass
                                # enqueue and show immediate ENQ-ID
                                try:
                                    task_id = await tm.enqueue(core_prompt if prov else raw, priority=50, metadata=meta)
                                    print(f"[ENQ-ID] {task_id}")
                                except Exception:
                                    # fallback direct hybrid call to keep behavior if enqueue fails
                                    print(ask_hybrid(raw) + "\n")
                            except Exception:
                                # fallback direct hybrid call to keep behavior if enqueue fails
                                print(ask_hybrid(raw) + "\n")
                    else:
                        print(str(res) + "\n")
                except Exception as e:
                    print(f"⚠️ TimeAgent error: {e}\n")
                continue

            # CHAT: enqueue general chat / cloud/local requests into TaskManager for parallel handling
            # We keep some shortcuts: "local:" and "cloud:" are still supported as part of the prompt.
            try:
                # parse provider override like cloud(groq)!: ... or cloud!: ...
                provider, force, core_prompt = _parse_provider_override(raw)
                metadata = {}
                enqueue_text = raw

                if provider:
                    metadata["provider"] = provider
                    enqueue_text = core_prompt  # strip the prefix when enqueuing

                if force:
                    metadata["force"] = True

                # Optional: attach cost estimate if estimator available
                priority = 50  # default priority (lower == run earlier)
                if _estimate_cost:
                    try:
                        p = provider or "openai"
                        est = _estimate_cost(p, enqueue_text, max_tokens=512)
                        metadata["est_cost_usd"] = est
                        # if expensive and not forced, mark lower urgency (higher numeric)
                        if est > 0.10 and not force:
                            priority = 80
                        else:
                            priority = 50
                    except Exception:
                        priority = 50

                # If forced, make it urgent
                if metadata.get("force"):
                    priority = 10

                # enqueue and print immediate ENQ-ID so user can cancel reliably
                try:
                    task_id = await tm.enqueue(enqueue_text, priority=priority, metadata=metadata)
                    print(f"[ENQ-ID] {task_id}")
                except Exception as e:
                    print(f"⚠️ Enqueue failed: {e}\n")
            except Exception as e:
                print(f"⚠️ Enqueue failed: {e}\n")

    except (EOFError, KeyboardInterrupt):
        print("\nbye.")
        await tm.shutdown()
        return


# --------------------- Single-threaded CLI (fallback) ---------------------
async def _run_single_threaded_cli():
    """
    If TaskManager isn't importable or user prefers single-threaded mode,
    this function preserves the original blocking behavior.
    """
    print(BANNER)
    while True:
        try:
            raw = input("AOD> ")
        except (EOFError, KeyboardInterrupt):
            print("\nbye.")
            break

        raw = clean_input(raw)
        if not raw:
            continue

        raw_l = raw.lower()

        # Exit / Help
        if raw_l in ("exit", "quit"):
            print("bye.")
            break
        if raw_l == "help":
            print(HELP)
            continue

        # Voice
        if raw_l.startswith("speak "):
            speak(raw[6:], CFG["speech_rate"])
            print()
            continue

        if raw_l == "listen":
            print("🎙️ speak…")
            heard = listen_once()
            print("you said:", heard, "\n")
            continue

        # Memory commands
        if raw_l.startswith("remember "):
            try:
                print(remember(get_db(CFG["db_path"]), raw[len("remember "):], CFG["embed_model"]), "\n")
            except Exception as e:
                print(f"⚠️ Memory save failed: {e}\n")
            continue

        if raw_l.startswith("recall "):
            q = raw[len("recall "):].strip()
            try:
                hits = recall(get_db(CFG["db_path"]), q, CFG["embed_model"], topk=5)
                if not hits:
                    print("(no relevant memories found)\n")
                else:
                    for s, _id, t in hits:
                        disp = min(1.0, s)
                        print(f"{disp:.3f}  {t}")
                print()
            except Exception as e:
                print(f"⚠️ Recall failed: {e}\n")
            continue

        if raw_l in ("memories", "mem"):
            try:
                rows = list_notes(get_db(CFG["db_path"]), limit=200)
                SESSION["mem_index"] = [rid for rid, _ in rows]
                if not rows:
                    print("(no memories)\n")
                else:
                    print("🧠 Stored Memories:\n")
                    for i, (rid, text) in enumerate(rows, start=1):
                        print(f" #{i:2d}  {text}")
                    print("\nTip: use 'forget #2' or 'forget ~keyword'\n")
            except Exception as e:
                print(f"⚠️ Memory list failed: {e}\n")
            continue

        if raw_l.startswith("forget ") or raw_l.startswith("rm "):
            arg = raw.split(" ", 1)[1].strip()
            try:
                con = get_db(CFG["db_path"])
                if arg.startswith("#"):
                    idx = int(arg[1:])
                    db_id = SESSION["mem_index"][idx - 1]
                    print(delete_note(con, db_id), "\n")
                    continue
                if arg.startswith("~"):
                    key = arg[1:].strip().lower()
                    rows = list_notes(con, limit=200)
                    match = next(((rid, t) for (rid, t) in rows if key in t.lower()), None)
                    if match:
                        rid, t = match
                        print(delete_note(con, rid), f"  ({t})\n")
                    else:
                        print("no match. try: mem → see indexes, or use a clearer ~keyword\n")
                    continue
                nid = int(arg)
                print(delete_note(con, nid), "\n")
            except Exception as e:
                print(f"⚠️ Forget failed: {e}\n")
            continue

        if raw_l in ("wipe memory", "reset memory", "clear memory"):
            try:
                n = count_notes(get_db(CFG["db_path"]))
                confirm = input(f"Type CONFIRM to move ALL ({n}) memories to trash: ").strip().upper()
                if confirm in ("CONFIRM", "YES", "Y"):
                    print(wipe_notes(get_db(CFG["db_path"])), "\n")
                else:
                    print("❎ cancelled.\n")
            except Exception as e:
                print(f"⚠️ Wipe failed: {e}\n")
            continue

        if raw_l.startswith("export memory"):
            try:
                path = "aod_memory_export.json"
                print(export_json(get_db(CFG["db_path"]), path), "\n")
            except Exception as e:
                print(f"⚠️ Export failed: {e}\n")
            continue

        # Trash
        if raw_l in ("trash", "bin"):
            try:
                rows = list_trash(get_db(CFG["db_path"]), limit=200)
                SESSION["trash_index"] = [tid for (tid, _nid, _txt, _left) in rows]
                if not rows:
                    print("(trash empty)\n")
                else:
                    print("🗑️ Trash (30-day auto-expiry):\n")
                    for i, (tid, nid, txt, days_left) in enumerate(rows, start=1):
                        print(f" #{i:2d}  (from {nid})  [{days_left:02d}d left]  {txt}")
                    print("\nTip: use 'restore #1' or 'restore <trash_id>'\n")
            except Exception as e:
                print(f"⚠️ Trash read failed: {e}\n")
            continue

        if raw_l.startswith("restore "):
            arg = raw.split(" ", 1)[1].strip()
            try:
                if arg.startswith("#"):
                    idx = int(arg[1:])
                    tid = SESSION["trash_index"][idx - 1]
                    print(restore_note(get_db(CFG["db_path"]), tid), "\n")
                else:
                    tid = int(arg)
                    print(restore_note(get_db(CFG["db_path"]), tid), "\n")
            except Exception as e:
                print(f"⚠️ Restore failed: {e}\n")
            continue

        if raw_l == "empty trash":
            confirm = input("Type CONFIRM to permanently delete ALL trash: ").strip().upper()
            if confirm in ("CONFIRM", "YES", "Y"):
                try:
                    print(empty_trash(get_db(CFG["db_path"])), "\n")
                except Exception as e:
                    print(f"⚠️ Empty trash failed: {e}\n")
            else:
                print("❎ cancelled.\n")
            continue

        if raw_l == "purge trash":
            try:
                print(purge_trash(get_db(CFG["db_path"])), "\n")
            except Exception as e:
                print(f"⚠️ Purge failed: {e}\n")
            continue

        # Intents / actions
        if any(raw_l.startswith(p) for p in ("open ", "gold", "gold rate", "search ", "web ", "shell:")):
            try:
                print(route_intent(raw), "\n")
            except Exception as e:
                print(f"⚠️ Intent failed: {e}\n")
            continue

        # TimeAgent override
        if _time_agent and _is_time_date_news_query(raw):
            try:
                res = _time_agent.run({"query": raw})
                if isinstance(res, dict):
                    if res.get("ok", True):
                        txt = res.get("text") or res.get("message") or str(res)
                        print(txt + "\n")
                    else:
                        err = res.get("error") or res.get("message") or "unknown"
                        print(f"[TimeAgent failed: {err}]  Falling back to hybrid...\n")
                        print(ask_hybrid(raw) + "\n")
                else:
                    print(str(res) + "\n")
            except Exception as e:
                print(f"⚠️ TimeAgent error: {e}\n")
            continue

        # Chat (blocking)
        try:
            if raw_l.startswith("local:") or raw_l.startswith("cloud:"):
                print(ask_hybrid(raw), "\n")
            elif raw_l.startswith("say "):
                print(ask_hybrid(raw[4:].strip()), "\n")
            else:
                print(ask_hybrid(raw), "\n")
        except Exception as e:
            print(f"⚠️ Chat failed: {e}\n")


# --------------------- Entrypoint ---------------------
def main():
    if _task_manager_available:
        try:
            asyncio.run(_run_multitask_cli())
            return
        except Exception as e:
            print(f"⚠️ Multitask CLI failed, falling back to single-threaded mode: {e}\n")
    # fallback synchronous loop
    try:
        asyncio.run(_run_single_threaded_cli())
    except Exception as e:
        print(f"Fatal error running CLI: {e}")


if __name__ == "__main__":
    main()
