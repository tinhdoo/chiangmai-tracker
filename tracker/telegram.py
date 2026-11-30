"""Gửi thông báo qua Telegram Bot API (chỉ dùng thư viện chuẩn)."""
import json
import urllib.parse
import urllib.request

from . import config, db


def _api(token, method, params=None):
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params or {}).encode()
    with urllib.request.urlopen(url, data=data, timeout=20) as r:
        return json.loads(r.read().decode())


def send(text, kind="info"):
    """Gửi tin nhắn; luôn ghi vào bảng alerts để hiện trên dashboard."""
    tg = config.load()["telegram"]
    sent = 0
    if tg.get("bot_token") and tg.get("chat_id"):
        try:
            res = _api(tg["bot_token"], "sendMessage", {
                "chat_id": tg["chat_id"],
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": "false",
            })
            sent = 1 if res.get("ok") else 0
        except Exception as e:  # noqa: BLE001
            print(f"[telegram] lỗi gửi: {e}")
    db.execute(
        "INSERT INTO alerts(created_at, kind, message, sent) VALUES(?,?,?,?)",
        (db.now(), kind, text, sent),
    )
    return bool(sent)


def find_chat_id(token):
    """Lấy chat_id từ tin nhắn gần nhất người dùng gửi cho bot."""
    res = _api(token, "getUpdates")
    for upd in reversed(res.get("result", [])):
        msg = upd.get("message") or upd.get("channel_post") or {}
        chat = msg.get("chat")
        if chat:
            name = chat.get("first_name") or chat.get("title") or chat.get("username") or ""
            return str(chat["id"]), name
    return None, None
