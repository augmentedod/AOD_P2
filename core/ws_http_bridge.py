# core/ws_http_bridge.py
"""
Lightweight WS+HTTP bridge for TaskManager (upgraded UI)

- start_ws_http_bridge(tm, host='127.0.0.1', ws_port=8765, http_port=8766)
- Serves UI at / which connects via websocket for real-time events.
- HTTP POST /cancel { "task_id": "<id>" } will request cancellation via tm.request_cancel()/tm.cancel_task()
- HTTP POST /enqueue { "prompt": "...", "priority": 50, "metadata": {...} } will enqueue a plan
  and return {"ok": true, "task_id": "<uuid>"}.
"""

import asyncio
import json
import aiohttp
from aiohttp import web
from typing import List, Optional

# Keep a global list of connected websockets
_WS_CLIENTS: List[web.WebSocketResponse] = []

# Helper to send event to all connected clients
async def _broadcast_event(event: dict):
    text = json.dumps(event, default=str)
    dead = []
    for ws in list(_WS_CLIENTS):
        try:
            await ws.send_str(text)
        except Exception:
            dead.append(ws)
    for d in dead:
        try:
            _WS_CLIENTS.remove(d)
        except ValueError:
            pass

def _make_event_listener(loop):
    # returns a function that posts events into the asyncio loop for broadcasting
    def on_event(e):
        # schedule send in loop
        try:
            asyncio.run_coroutine_threadsafe(_broadcast_event(e), loop)
        except Exception:
            pass
    return on_event

