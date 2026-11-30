"""Lấy giá vé rẻ nhất từ Google Flights (qua thư viện fast-flights) và phát hiện giảm giá."""
import random
import time
from datetime import date

from fast_flights import FlightQuery, Passengers, create_query

from . import config, db, gflights, telegram

AIRPORT_NAMES = {"HAN": "Hà Nội", "DAD": "Đà Nẵng", "SGN": "TP.HCM", "CNX": "Chiang Mai"}


def fmt_vnd(v):
    return f"{v:,.0f}".replace(",", ".") + "₫"


def fmt_date(d):
    y, m, dd = d.split("-")
    return f"{dd}/{m}/{y}"


def route_name(o, d):
    return f"{AIRPORT_NAMES.get(o, o)} ({o}) → {AIRPORT_NAMES.get(d, d)} ({d})"


def fetch_offers(origin, dest, flight_date, adults=1, max_stops=None):
    """Tìm chuyến; trả về giá rẻ nhất tổng thể + giá rẻ nhất của từng hãng."""
    q = create_query(
        flights=[FlightQuery(date=flight_date, from_airport=origin, to_airport=dest)],
        seat="economy",
        trip="one-way",
        passengers=Passengers(adults=adults),
        language="en",
        currency="VND",
        max_stops=max_stops,
    )
    url = q.url()
    for attempt in range(2):
        try:
            results = gflights.search(q)
            break
        except gflights.NotFound:
            return {"status": "not_found", "url": url}
        except Exception as e:  # noqa: BLE001
            if attempt == 0:
                time.sleep(random.uniform(5, 10))
                continue
            return {"status": "error", "error": f"{type(e).__name__}: {e}"[:300], "url": url}

    per_airline = {}
    for r in results:
        key = " + ".join(r["airlines"]) or "Không rõ"
        if key not in per_airline or r["price"] < per_airline[key]["price"]:
            per_airline[key] = {**r, "airline": key}
    offers = sorted(per_airline.values(), key=lambda r: r["price"])
    best = offers[0]
    return {
        "status": "ok",
        "price": best["price"],
        "airlines": best["airline"],
        "stops": best["stops"],
        "depart_time": best["depart_time"],
        "arrive_time": best["arrive_time"],
        "duration_min": best["duration_min"],
        "url": url,
        "offers": offers,
    }


def _previous(origin, dest, flight_date):
    rows = db.query(
        "SELECT MIN(price) AS low, COUNT(*) AS n FROM price_checks "
        "WHERE origin=? AND destination=? AND flight_date=? AND status='ok'",
        (origin, dest, flight_date),
    )
    return rows[0]["low"], rows[0]["n"]


def _route_jobs(cfg):
    f = cfg["flights"]
    today = date.today().isoformat()
    jobs = []
    for o in f["origins"]:
        for d in f["outbound_dates"]:
            if d >= today:
                jobs.append((o, f["destination"], d))
        for d in f["return_dates"]:
            if d >= today:
                jobs.append((f["destination"], o, d))
    return jobs


def check_all(progress=None):
    cfg = config.load()
    f = cfg["flights"]
    jobs = _route_jobs(cfg)
    summary = {"checked": 0, "ok": 0, "not_found": 0, "error": 0, "alerts": 0}

    for i, (o, d, fd) in enumerate(jobs):
        if progress:
            progress(f"{o}→{d} {fd} ({i + 1}/{len(jobs)})")
        prev_low, prev_n = _previous(o, d, fd)
        r = fetch_offers(o, d, fd, f.get("adults", 1), f.get("max_stops"))
        checked_at = db.now()
        check_id = db.execute(
            "INSERT INTO price_checks(checked_at, origin, destination, flight_date, status, price, airlines,"
            " stops, depart_time, arrive_time, duration_min, url, error) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (checked_at, o, d, fd, r["status"], r.get("price"), r.get("airlines"), r.get("stops"),
             r.get("depart_time"), r.get("arrive_time"), r.get("duration_min"), r.get("url"), r.get("error")),
        )
        for off in r.get("offers", []):
            db.execute(
                "INSERT INTO price_offers(check_id, checked_at, origin, destination, flight_date, airline, price,"
                " stops, depart_time, arrive_time, duration_min) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (check_id, checked_at, o, d, fd, off["airline"], off["price"], off["stops"],
                 off["depart_time"], off["arrive_time"], off["duration_min"]),
            )
        summary["checked"] += 1
        summary[r["status"]] += 1

        if r["status"] == "ok":
            summary["alerts"] += _maybe_alert(o, d, fd, r, prev_low, prev_n, f)

        # nghỉ ngẫu nhiên để không gửi yêu cầu dồn dập
        if i < len(jobs) - 1:
            time.sleep(random.uniform(4, 9))

    db.set_meta("last_flight_check", db.now())
    return summary


def _maybe_alert(o, d, fd, r, prev_low, prev_n, f):
    price = r["price"]
    stops = "bay thẳng" if r["stops"] == 0 else f"{r['stops']} điểm dừng"
    detail = (
        f"✈️ <b>{route_name(o, d)}</b>\n"
        f"📅 Ngày bay: {fmt_date(fd)}\n"
        f"💰 Giá rẻ nhất: <b>{fmt_vnd(price)}</b>\n"
        f"🛫 {r['airlines']} · {stops} · {r['depart_time']}→{r['arrive_time']}\n"
    )
    others = r.get("offers", [])[1:5]
    if others:
        detail += "📊 Hãng khác: " + " · ".join(f"{x['airline']} {fmt_vnd(x['price'])}" for x in others) + "\n"
    detail += f"🔗 <a href=\"{r['url']}\">Xem trên Google Flights</a>"
    target = f.get("target_price_vnd") or 0

    if prev_n == 0:
        telegram.send("🎉 <b>Vé đã mở bán!</b>\n" + detail, "on_sale")
        return 1
    if prev_low and price < prev_low:
        drop = (prev_low - price) / prev_low * 100
        if drop >= f.get("min_drop_percent", 3):
            hit = " 🎯 Dưới mức giá mục tiêu!" if target and price <= target else ""
            telegram.send(
                f"📉 <b>Giá giảm {drop:.0f}%</b> (thấp nhất trước đó {fmt_vnd(prev_low)}){hit}\n" + detail,
                "price_drop",
            )
            return 1
    if target and price <= target and (not prev_low or prev_low > target):
        telegram.send(f"🎯 <b>Giá đã xuống dưới mức mục tiêu {fmt_vnd(target)}</b>\n" + detail, "target")
        return 1
    return 0
