// Cloudflare Pages Function: cho phép sửa cài đặt và chạy kiểm tra ngay từ dashboard.
//
//   GET  /api/status  -> { enabled }            (đã cài GH_TOKEN, DASHBOARD_PASSWORD, GITHUB_REPO chưa)
//   POST /api/login   { password }              -> kiểm tra mật khẩu
//   POST /api/config  { password, flights }     -> sửa config.json trên GitHub (tự kích hoạt kiểm tra lại)
//   POST /api/run     { password }              -> chạy workflow "Chiang Mai tracker" ngay
//
// Biến môi trường (Cloudflare Pages secrets, được workflow GitHub tự cài):
//   GH_TOKEN            fine-grained token GitHub: chỉ repo này, quyền Contents + Actions (read & write)
//   DASHBOARD_PASSWORD  mật khẩu dashboard
//   GITHUB_REPO         "chủ/tên-repo"

const enc = new TextEncoder();
const WORKFLOW = "tracker.yml";

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
  });

function enabled(env) {
  return Boolean(env.GH_TOKEN && env.DASHBOARD_PASSWORD && env.GITHUB_REPO);
}

async function passwordOk(env, given) {
  const [a, b] = await Promise.all(
    [String(given || ""), String(env.DASHBOARD_PASSWORD || "")].map((s) => crypto.subtle.digest("SHA-256", enc.encode(s))),
  );
  return crypto.subtle.timingSafeEqual(a, b);
}

async function gh(env, path, init = {}) {
  const base = env.GITHUB_API || "https://api.github.com";
  const res = await fetch(`${base}/repos/${env.GITHUB_REPO}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "chiangmai-tracker-dashboard",
      ...(init.body ? { "Content-Type": "application/json" } : {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    const err = new Error(`GitHub trả lỗi ${res.status}: ${text.slice(0, 200)}`);
    err.status = res.status;
    throw err;
  }
  return res.status === 204 ? null : res.json();
}

const b64decode = (s) => new TextDecoder().decode(Uint8Array.from(atob(s.replace(/\n/g, "")), (c) => c.charCodeAt(0)));
const b64encode = (s) => {
  let bin = "";
  enc.encode(s).forEach((b) => (bin += String.fromCharCode(b)));
  return btoa(bin);
};

function parseDates(list, label) {
  if (!Array.isArray(list)) throw new Error(`${label}: dữ liệu không hợp lệ`);
  const out = new Set();
  for (const raw of list.map((x) => String(x).trim()).filter(Boolean)) {
    let d = raw;
    const m = d.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
    if (m) d = `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}`;
    const t = new Date(d + "T00:00:00Z");
    if (!/^\d{4}-\d{2}-\d{2}$/.test(d) || isNaN(t) || t.toISOString().slice(0, 10) !== d)
      throw new Error(`Ngày không hợp lệ: ${raw.slice(0, 20)} (dùng dd/mm/yyyy)`);
    out.add(d);
  }
  if (out.size > 10) throw new Error(`${label}: tối đa 10 ngày`);
  return [...out].sort();
}

function intIn(v, label, min, max) {
  const n = Number(v);
  if (!Number.isInteger(n) || n < min || n > max) throw new Error(`${label} phải là số nguyên từ ${min} đến ${max}`);
  return n;
}

function applyFlights(cfg, fb) {
  const f = cfg.flights;
  if ("origins" in fb) {
    const o = [...new Set((fb.origins || []).map((x) => String(x).trim().toUpperCase()).filter(Boolean))];
    if (!o.length || o.length > 4 || !o.every((x) => /^[A-Z]{3}$/.test(x)))
      throw new Error("Sân bay đi: 1–4 mã gồm 3 chữ cái, ví dụ HAN, DAD");
    f.origins = o;
  }
  if ("outbound_dates" in fb) f.outbound_dates = parseDates(fb.outbound_dates, "Ngày đi");
  if ("return_dates" in fb) f.return_dates = parseDates(fb.return_dates, "Ngày về");
  if ("target_price_vnd" in fb) f.target_price_vnd = intIn(fb.target_price_vnd, "Giá mục tiêu", 0, 1e9);
  if ("min_drop_percent" in fb) f.min_drop_percent = intIn(fb.min_drop_percent, "Mức giảm", 0, 90);
  if ("check_every_hours" in fb) f.check_every_hours = intIn(fb.check_every_hours, "Chu kỳ kiểm tra", 3, 48);
  if ("max_stops" in fb) f.max_stops = fb.max_stops === "any" || fb.max_stops == null ? null : intIn(fb.max_stops, "Số điểm dừng", 0, 2);
  const routes = f.origins.length * (f.outbound_dates.length + f.return_dates.length);
  if (routes > 40) throw new Error(`Quá nhiều lượt kiểm tra (${routes}); hãy bớt ngày hoặc sân bay (tối đa 40)`);
  return cfg;
}

async function saveConfig(env, fb) {
  for (let attempt = 0; attempt < 2; attempt++) {
    const file = await gh(env, "/contents/config.json?ref=main");
    const cfg = applyFlights(JSON.parse(b64decode(file.content)), fb);
    try {
      await gh(env, "/contents/config.json", {
        method: "PUT",
        body: JSON.stringify({
          message: "Cập nhật cài đặt từ dashboard",
          content: b64encode(JSON.stringify(cfg, null, 2) + "\n"),
          sha: file.sha,
          branch: "main",
        }),
      });
      return cfg.flights;
    } catch (e) {
      if (e.status !== 409 || attempt === 1) throw e; // 409: file vừa bị sửa nơi khác -> đọc lại và thử lần nữa
    }
  }
}

export async function onRequest({ request, env, params }) {
  const action = (params.action || []).join("/");

  if (request.method === "GET" && action === "status") return json({ enabled: enabled(env) });
  if (request.method !== "POST") return json({ error: "Không hỗ trợ" }, 405);
  if (!enabled(env)) return json({ error: "Chưa cài chức năng sửa trên dashboard (xem HUONG_DAN.md)" }, 501);

  // chống trang web khác gửi yêu cầu thay bạn
  const origin = request.headers.get("Origin");
  if (origin && origin !== new URL(request.url).origin) return json({ error: "forbidden" }, 403);

  let body;
  try {
    body = await request.json();
  } catch {
    return json({ error: "Dữ liệu không hợp lệ" }, 400);
  }
  if (!(await passwordOk(env, body.password))) {
    await new Promise((r) => setTimeout(r, 800)); // làm chậm việc đoán mật khẩu
    return json({ error: "Sai mật khẩu" }, 401);
  }

  try {
    if (action === "login") return json({ ok: true });
    if (action === "config") {
      const flights = await saveConfig(env, body.flights || {});
      return json({ ok: true, flights });
    }
    if (action === "run") {
      await gh(env, `/actions/workflows/${WORKFLOW}/dispatches`, {
        method: "POST",
        body: JSON.stringify({ ref: "main", inputs: { force: "true" } }),
      });
      return json({ ok: true });
    }
  } catch (e) {
    const known = /^(Ngày|Sân bay|Giá|Mức|Chu kỳ|Số điểm|Quá nhiều)/.test(e.message);
    return json({ error: e.message }, known ? 400 : 502);
  }
  return json({ error: "Không tìm thấy" }, 404);
}