async def _ws_handler(request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    _WS_CLIENTS.append(ws)
    # on connect, optionally send a hello event
    await ws.send_str(json.dumps({"type": "bridge_connected"}))

    try:
        async for msg in ws:
            if msg.type == aiohttp.WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                except Exception:
                    data = {"type": "raw", "payload": msg.data}

                # support client requesting cancel via WS message
                if isinstance(data, dict) and data.get("type") == "cancel":
                    task_id = data.get("task_id")
                    if task_id and request.app.get("tm"):
                        ok = False
                        tm = request.app["tm"]
                        try:
                            # prefer a request_cancel method if present
                            if hasattr(tm, "request_cancel"):
                                ok = tm.request_cancel(task_id)
                            else:
                                ok = tm.cancel_task(task_id)
                        except Exception:
                            ok = False
                        await ws.send_str(json.dumps({"type": "cancel_ack", "task_id": task_id, "ok": bool(ok)}))
                else:
                    # echo unknown messages
                    await ws.send_str(json.dumps({"type": "echo", "payload": data}))
            elif msg.type == aiohttp.WSMsgType.ERROR:
                break
    finally:
        try:
            _WS_CLIENTS.remove(ws)
        except ValueError:
            pass
    return ws

# ------------------ Enhanced UI HTML ------------------
_INDEX_HTML = """
<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<title>AOD Task Monitor — UI</title>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<style>
  :root{--bg:#0f1720;--card:#0b1220;--muted:#9fb0c8;--accent:#ef4444;--glass:#11202b}
  body{font-family:Inter,system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial; background:var(--bg); color:#e6eef8; margin:0;padding:16px}
  header{display:flex;align-items:center;gap:12px;justify-content:space-between}
  h1{margin:0;font-size:18px}
  .controls{display:flex;gap:8px;align-items:center}
  button{background:var(--accent);color:white;border:0;padding:8px 12px;border-radius:8px;cursor:pointer;font-weight:600}
  .btn-ghost{background:transparent;border:1px solid #263645;color:var(--muted);padding:8px 10px}
  main{display:grid;grid-template-columns:360px 1fr;gap:12px;margin-top:12px}
  .panel{background:var(--card);border:1px solid #1f2a37;padding:12px;border-radius:10px}
  .task{background:var(--glass);border-radius:8px;padding:10px;margin-bottom:10px;display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
  .meta{font-size:12px;color:var(--muted);margin-top:6px}
  pre{white-space:pre-wrap;margin:0;font-family:monospace;font-size:13px}
  input[type=text]{width:100%;padding:8px;border-radius:8px;border:1px solid #23313e;background:transparent;color:#e6eef8}
  label{font-size:13px;color:var(--muted)}
  .small{font-size:12px;color:var(--muted)}
</style>
</head>
<body>
<header>
  <div>
    <h1>AOD Task Monitor</h1>
    <div class="small">Local bridge — ws / http — use buttons to enqueue or cancel</div>
  </div>
  <div class="controls">
    <button id="enqueue-long">Enqueue LONG_TEST</button>
    <button id="enqueue-slow">Enqueue SLOW_DEMO</button>
    <button id="clear-list" class="btn-ghost">Clear list</button>
  </div>
</header>

<main>
  <div class="panel" style="height:70vh;overflow:auto">
    <div style="margin-bottom:10px">
      <label>Manual prompt</label>
      <input id="manual-prompt" type="text" placeholder="Type prompt (e.g. hello world)"/>
      <div style="display:flex;gap:8px;margin-top:8px">
        <button id="enqueue-manual">Enqueue</button>
        <button id="enqueue-manual-high" class="btn-ghost">Enqueue (high priority)</button>
      </div>
    </div>
    <div id="list"></div>
  </div>

  <div class="panel" style="height:70vh;overflow:auto">
    <h3 style="margin-top:0">Events / Logs</h3>
    <pre id="log" style="height:85%;overflow:auto;background:#071018;padding:10px;border-radius:6px"></pre>
  </div>
</main>

<script>
const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://127.0.0.1:8766/ws`);
const tasks = {}; // id -> DOM elements

function log(msg){
  const el = document.getElementById('log');
  el.innerText = (new Date()).toLocaleTimeString() + "  " + msg + "\\n" + el.innerText;
}

function makeTaskCard(id){
  const container = document.createElement('div');
  container.className = 'task';
  container.id = 'task-'+id;
  container.innerHTML = `
    <div style="flex:1">
      <div><strong id="title-${id}">${id}</strong></div>
      <div class="meta" id="meta-${id}"></div>
      <pre id="body-${id}"></pre>
    </div>
    <div style="min-width:110px;text-align:right">
      <div style="margin-bottom:8px"><button id="btn-${id}">Cancel</button></div>
      <div class="meta" id="state-${id}"></div>
    </div>
  `;
  document.getElementById('list').prepend(container);

  // attach cancel
  container.querySelector(`#btn-${id}`).addEventListener('click', ()=>{
    container.querySelector(`#btn-${id}`).disabled = true;
    ws.send(JSON.stringify({type:'cancel', task_id: id}));
    log('WS cancel sent: '+id);
  });

  return container;
}

function updateFromEvent(event){
  const t = event.type;
  if(t === 'bridge_connected'){
    log('bridge connected');
    return;
  }
  const id = event.task_id || event.taskId || (event.task && event.task.id);
  if(!id) return;
  let card = document.getElementById('task-'+id);
  if(!card) card = makeTaskCard(id);

  const metaEl = document.getElementById('meta-'+id);
  const bodyEl = document.getElementById('body-'+id);
  const stateEl = document.getElementById('state-'+id);

  if(t === 'task_enqueued'){
    metaEl.innerText = `plan_len=${event.plan_len || '?'} ${event.metadata ? JSON.stringify(event.metadata) : ''}`;
    bodyEl.innerText = 'enqueued';
    stateEl.innerText = 'queued';
    log('enqueued '+id);
  } else if(t === 'task_started'){
    bodyEl.innerText = 'started';
    stateEl.innerText = 'running';
    log('started '+id);
  } else if(t === 'task_progress'){
    const r = event.step_result || event.step || event.progress || '';
    try { bodyEl.innerText = JSON.stringify(r, null, 2); } catch(e){ bodyEl.innerText = String(r); }
    stateEl.innerText = `step ${event.step_index || '?'}`
    log('progress '+id+' step '+(event.step_index||'?'));
  } else if(t === 'task_finished'){
    try { bodyEl.innerText = JSON.stringify(event.result, null, 2); } catch(e){ bodyEl.innerText = String(event.result); }
    stateEl.innerText = 'finished';
    const btn = document.getElementById(`btn-${id}`); if(btn) btn.disabled = true;
    log('finished '+id);
  } else if(t === 'task_cancel_requested'){
    stateEl.innerText = 'cancel requested';
    log('cancel requested '+id);
  } else if(t === 'task_cancelled' || t === 'task_cancelled_postrun'){
    stateEl.innerText = 'cancelled';
    const btn = document.getElementById(`btn-${id}`); if(btn) btn.disabled = true;
    log('cancelled '+id);
  } else if(t === 'task_removed_from_queue'){
    stateEl.innerText = 'removed';
    const btn = document.getElementById(`btn-${id}`); if(btn) btn.disabled = true;
    log('removed '+id);
  } else {
    // generic dump
    try { bodyEl.innerText = JSON.stringify(event, null, 2); } catch(e){ bodyEl.innerText = String(event); }
    log('event '+t+' for '+id);
  }
}

ws.addEventListener('open', () => {
  log('WS open');
});

ws.addEventListener('message', (ev) => {
  try {
    const data = JSON.parse(ev.data);
    updateFromEvent(data);
  } catch (e) {
    log('bad msg: '+ev.data);
  }
});

ws.addEventListener('close', () => {
  log('WS closed');
});

// HTTP helper calls
async function postJSON(path, body){
  const res = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
  return await res.json();
}

// UI bindings
document.getElementById('enqueue-long').addEventListener('click', async ()=>{
  const r = await postJSON('/enqueue', {prompt:'LONG_TEST', priority:10, metadata:{demo:true}});
  if(r && r.ok){ log('ENQ-ID '+r.task_id); alert('Enqueued: '+r.task_id); }
  else { alert('enqueue failed: '+JSON.stringify(r)); }
});
document.getElementById('enqueue-slow').addEventListener('click', async ()=>{
  const r = await postJSON('/enqueue', {prompt:'SLOW_DEMO', priority:30, metadata:{demo:true, slow:true}});
  if(r && r.ok){ log('ENQ-ID '+r.task_id); alert('Enqueued: '+r.task_id); }
  else { alert('enqueue failed: '+JSON.stringify(r)); }
});
document.getElementById('enqueue-manual').addEventListener('click', async ()=>{
  const p = document.getElementById('manual-prompt').value.trim() || 'hello';
  const r = await postJSON('/enqueue', {prompt:p, priority:50, metadata:{from_ui:true}});
  if(r && r.ok){ log('ENQ-ID '+r.task_id); alert('Enqueued: '+r.task_id); }
  else { alert('enqueue failed: '+JSON.stringify(r)); }
});
document.getElementById('enqueue-manual-high').addEventListener('click', async ()=>{
  const p = document.getElementById('manual-prompt').value.trim() || 'hello';
  const r = await postJSON('/enqueue', {prompt:p, priority:10, metadata:{from_ui:true, priority:'high'}});
  if(r && r.ok){ log('ENQ-ID '+r.task_id); alert('Enqueued: '+r.task_id); }
  else { alert('enqueue failed: '+JSON.stringify(r)); }
});
document.getElementById('clear-list').addEventListener('click', ()=>{
  document.getElementById('list').innerHTML = '';
});

</script>
</body>
</html>
"""

# ------------------ HTTP handlers ------------------
async def _index(request):
    return web.Response(text=_INDEX_HTML, content_type="text/html")

async def _cancel_http(request):
    """
    HTTP cancel endpoint: POST JSON { "task_id": "<id>" }.
    Returns JSON { ok: true/false }.
    """
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "invalid json"}, status=400)
    task_id = data.get("task_id")
    if not task_id:
        return web.json_response({"ok": False, "error": "task_id required"}, status=400)

    tm = request.app.get("tm")
    if tm is None:
        return web.json_response({"ok": False, "error": "task manager not attached"}, status=500)

    try:
        if hasattr(tm, "request_cancel"):
            ok = tm.request_cancel(task_id)
        else:
            ok = tm.cancel_task(task_id)
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=500)

    return web.json_response({"ok": bool(ok)})

