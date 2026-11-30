"""Đọc / ghi config.json (tạo mặc định ở lần chạy đầu)."""
import json
import os
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
# Token Telegram để riêng (không đưa lên GitHub). Trên GitHub Actions dùng biến môi trường / Secrets.
SECRETS_PATH = ROOT / "secrets.json"
_lock = threading.Lock()

DEFAULT = {
    "telegram": {"bot_token": "", "chat_id": ""},
    "flights": {
        "origins": ["HAN", "DAD"],
        "destination": "CNX",
        # Yi Peng 2027 dự kiến khoảng 13–14/11/2027 (chưa có lịch chính thức).
        "outbound_dates": ["2027-11-11", "2027-11-12", "2027-11-13"],
        "return_dates": ["2027-11-15", "2027-11-16", "2027-11-17"],
        "adults": 1,
        "max_stops": None,          # None = không giới hạn, 0 = bay thẳng
        "target_price_vnd": 5000000,  # báo khi giá một chiều <= mức này
        "min_drop_percent": 3,      # chỉ báo giảm giá khi giảm >= x% so với mức thấp nhất trước đó
        "check_every_hours": 6,
    },
    "news": {
        "queries": [
            {
                "q": "\"Yi Peng\" OR \"Yee Peng\" 2027",
                "hl": "en-US",
                "gl": "US",
                "ceid": "US:en"
            },
            {
                "q": "Chiang Mai lantern festival 2027",
                "hl": "en-US",
                "gl": "US",
                "ceid": "US:en"
            },
            {
                "q": "Chiang Mai 2027 Yi Peng",
                "hl": "en-TH",
                "gl": "TH",
                "ceid": "TH:en"
            },
            {
                "q": "lễ hội thả đèn Chiang Mai 2027",
                "hl": "vi",
                "gl": "VN",
                "ceid": "VN:vi"
            },
            {
                "q": "ยี่เป็ง เชียงใหม่ 2570",
                "hl": "th",
                "gl": "TH",
                "ceid": "TH:th"
            },
            {
                "q": "ยี่เป็ง 2027",
                "hl": "th",
                "gl": "TH",
                "ceid": "TH:th"
            }
        ],
        "match_groups": [
            [
                "chiang mai",
                "chiangmai",
                "เชียงใหม่",
                "yi peng",
                "yee peng",
                "yipeng",
                "ยี่เป็ง"
            ],
            [
                "2027",
                "2570"
            ],
            [
                "yi peng",
                "yee peng",
                "yipeng",
                "lantern",
                "đèn trời",
                "thả đèn",
                "đèn lồng",
                "loy krathong",
                "ยี่เป็ง",
                "โคมลอย",
                "ลอยกระทง"
            ]
        ],
        "important_keywords": [
            "ticket",
            "date",
            "schedule",
            "announce",
            "official",
            "cancel",
            "ban",
            "lịch",
            "vé",
            "ngày",
            "chính thức",
            "huỷ",
            "hủy",
            "cấm",
            "บัตร",
            "กำหนดการ",
            "ยกเลิก",
            "ห้าม"
        ],
        "check_every_hours": 3
    },
    "server": {"host": "127.0.0.1", "port": 8787},
}


def _merge(base, override):
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            out[k] = _merge(base[k], v)
        else:
            out[k] = v
    return out


def _secrets():
    tg = {"bot_token": "", "chat_id": ""}
    if SECRETS_PATH.exists():
        tg.update(json.loads(SECRETS_PATH.read_text(encoding="utf-8")).get("telegram", {}))
    if os.environ.get("TELEGRAM_BOT_TOKEN"):
        tg["bot_token"] = os.environ["TELEGRAM_BOT_TOKEN"].strip()
    if os.environ.get("TELEGRAM_CHAT_ID"):
        tg["chat_id"] = os.environ["TELEGRAM_CHAT_ID"].strip()
    return tg


def load():
    with _lock:
        if not CONFIG_PATH.exists():
            public = {k: v for k, v in DEFAULT.items() if k != "telegram"}
            CONFIG_PATH.write_text(json.dumps(public, ensure_ascii=False, indent=2), encoding="utf-8")
            data = {}
        else:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        cfg = _merge(DEFAULT, data)
        old_tg = data.get("telegram") or {}
        cfg["telegram"] = _secrets()
        # tương thích bản cũ: token từng nằm trong config.json -> chuyển sang secrets.json
        if old_tg.get("bot_token") and not cfg["telegram"]["bot_token"]:
            cfg["telegram"] = {"bot_token": old_tg["bot_token"], "chat_id": old_tg.get("chat_id", "")}
        return cfg


def save(cfg):
    with _lock:
        public = {k: v for k, v in cfg.items() if k != "telegram"}
        CONFIG_PATH.write_text(json.dumps(public, ensure_ascii=False, indent=2), encoding="utf-8")
        tg = cfg.get("telegram") or {}
        if tg.get("bot_token") and not os.environ.get("TELEGRAM_BOT_TOKEN"):
            SECRETS_PATH.write_text(json.dumps({"telegram": tg}, ensure_ascii=False, indent=2), encoding="utf-8")
