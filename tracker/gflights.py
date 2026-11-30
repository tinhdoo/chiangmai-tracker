"""Đọc kết quả Google Flights.

Dùng fast-flights để tạo truy vấn và tải trang, nhưng tự phân tích dữ liệu vì
parser của thư viện chỉ đọc nhóm "Other flights" (payload[3]) và bỏ sót nhóm
"Top/Best flights" (payload[2]) — nơi thường chứa chuyến rẻ nhất.
"""
import json

from fast_flights.fetcher import fetch_flights_html
from selectolax.lexbor import LexborHTMLParser


class NotFound(Exception):
    pass


class ParseError(Exception):
    pass


def _hhmm(v):
    p = [*(v or []), None, None]
    return f"{p[0] or 0:02d}:{p[1] or 0:02d}"


def search(query):
    """Trả về list dict: price, airlines (list), stops, depart_time, arrive_time, duration_min."""
    html = fetch_flights_html(query)
    node = LexborHTMLParser(html).css_first(r"script.ds\:1")
    if node is None:
        raise ParseError("không tìm thấy dữ liệu chuyến bay trong trang (có thể bị Google chặn tạm thời)")
    js = node.text()
    try:
        data = js.split("data:", 1)[1].rsplit(",", 1)[0]
    except IndexError as e:
        raise ParseError("định dạng trang thay đổi") from e
    if data.endswith("errorHasStatus: true"):
        raise NotFound()
    payload = json.loads(data)

    out, seen = [], set()
    for idx in (2, 3):
        block = payload[idx] if len(payload) > idx else None
        if not block or not block[0]:
            continue
        for k in block[0]:
            try:
                flight = k[0]
                price = k[1][0][1]
                legs = flight[2] or []
                if not price or not legs:
                    continue
                airlines = list(dict.fromkeys(flight[1] or []))
                item = {
                    "price": int(price),
                    "airlines": airlines,
                    "stops": len(legs) - 1,
                    "depart_time": _hhmm(legs[0][8]),
                    "arrive_time": _hhmm(legs[-1][10]),
                    "duration_min": flight[9] if isinstance(flight[9], int) else sum(l[11] or 0 for l in legs),
                }
            except (IndexError, TypeError):
                continue
            key = (item["price"], tuple(airlines), item["depart_time"], item["arrive_time"])
            if key not in seen:
                seen.add(key)
                out.append(item)
    if not out:
        raise NotFound()
    return out
