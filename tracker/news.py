"""Theo dõi tin tức lễ hội thả đèn Yi Peng (Chiang Mai) qua Google News RSS."""
import hashlib
import html
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from . import config, db, telegram

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LanternTracker/1.0"


def _fetch(q):
    params = urllib.parse.urlencode({"q": q["q"], "hl": q["hl"], "gl": q["gl"], "ceid": q["ceid"]})
    req = urllib.request.Request(f"https://news.google.com/rss/search?{params}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        src = it.find("source")
        source = src.text.strip() if src is not None and src.text else ""
        pub = it.findtext("pubDate") or ""
        try:
            pub_iso = parsedate_to_datetime(pub).isoformat(timespec="seconds")
        except Exception:  # noqa: BLE001
            pub_iso = ""
        # Google News nối " - Tên báo" vào cuối tiêu đề
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3]
        items.append({"title": title, "link": link, "source": source, "published": pub_iso})
    return items


def _key(title):
    return hashlib.sha1(title.lower().strip().encode()).hexdigest()


def _groups(cfg):
    """Mỗi nhóm là một danh sách từ khoá; tin phải khớp ÍT NHẤT MỘT từ trong MỖI nhóm."""
    groups = cfg.get("match_groups") or [cfg.get("keywords", [])]
    return [[k.lower() for k in g] for g in groups if g]


def matches(title, groups):
    t = title.lower()
    return all(any(k in t for k in g) for g in groups)


def purge_unmatched(groups):
    """Xoá các tin đã lưu không còn khớp bộ lọc hiện tại (ví dụ sau khi siết bộ lọc)."""
    gone = [r["id"] for r in db.query("SELECT id, title FROM news") if not matches(r["title"], groups)]
    for i in gone:
        db.execute("DELETE FROM news WHERE id=?", (i,))
    return len(gone)


def check_all():
    cfg = config.load()["news"]
    groups = _groups(cfg)
    important = [k.lower() for k in cfg["important_keywords"]]
    purged = purge_unmatched(groups)
    first_run = db.get_meta("news_baseline_done") is None
    new_items, errors = [], []

    for q in cfg["queries"]:
        try:
            items = _fetch(q)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{q['q']}: {e}")
            continue
        for it in items:
            t = it["title"].lower()
            if not matches(it["title"], groups):
                continue
            key = _key(it["title"])
            if db.query("SELECT 1 FROM news WHERE id=?", (key,)):
                continue
            imp = 1 if any(k in t for k in important) else 0
            db.execute(
                "INSERT INTO news(id, title, link, source, published, first_seen, important, notified)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (key, it["title"], it["link"], it["source"], it["published"], db.now(), imp,
                 1 if first_run else 0),
            )
            if not first_run:
                new_items.append({**it, "important": imp, "id": key})

    if first_run:
        # Lần đầu: chỉ ghi nhận tin cũ, không gửi hàng loạt
        db.set_meta("news_baseline_done", db.now())
        n = db.query("SELECT COUNT(*) AS n FROM news")[0]["n"]
        telegram.send(
            f"🏮 <b>Bắt đầu theo dõi tin lễ hội thả đèn Chiang Mai 2027</b>\n"
            f"Đã ghi nhận {n} bài cũ. Từ giờ bạn sẽ nhận tin mới ngay khi có.",
            "news",
        )
    elif new_items:
        new_items.sort(key=lambda x: (-x["important"], x["published"]), reverse=False)
        for chunk_start in range(0, len(new_items), 8):
            chunk = new_items[chunk_start:chunk_start + 8]
            lines = ["🏮 <b>Tin mới về lễ hội thả đèn Chiang Mai</b>"]
            for it in chunk:
                star = "❗ " if it["important"] else "• "
                src = f" <i>({html.escape(it['source'])})</i>" if it["source"] else ""
                lines.append(f"{star}<a href=\"{html.escape(it['link'])}\">{html.escape(it['title'])}</a>{src}")
            telegram.send("\n".join(lines), "news")
        for it in new_items:
            db.execute("UPDATE news SET notified=1 WHERE id=?", (it["id"],))

    db.set_meta("last_news_check", db.now())
    return {"new": len(new_items), "baseline": first_run, "purged": purged, "errors": errors}
