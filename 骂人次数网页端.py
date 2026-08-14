import json
import mimetypes
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


BASE_DIR = Path(__file__).resolve().parent
STATE_PATH = BASE_DIR / "curse_counter_state.json"
BACKGROUND_PATH = BASE_DIR / "assets" / "background.png"
HOST = "0.0.0.0"
PORT = 8765
NAMES = ("CZX", "MPY", "CZM")
COLORS = {
    "CZX": "#2563eb",
    "MPY": "#db2777",
    "CZM": "#16a34a",
}
state_lock = threading.Lock()


def default_state():
    return {name: 0 for name in NAMES}


def load_state():
    if not STATE_PATH.exists():
        return default_state()
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        return {name: int(data.get(name, 0)) for name in NAMES}
    except Exception:
        return default_state()


def save_state(state):
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def get_lan_ip():
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return "127.0.0.1"


HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>骂人次数对比</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: "SimSun", "宋体", serif;
      color: #17324d;
      background:
        linear-gradient(120deg, rgba(115,198,232,.26), rgba(246,193,224,.22)),
        url("/background.png") center / cover fixed;
    }
    .page {
      min-height: 100vh;
      padding: 28px 18px;
      display: flex;
      align-items: center;
      justify-content: center;
    }
    .panel {
      width: min(920px, 100%);
      padding: 26px;
      border-radius: 18px;
      background: rgba(255,255,255,.20);
      backdrop-filter: blur(8px);
      box-shadow: 0 16px 40px rgba(20, 54, 89, .18);
    }
    h1 {
      margin: 0;
      text-align: center;
      font-size: 34px;
      letter-spacing: 2px;
    }
    .sub {
      margin: 10px 0 28px;
      text-align: center;
      color: rgba(23,50,77,.78);
    }
    .row {
      display: grid;
      grid-template-columns: 72px 1fr 76px 100px;
      gap: 12px;
      align-items: center;
      margin: 18px 0;
    }
    .name {
      font-size: 22px;
      font-weight: 700;
    }
    .bar {
      height: 32px;
      border-radius: 999px;
      overflow: hidden;
      background: rgba(255,255,255,.46);
      box-shadow: inset 0 0 0 1px rgba(255,255,255,.42);
    }
    .fill {
      height: 100%;
      width: 0%;
      border-radius: 999px;
      transition: width .25s ease;
    }
    .value {
      text-align: right;
      font-size: 19px;
      font-weight: 700;
    }
    button {
      border: 0;
      border-radius: 10px;
      padding: 10px 14px;
      color: #17324d;
      background: rgba(255,255,255,.72);
      font-size: 16px;
      cursor: pointer;
      font-family: inherit;
    }
    button:hover { background: rgba(255,255,255,.92); }
    .actions {
      display: flex;
      justify-content: center;
      gap: 12px;
      margin-top: 26px;
    }
    .reset {
      color: white;
      background: rgba(219,39,119,.72);
    }
    .reset:hover { background: rgba(219,39,119,.92); }
    @media (max-width: 640px) {
      .panel { padding: 20px 14px; }
      h1 { font-size: 28px; }
      .row {
        grid-template-columns: 58px 1fr 58px;
      }
      .row button {
        grid-column: 1 / -1;
      }
    }
  </style>
</head>
<body>
  <div class="page">
    <main class="panel">
      <h1>骂人次数对比</h1>
      <div class="sub">三个人打开同一个网址，点击后会同步更新；次数无上限，进度条按当前最高次数自动缩放</div>
      <section id="list"></section>
      <div class="actions">
        <button onclick="refresh()">刷新</button>
        <button class="reset" onclick="resetAll()">全部清零</button>
      </div>
    </main>
  </div>
  <script>
    const names = ["CZX", "MPY", "CZM"];
    const colors = { CZX: "#2563eb", MPY: "#db2777", CZM: "#16a34a" };
    let current = {};

    function render(data) {
      current = data;
      // 次数无上限：不设置最大次数，只用当前最高值作为进度条比例尺。
      const maxValue = Math.max(1, ...names.map(n => data[n] || 0));
      const list = document.getElementById("list");
      list.innerHTML = "";
      for (const name of names) {
        const value = data[name] || 0;
        const percent = Math.min(100, value / maxValue * 100);
        const row = document.createElement("div");
        row.className = "row";
        row.innerHTML = `
          <div class="name" style="color:${colors[name]}">${name}</div>
          <div class="bar"><div class="fill" style="width:${percent}%;background:${colors[name]}"></div></div>
          <div class="value" style="color:${colors[name]}">${value} 次</div>
          <button onclick="addOne('${name}')">${name} +1</button>
        `;
        list.appendChild(row);
      }
    }

    async function refresh() {
      const res = await fetch("/api/state", { cache: "no-store" });
      render(await res.json());
    }

    async function addOne(name) {
      const res = await fetch("/api/add?name=" + encodeURIComponent(name), { method: "POST" });
      render(await res.json());
    }

    async function resetAll() {
      if (!confirm("确定全部清零吗？")) return;
      const res = await fetch("/api/reset", { method: "POST" });
      render(await res.json());
    }

    refresh();
    setInterval(refresh, 800);
  </script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def send_json(self, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            body = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/state":
            with state_lock:
                self.send_json(load_state())
            return
        if path == "/background.png" and BACKGROUND_PATH.exists():
            data = BACKGROUND_PATH.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(str(BACKGROUND_PATH))[0] or "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_error(404)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/add":
            name = parse_qs(parsed.query).get("name", [""])[0]
            with state_lock:
                state = load_state()
                if name in state:
                    state[name] += 1
                    save_state(state)
                self.send_json(state)
            return
        if parsed.path == "/api/reset":
            with state_lock:
                state = default_state()
                save_state(state)
                self.send_json(state)
            return
        self.send_error(404)

    def log_message(self, fmt, *args):
        return


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    lan_ip = get_lan_ip()
    local_url = f"http://127.0.0.1:{PORT}"
    lan_url = f"http://{lan_ip}:{PORT}"
    print("骂人次数对比网页端已启动")
    print(f"本机访问：{local_url}")
    print(f"同一WiFi/局域网访问：{lan_url}")
    print("按 Ctrl+C 关闭")
    try:
        webbrowser.open(local_url)
    except Exception:
        pass
    server.serve_forever()


if __name__ == "__main__":
    main()
