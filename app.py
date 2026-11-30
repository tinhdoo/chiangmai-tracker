"""Chiang Mai Lantern Tracker — server web + bộ lập lịch kiểm tra tự động.

Chạy:  .venv\\Scripts\\python app.py   rồi mở http://127.0.0.1:8787
"""
import json
import re
import threading
import time
import traceback
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tracker import config, db, flights, news, state, telegram

STATIC = Path(__file__).resolve().parent / "static"
IATA_RE = re.compile(r"^[A-Z]{3}$")

status = {"flights": {"running": False, "progress": "", "last_result": None},
          "news": {"running": False, "progress": "", "last_result": None}}
_job_lock = {"flights": threading.Lock(), "news": threading.Lock()}


def run_job(name):
    lock = _job_lock[name]
    if not lock.acquire(blocking=False):
        return False

    def work():
        st = status[name]
        st["running"] = True
        try:
            if name == "flights":
                st["last_result"] = flights.check_all(progress=lambda p: st.update(progress=p))
            else:
                st["last_result"] = news.check_all()
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            st["last_result"] = {"error": str(e)}
        finally:
            st["running"] = False
            st["progress"] = ""
            lock.release()

    threading.Thread(target=work, daemon=True).start()
    return True


def _next_due(meta_key, hours):
    last = db.get_meta(meta_key)
    if not last:
        return datetime.min
    return datetime.fromisoformat(last) + timedelta(hours=hours)


def scheduler():
    time.sleep(5)
    while True:
        cfg = config.load()
        if datetime.now() >= _next_due("last_news_check", cfg["news"]["check_every_hours"]):
            run_job("news")
        if datetime.now() >= _next_due("last_flight_check", cfg["flights"]["check_every_hours"]):
            run_job("flights")
        time.sleep(60)


# ---------------- API ----------------

def build_state():
    return state.build(status=status)


def update_config(body):
    cfg = config.load()
    f = cfg["flights"]
    fb = body.get("flights", {})
    if "origins" in fb:
        origins = [o.strip().upper() for o in fb["origins"] if o.strip()]
        if not origins or not all(IATA_RE.match(o) for o in origins):
            raise ValueError("Mã sân bay phải gồm 3 chữ cái, ví dụ HAN")
        f["origins"] = origins
    for k in ("outbound_dates", "return_dates"):
        if k in fb:
            dates = set()
            for d in (x.strip() for x in fb[k] if x.strip()):
                m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", d)  # chấp nhận dd/mm/yyyy
                if m:
                    d = f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
                try:
                    datetime.strptime(d, "%Y-%m-%d")
                except ValueError:
                    raise ValueError(f"Ngày không hợp lệ: {d} (dùng dd/mm/yyyy)") from None
                dates.add(d)
            dates = sorted(dates)
            f[k] = dates
    for k in ("target_price_vnd", "min_drop_percent", "check_every_hours", "adults"):
        if k in fb and fb[k] not in (None, ""):
            f[k] = max(1, int(fb[k])) if k in ("check_every_hours", "adults") else max(0, int(fb[k]))
    if "max_stops" in fb:
        f["max_stops"] = None if fb["max_stops"] in (None, "", "any") else int(fb["max_stops"])

    tb = body.get("telegram", {})
    if tb.get("bot_token"):
        cfg["telegram"]["bot_token"] = tb["bot_token"].strip()
    if "chat_id" in tb and tb["chat_id"] is not None:
        cfg["telegram"]["chat_id"] = str(tb["chat_id"]).strip()
    config.save(cfg)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            data = (STATIC / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif self.path == "/api/state":
            self._json(build_state())
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        # chỉ chấp nhận yêu cầu từ chính trang dashboard (chống CSRF từ trang web khác)
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        if origin and not origin.endswith("://" + host):
            return self._json({"error": "forbidden"}, 403)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            body = {}
        try:
            if self.path == "/api/check/flights":
                return self._json({"started": run_job("flights")})
            if self.path == "/api/check/news":
                return self._json({"started": run_job("news")})
            if self.path == "/api/config":
                update_config(body)
                return self._json({"ok": True})
            if self.path == "/api/telegram/find-chat":
                token = (body.get("bot_token") or config.load()["telegram"]["bot_token"]).strip()
                if not token:
                    return self._json({"error": "Chưa nhập Bot token"}, 400)
                chat_id, name = telegram.find_chat_id(token)
                if not chat_id:
                    return self._json({"error": "Chưa thấy tin nhắn nào. Hãy mở bot trên Telegram, bấm Start "
                                                "(hoặc gửi 1 tin bất kỳ) rồi thử lại."}, 400)
                cfg = config.load()
                cfg["telegram"].update(bot_token=token, chat_id=chat_id)
                config.save(cfg)
                return self._json({"ok": True, "chat_id": chat_id, "name": name})
            if self.path == "/api/telegram/test":
                ok = telegram.send("✅ Kết nối thành công! Bạn sẽ nhận thông báo giá vé và tin lễ hội "
                                   "thả đèn Chiang Mai tại đây.", "test")
                return self._json({"ok": ok} if ok else {"error": "Gửi thất bại — kiểm tra token / chat id"},
                                  200 if ok else 400)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return self._json({"error": str(e)}, 500)
        self._json({"error": "not found"}, 404)


def main():
    import sys
    for s in (sys.stdout, sys.stderr):
        if s is not None and hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    db.init()
    cfg = config.load()
    host, port = cfg["server"]["host"], cfg["server"]["port"]
    threading.Thread(target=scheduler, daemon=True).start()
    srv = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{port}"
    print(f"🏮 Chiang Mai Lantern Tracker đang chạy tại {url}  (Ctrl+C để dừng)")
    import sys
    if "--no-browser" not in sys.argv:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
