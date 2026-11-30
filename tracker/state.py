"""Gom dữ liệu cho dashboard (dùng cho cả server local và bản tĩnh trên GitHub Pages)."""
from . import config, db

MAX_AIRLINE_SERIES = 7  # quá số này thì gộp vào "Hãng khác" (bảng màu có 8 màu)


def build(status=None, public=False):
    cfg = config.load()
    tg = cfg["telegram"]
    token = tg.get("bot_token", "")
    dest = cfg["flights"]["destination"]

    latest = db.query(
        """
        SELECT p.* FROM price_checks p
        JOIN (SELECT origin, destination, flight_date, MAX(id) AS mid FROM price_checks
              GROUP BY origin, destination, flight_date) m ON p.id = m.mid
        ORDER BY p.origin = ?, p.flight_date, p.origin
        """,
        (dest,),
    )
    lows = {
        (r["origin"], r["destination"], r["flight_date"]): r
        for r in db.query(
            "SELECT origin, destination, flight_date, MIN(price) AS low, MAX(price) AS high, COUNT(*) AS n "
            "FROM price_checks WHERE status='ok' GROUP BY origin, destination, flight_date"
        )
    }
    airline_lows = {
        (r["origin"], r["destination"], r["flight_date"], r["airline"]): r["low"]
        for r in db.query(
            "SELECT origin, destination, flight_date, airline, MIN(price) AS low FROM price_offers "
            "GROUP BY origin, destination, flight_date, airline"
        )
    }
    # giá từng hãng ở lượt kiểm tra thành công gần nhất của mỗi ngày bay
    last_ok = db.query(
        "SELECT origin, destination, flight_date, MAX(id) AS cid FROM price_checks WHERE status='ok' "
        "GROUP BY origin, destination, flight_date"
    )
    offers_by_check = {}
    if last_ok:
        ids = [r["cid"] for r in last_ok]
        rows = db.query(
            f"SELECT * FROM price_offers WHERE check_id IN ({','.join('?' * len(ids))}) ORDER BY price",
            tuple(ids),
        )
        for r in rows:
            r["low"] = airline_lows.get((r["origin"], r["destination"], r["flight_date"], r["airline"]))
            offers_by_check.setdefault((r["origin"], r["destination"], r["flight_date"]), []).append(r)

    for r in latest:
        k = (r["origin"], r["destination"], r["flight_date"])
        s = lows.get(k, {})
        r["low"], r["high"], r["n_ok"] = s.get("low"), s.get("high"), s.get("n", 0)
        r["offers"] = offers_by_check.get(k, [])

    # chuỗi thời gian theo tuyến: giá rẻ nhất (gộp các ngày bay) mỗi lượt kiểm tra (theo giờ)
    history = db.query(
        "SELECT origin, destination, substr(checked_at,1,13) AS t, MIN(price) AS price "
        "FROM price_checks WHERE status='ok' GROUP BY origin, destination, t ORDER BY t"
    )

    # chuỗi thời gian theo hãng, cho từng tuyến
    raw = db.query(
        "SELECT origin, destination, airline, substr(checked_at,1,13) AS t, MIN(price) AS price "
        "FROM price_offers GROUP BY origin, destination, airline, t ORDER BY t"
    )
    airline_history = {}
    for r in raw:
        airline_history.setdefault(f"{r['origin']}-{r['destination']}", []).append(r)
    airline_colors, hidden = {}, {}
    for key, rows in airline_history.items():
        best = {}
        for r in rows:
            best[r["airline"]] = min(best.get(r["airline"], r["price"]), r["price"])
        cheapest = min(best.values())
        # hãng đắt gấp > 2,5 lần chuyến rẻ nhất: bỏ khỏi biểu đồ để không ép dẹt các đường khác
        reasonable = [a for a in sorted(best, key=best.get) if best[a] <= cheapest * 2.5]
        hidden[key] = len(best) - len(reasonable)
        keep = set(reasonable[:MAX_AIRLINE_SERIES])
        folded_names = set(reasonable) - keep
        folded = {}
        for r in rows:
            if r["airline"] in folded_names:
                folded[r["t"]] = min(folded.get(r["t"], r["price"]), r["price"])
        rows = [r for r in rows if r["airline"] in keep] + [
            {"origin": key.split("-")[0], "destination": key.split("-")[1], "airline": "Hãng khác",
             "t": t, "price": p} for t, p in folded.items()]
        airline_history[key] = sorted(rows, key=lambda r: r["t"])
        # màu cố định theo tên hãng trong từng tuyến (không đổi khi giá thay đổi thứ hạng)
        airline_colors[key] = {a: i for i, a in enumerate(sorted(keep))}

    return {
        "mode": "static" if public else "local",
        "config": {
            "flights": cfg["flights"],
            "telegram": {"configured": bool(token and tg.get("chat_id")),
                         "token_hint": "" if public else ((token[:6] + "…" + token[-4:]) if len(token) > 12 else ""),
                         "chat_id": "" if public else tg.get("chat_id", "")},
            "news": {"check_every_hours": cfg["news"]["check_every_hours"]},
        },
        "latest": latest,
        "history": history,
        "airline_history": airline_history,
        "airline_colors": airline_colors,
        "airline_hidden": hidden,
        "news": db.query("SELECT * FROM news ORDER BY published DESC, first_seen DESC LIMIT 60"),
        "alerts": db.query("SELECT * FROM alerts ORDER BY id DESC LIMIT 30"),
        "status": status or {},
        "meta": {"last_flight_check": db.get_meta("last_flight_check"),
                 "last_news_check": db.get_meta("last_news_check"),
                 "now": db.now()},
    }
