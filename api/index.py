import os
import json
from datetime import datetime, timezone, timedelta
import requests
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)

API_SECRET = os.environ.get("API_SECRET", "minha_chave_123")
REDIS_URL = os.environ.get("UPSTASH_REDIS_REST_URL", "").rstrip("/")
REDIS_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "")
REDIS_KEY = "sl_avatar_monitor_state"

BR_TZ = timezone(timedelta(hours=-3))
MEMORY_STATE = {
    "last_sync": "Aguardando primeiro envio do SL...",
    "avatars": {}
}


def load_state():
    if REDIS_URL and REDIS_TOKEN:
        try:
            r = requests.get(
                f"{REDIS_URL}/get/{REDIS_KEY}",
                headers={"Authorization": f"Bearer {REDIS_TOKEN}"},
                timeout=8
            )
            if r.status_code == 200:
                raw = r.json().get("result")
                if raw:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict) and "avatars" in parsed:
                        return parsed
        except Exception:
            pass
    return MEMORY_STATE


def save_state(state):
    MEMORY_STATE["last_sync"] = state.get("last_sync", MEMORY_STATE["last_sync"])
    MEMORY_STATE["avatars"] = state.get("avatars", {})

    if REDIS_URL and REDIS_TOKEN:
        try:
            requests.post(
                f"{REDIS_URL}/set/{REDIS_KEY}",
                headers={"Authorization": f"Bearer {REDIS_TOKEN}"},
                json=json.dumps(state, ensure_ascii=False),
                timeout=8
            )
        except Exception:
            pass


