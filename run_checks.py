"""Chạy một lượt kiểm tra (dùng cho GitHub Actions) rồi xuất dashboard tĩnh ra thư mục site/.

    python run_checks.py            # chỉ kiểm tra phần nào đã tới hạn
    FORCE_FLIGHTS=true python run_checks.py   # kiểm tra giá vé ngay
"""
import json
import os
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

from tracker import config, db, flights, news, state

ROOT = Path(__file__).resolve().parent
SLACK = timedelta(minutes=40)  # lịch cron của GitHub hay chạy trễ vài chục phút


def due(meta_key, hours):
    last = db.get_meta(meta_key)
    return not last or datetime.now() + SLACK >= datetime.fromisoformat(last) + timedelta(hours=hours)


def build_site():
    site = ROOT / "site"
    site.mkdir(exist_ok=True)
    shutil.copy(ROOT / "static" / "index.html", site / "index.html")
    data = state.build(public=True)
    data["repo"] = os.environ.get("GITHUB_REPOSITORY", "")
    (site / "state.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"Đã xuất dashboard: {site}")


def main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    db.init()
    cfg = config.load()
    force = os.environ.get("FORCE_FLIGHTS", "").lower() == "true"

    if force or due("last_news_check", cfg["news"]["check_every_hours"]):
        print("Tin tức:", news.check_all())
    else:
        print("Tin tức: chưa tới hạn")

    if force or due("last_flight_check", cfg["flights"]["check_every_hours"]):
        print("Giá vé:", flights.check_all(progress=lambda p: print("  ", p, flush=True)))
    else:
        print("Giá vé: chưa tới hạn")

    build_site()


if __name__ == "__main__":
    main()