async def _enqueue_http(request):
    """
    HTTP enqueue endpoint: POST JSON { "prompt": "<text>", "priority": 50, "metadata": {...} }
    Returns JSON { ok: true, task_id: "<uuid>" }
    """
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "invalid json"}, status=400)

    prompt = data.get("prompt") or data.get("text")
    if not prompt:
        return web.json_response({"ok": False, "error": "prompt required"}, status=400)

    priority = int(data.get("priority", 50))
    metadata = data.get("metadata") or {}

    tm = request.app.get("tm")
    if tm is None:
        return web.json_response({"ok": False, "error": "task manager not attached"}, status=500)

    try:
        # Wrap prompt into a simple single-step plan for agent_pool compatibility
        plan = [{"type": "prompt", "prompt": prompt}]
        task_id = await tm.enqueue(plan, priority=priority, metadata=metadata)
        return web.json_response({"ok": True, "task_id": task_id})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=500)

# ------------------ Bridge starter ------------------
async def start_ws_http_bridge(tm, host="127.0.0.1", ws_port=8765, http_port=8766):
    """
    Start both a websocket endpoint and a small HTTP server.
    This function returns an aiohttp runner after servers are started.
    """
    loop = asyncio.get_running_loop()
    app = web.Application()
    app["tm"] = tm

    # WS endpoint (path '/ws')
    app.router.add_get('/ws', _ws_handler)
    # Index + cancel + enqueue endpoints
    app.router.add_get('/', _index)
    app.router.add_post('/cancel', _cancel_http)
    app.router.add_post('/enqueue', _enqueue_http)

    runner = web.AppRunner(app)
    await runner.setup()

    site = web.TCPSite(runner, host, http_port)
    await site.start()

    # register event listener so TaskManager events get forwarded
    try:
        # register the event listener that will broadcast task events
        register = None
        try:
            from core.task_manager import register_event_listener
            register = register_event_listener
        except Exception:
            register = None
        if register:
            register(_make_event_listener(loop))
    except Exception:
        pass

    # notify clients that bridge started
    asyncio.create_task(_broadcast_event({"type": "bridge_started", "http_port": http_port}))
    return runner