HTML_PAGE = """
<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Monitor SL - Status Automático (Vercel)</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 20px; }
  .container { max-width: 1000px; margin: 0 auto; }
  .header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 20px; }
  h1 { margin: 0; font-size: 1.4rem; }
  .sync-info { font-size: 0.85rem; color: #94a3b8; }
  .cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 20px; }
  .card { background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 14px; cursor: pointer; }
  .card.active { border-color: #38bdf8; }
  .card h2 { margin: 0; font-size: 1.8rem; }
  .card span { font-size: 0.8rem; color: #94a3b8; text-transform: uppercase; }
  .online-num { color: #4ade80; }
  .offline-num { color: #f87171; }
  input { width: 100%; box-sizing: border-box; padding: 10px 14px; border-radius: 8px; border: 1px solid #334155; background: #1e293b; color: #fff; margin-bottom: 16px; font-size: 0.95rem; }
  table { width: 100%; border-collapse: collapse; background: #1e293b; border-radius: 10px; overflow: hidden; }
  th, td { padding: 12px 14px; text-align: left; border-bottom: 1px solid #334155; font-size: 0.9rem; }
  th { background: #0f172a; color: #94a3b8; font-size: 0.78rem; text-transform: uppercase; }
  .badge { padding: 4px 10px; border-radius: 999px; font-weight: 600; font-size: 0.78rem; display: inline-block; }
  .on { background: rgba(74, 222, 128, 0.15); color: #4ade80; border: 1px solid rgba(74, 222, 128, 0.4); }
  .off { background: rgba(248, 113, 113, 0.15); color: #f87171; border: 1px solid rgba(248, 113, 113, 0.3); }
  .uuid { font-family: monospace; color: #94a3b8; font-size: 0.8rem; }
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <h1>Monitor Automático de Avatares (Second Life)</h1>
    <div class="sync-info" id="syncInfo">Carregando...</div>
  </div>

  <div class="cards">
    <div class="card active" onclick="setFilter('all')" id="card-all">
      <span>Total Monitorado</span>
      <h2 id="countAll">0</h2>
    </div>
    <div class="card" onclick="setFilter('online')" id="card-online">
      <span>Online Agora</span>
      <h2 class="online-num" id="countOn">0</h2>
    </div>
    <div class="card" onclick="setFilter('offline')" id="card-offline">
      <span>Offline</span>
      <h2 class="offline-num" id="countOff">0</h2>
    </div>
  </div>

  <input type="text" id="search" placeholder="Filtrar por nome ou UUID..." oninput="render()">

  <table>
    <thead>
      <tr>
        <th>Status</th>
        <th>Avatar</th>
        <th>UUID</th>
        <th>Última Checagem</th>
      </tr>
    </thead>
    <tbody id="tbody"></tbody>
  </table>
</div>

<script>
let allData = [];
let filter = 'all';

function setFilter(f) {
  filter = f;
  document.querySelectorAll('.card').forEach(c => c.classList.remove('active'));
  document.getElementById('card-' + f).classList.add('active');
  render();
}

async function fetchStatus() {
  try {
    const res = await fetch('/api/status');
    const json = await res.json();
    allData = json.avatars || [];
    document.getElementById('syncInfo').textContent = 'Último sync SL: ' + (json.last_sync || '-');
    render();
  } catch (e) {
    console.error(e);
  }
}

function render() {
  const q = document.getElementById('search').value.toLowerCase();
  const onCount = allData.filter(a => a.online === 1).length;
  const offCount = allData.filter(a => a.online === 0).length;

  document.getElementById('countAll').textContent = allData.length;
  document.getElementById('countOn').textContent = onCount;
  document.getElementById('countOff').textContent = offCount;

  const sorted = [...allData].sort((a, b) => b.online - a.online || a.name.localeCompare(b.name));

  const filtered = sorted.filter(a => {
    if (filter === 'online' && a.online !== 1) return false;
    if (filter === 'offline' && a.online !== 0) return false;
    if (q && !a.name.toLowerCase().includes(q) && !a.uuid.toLowerCase().includes(q)) return false;
    return true;
  });

  const tbody = document.getElementById('tbody');
  tbody.innerHTML = filtered.map(a => `
    <tr>
      <td><span class="badge ${a.online ? 'on' : 'off'}">${a.online ? 'ONLINE' : 'OFFLINE'}</span></td>
      <td><strong>${a.name}</strong></td>
      <td class="uuid">${a.uuid}</td>
      <td style="color:#94a3b8;font-size:0.82rem;">${a.checked_at}</td>
    </tr>
  `).join('');
}

fetchStatus();
setInterval(fetchStatus, 5000);
</script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML_PAGE)


@app.route("/api/uuids", methods=["GET"])
def get_uuids():
    if request.args.get("secret") != API_SECRET:
        return jsonify({"error": "unauthorized"}), 401

    state = load_state()
    avatars = state.get("avatars", {})
    lines = []
    for item in avatars.values():
        u = item.get("uuid", "")
        if u and u != "00000000-0000-0000-0000-000000000000":
            lines.append(f"{item['name']}={u}")
    return "\n".join(lines), 200, {"Content-Type": "text/plain; charset=utf-8"}


@app.route("/api/sl-sync", methods=["POST"])
def sl_sync():
    data = request.get_json(silent=True) or {}
    if data.get("secret") != API_SECRET:
        return jsonify({"error": "unauthorized"}), 401

    state = load_state()
    avatars = state.get("avatars", {})

    now_br = datetime.now(BR_TZ).strftime("%d/%m/%Y %H:%M:%S")
    last_sync = data.get("updated_at") or now_br

    for item in data.get("avatars", []):
        name = item.get("name", "").strip()
        if not name:
            continue
        key_id = name.lower()
        prev = avatars.get(key_id, {})
        uuid_val = item.get("uuid") or prev.get("uuid", "")

        avatars[key_id] = {
            "name": name,
            "uuid": uuid_val,
            "online": int(item.get("online", 0)),
            "checked_at": now_br
        }

    new_state = {
        "last_sync": last_sync,
        "avatars": avatars
    }
    save_state(new_state)
    return jsonify({"ok": True, "total": len(avatars)})


@app.route("/api/status", methods=["GET"])
def get_status():
    state = load_state()
    avatars = list(state.get("avatars", {}).values())
    return jsonify({
        "last_sync": state.get("last_sync", "Aguardando primeiro envio do SL..."),
        "avatars": avatars
    })
