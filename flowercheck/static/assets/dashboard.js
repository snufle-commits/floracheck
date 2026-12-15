/* Панель заказов и аналитики. Разделы показываются по правам роли (data-perm),
 * но проверяет права сервер: флористу /api/stats всё равно ответит 403.
 * Все данные из базы выводятся через esc() — HTML из заказов не исполняется. */
const t = I18n.t;
const STATUSES = ["new", "assembling", "ready", "courier", "done", "cancelled"];
const stName = s => t("status." + s);
const WEEK = t("week.days").split(",");
const fmt = new Intl.NumberFormat(I18n.locale);
let currency = "₸";  // приходит с сервера из shop.json
const rub = v => fmt.format(Math.round(v)) + " " + currency;
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = id => document.getElementById(id);
const cssVar = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const stColor = s => `var(--st-${s})`;
const dt = iso => new Date(iso);
const dmy = iso => dt(iso).toLocaleDateString(I18n.locale, { day: "2-digit", month: "2-digit" });
const hm = iso => dt(iso).toLocaleTimeString(I18n.locale, { hour: "2-digit", minute: "2-digit" });

let state = { period: localGet("period") || "30", dayMetric: "revenue", itemMetric: "revenue", stats: null, orders: [], shown: 50 };

function localGet(k) { try { return localStorage.getItem("fc." + k); } catch { return null; } }
function localSet(k, v) { try { localStorage.setItem("fc." + k, v); } catch {} }

let session = null;  // { user, permissions, currency } — с сервера, /api/auth/me
const api = path => Session.api(path);
const allowed = perm => Session.can(session, perm);

async function load() {
  try {
    const p = encodeURIComponent(state.period);
    const [stats, orders, today] = await Promise.all([
      allowed("analytics:read") ? api(`/api/stats?period=${p}`) : null,
      api(`/api/orders?period=${p}`), api("/api/today")]);
    state.stats = stats; state.orders = orders;
    $("error").style.display = "none";
    if (stats) {
      currency = stats.currency || currency;
      document.querySelector('#itemMetric [data-m="revenue"]').textContent = currency;
      renderKpis(stats.kpi);
      renderDays();
      renderStatus(stats.by_status);
      renderItems();
      renderHours(stats.by_hour);
      renderWeek(stats.by_weekday);
      renderPeople(stats.top_customers);
    }
    renderBoard(today);
    renderRows();
    $("updated").textContent = t("updated", { time: hm(new Date()) });
  } catch (e) {
    if (e.status === 401) return;  // уже уходим на страницу входа
    $("error").textContent = t("err.load", { msg: e.message });
    $("error").style.display = "block";
  }
}

/* ---------- показатели ---------- */
function delta(cur, prev) {
  if (!prev) return "";
  const d = Math.round((cur - prev) / prev * 100);
  if (!d) return `<span class="delta up">±0%</span>`;
  return `<span class="delta ${d > 0 ? "up" : "down"}">${d > 0 ? "+" : "−"}${Math.abs(d)}%</span>`;
}
function renderKpis(k) {
  const prevNote = state.period === "all" ? "" : t("kpi.prev");
  const cards = [
    { label: t("kpi.revenue"), value: rub(k.revenue), sub: `${delta(k.revenue, k.prev_revenue)} ${k.prev_revenue ? prevNote : t("kpi.noCancelled")}` },
    { label: t("kpi.orders"), value: fmt.format(k.orders), sub: `${delta(k.orders, k.prev_orders)} ${k.cancelled ? t("kpi.cancelled", { n: k.cancelled }) : ""}` },
    { label: t("kpi.avg"), value: rub(k.avg_check), sub: t("kpi.perOrder") },
    { label: t("kpi.unpaid"), value: rub(k.unpaid_sum), sub: t("kpi.allTime", { orders: I18n.orders(k.unpaid_count) }), alert: k.unpaid_count > 0 },
    { label: t("kpi.active"), value: fmt.format(k.active_now), sub: t("kpi.activeSub") },
    { label: t("kpi.delivery"), value: Math.round(k.delivery_share * 100) + "%", sub: t("kpi.pickupRest") },
  ];
  $("kpis").innerHTML = cards.map(c => `
    <div class="kpi${c.alert ? " alert" : ""}">
      <div class="label">${c.label}</div>
      <div class="value num">${c.value}</div>
      <div class="sub">${c.sub}</div>
    </div>`).join("");
}

/* ---------- столбчатая диаграмма ---------- */
function niceMax(v) {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v))), n = v / p;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * p;
}
function short(v) {
  if (I18n.lang === "kk") return v >= 1e3 ? fmt.format(+(v / 1e3).toFixed(1)) + " мың" : fmt.format(v);
  return new Intl.NumberFormat(I18n.locale, { notation: "compact", maximumFractionDigits: 1 }).format(v);
}
function barChart(el, data, { height = 240, tip, labelEvery = 1, color = "var(--accent)", yFormat = short } = {}) {
  if (!el.clientWidth) return;  // раздел скрыт — нарисуем, когда откроют
  const W = Math.max(el.clientWidth, 280), H = height, L = 44, R = 6, T = 10, B = 26;
  const max = niceMax(Math.max(...data.map(d => d.value), 0));
  const iw = W - L - R, ih = H - T - B, step = iw / Math.max(data.length, 1);
  const bw = Math.max(2, Math.min(42, step * 0.68));
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img"><g class="axis">`;
  for (let i = 0; i <= 4; i++) {
    const y = T + ih - ih * i / 4;
    s += `<line x1="${L}" x2="${W - R}" y1="${y}" y2="${y}"/><text x="${L - 8}" y="${y + 4}" text-anchor="end">${yFormat(max * i / 4)}</text>`;
  }
  data.forEach((d, i) => {
    if (i % labelEvery === 0) s += `<text x="${L + step * i + step / 2}" y="${H - 6}" text-anchor="middle">${esc(d.label)}</text>`;
  });
  s += `</g><g>`;
  data.forEach((d, i) => {
    const h = d.value / max * ih, x = L + step * i + (step - bw) / 2;
    s += `<rect class="bar-rect" data-i="${i}" x="${x}" y="${T + ih - h}" width="${bw}" height="${Math.max(h, d.value ? 2 : 0)}" rx="${Math.min(4, bw / 3)}" style="fill:${color}"/>`;
    s += `<rect data-i="${i}" x="${L + step * i}" y="${T}" width="${step}" height="${ih}" fill="transparent"/>`;
  });
  s += `</g></svg><div class="tip"></div>`;
  el.innerHTML = s;
  const tipEl = el.querySelector(".tip"), bars = el.querySelectorAll(".bar-rect");
  el.querySelector("svg").addEventListener("mousemove", e => {
    const i = e.target.dataset?.i;
    if (i === undefined) return hide();
    const d = data[i], box = el.getBoundingClientRect();
    tipEl.innerHTML = tip(d);
    tipEl.style.left = Math.min(Math.max(e.clientX - box.left, 70), box.width - 70) + "px";
    tipEl.style.top = (e.clientY - box.top - 8) + "px";
    tipEl.classList.add("on");
    bars.forEach(b => b.classList.toggle("dim", b.dataset.i !== i));
  });
  const hide = () => { tipEl.classList.remove("on"); bars.forEach(b => b.classList.remove("dim")); };
  el.querySelector("svg").addEventListener("mouseleave", hide);
}

function renderDays() {
  const days = state.stats.by_day, m = state.dayMetric;
  const data = days.map(d => ({ ...d, value: d[m], label: dmy(d.date) }));
  barChart($("daysChart"), data, {
    labelEvery: Math.ceil(data.length / Math.max(3, Math.floor($("daysChart").clientWidth / 60))),
    yFormat: m === "revenue" ? short : v => fmt.format(Math.round(v)),
    tip: d => `<b>${dt(d.date).toLocaleDateString(I18n.locale, { day: "2-digit", month: "2-digit", year: "numeric" })}</b><br>${rub(d.revenue)} · ${I18n.orders(d.orders)}`,
  });
}
function renderHours(byHour) {
  const first = Math.min(8, ...byHour.map((v, h) => v ? h : 24)), last = Math.max(21, ...byHour.map((v, h) => v ? h : 0));
  const data = byHour.slice(first, last + 1).map((v, i) => ({ value: v, label: String(first + i), hour: first + i }));
  barChart($("hoursChart"), data, {
    height: 170, color: "var(--green)", labelEvery: 2, yFormat: v => fmt.format(Math.round(v)),
    tip: d => `${d.hour}:00–${d.hour + 1}:00 · ${I18n.orders(d.value)}`,
  });
}
function renderWeek(byWeekday) {
  const data = byWeekday.map((v, i) => ({ value: v, label: WEEK[i] }));
  barChart($("weekChart"), data, {
    height: 170, color: "var(--green)", yFormat: v => fmt.format(Math.round(v)),
    tip: d => `${d.label} · ${I18n.orders(d.value)}`,
  });
}

/* ---------- кольцевая диаграмма статусов ---------- */
function renderStatus(by) {
  const entries = Object.entries(by).filter(([, v]) => v > 0);
  const total = entries.reduce((s, [, v]) => s + v, 0);
  const R = 60, C = 2 * Math.PI * R;
  let off = 0, arcs = "";
  for (const [k, v] of entries) {
    const len = v / total * C;
    arcs += `<circle r="${R}" cx="75" cy="75" fill="none" stroke="${stColor(k)}" stroke-width="14" stroke-dasharray="${Math.max(len - 2, 0.5)} ${C}" stroke-dashoffset="${-off}" transform="rotate(-90 75 75)"><title>${stName(k)}: ${v}</title></circle>`;
    off += len;
  }
  if (!total) arcs = `<circle r="${R}" cx="75" cy="75" fill="none" stroke="var(--line)" stroke-width="14"/>`;
  $("statusChart").innerHTML = `
    <svg viewBox="0 0 150 150" role="img" aria-label="${t("statuses.title")}">${arcs}
      <text x="75" y="84" text-anchor="middle" style="font-size:26px;font-weight:650;fill:var(--ink)">${total}</text>
    </svg>
    <div class="legend">${STATUSES.map(k =>
      `<div><i style="background:${stColor(k)}"></i>${stName(k)}<b class="num">${by[k] || 0}</b></div>`).join("")}</div>`;
}

/* ---------- доска на сегодня ---------- */
function renderBoard(today) {
  const cols = ["new", "assembling", "ready", "courier", "done"];
  $("todayHint").textContent = t("today.hint", { orders: I18n.orders(today.length) });
  $("board").innerHTML = cols.map(s => {
    const list = today.filter(o => o.status === s);
    return `<div class="col" style="--c:${stColor(s)}"><h3>${stName(s)} <span>${list.length}</span></h3>
      ${list.map(o => `<div class="tcard" data-id="${o.id}" tabindex="0">
        <div class="top"><span>${esc(o.slot.split(" ").pop() || t("today.noTime"))}</span><span>№${o.id}</span></div>
        <div class="who-line">${esc(o.customer || "—")}${o.address ? " · " + esc(o.address) : " · " + t("pickup")}</div>
        <div class="top"><span class="num">${rub(o.total)}</span><span class="${o.paid ? "paid" : "unpaid"}">${t(o.paid ? "paid" : "unpaid")}</span></div>
      </div>`).join("") || `<div class="empty">${t("empty")}</div>`}</div>`;
  }).join("");
}

/* ---------- позиции и клиенты ---------- */
function renderItems() {
  const m = state.itemMetric;
  const items = [...state.stats.top_items].sort((a, b) => b[m] - a[m]).slice(0, 8);
  const max = Math.max(...items.map(i => i[m]), 1);
  $("items").innerHTML = items.length ? items.map(i => `
    <div class="hbar"><div class="row"><span title="${esc(i.name)}">${esc(i.name)}</span>
      <span class="num">${m === "revenue" ? rub(i.revenue) : fmt.format(i.quantity) + " " + esc(i.unit)}</span></div>
      <div class="track"><div class="fill" style="width:${i[m] / max * 100}%"></div></div></div>`).join("")
    : `<div class="empty">${t("items.empty")}</div>`;
}
function renderPeople(list) {
  $("people").innerHTML = list.length ? list.map(c => `
    <div class="person"><span class="avatar">${esc(c.name[0].toUpperCase())}</span>
      <div><div>${esc(c.name)}</div><div class="meta">${I18n.orders(c.orders)} · ${t("people.last", { date: dmy(c.last) })}</div></div>
      <b class="num">${rub(c.revenue)}</b></div>`).join("")
    : `<div class="empty">${t("people.empty")}</div>`;
}

/* ---------- таблица ---------- */
function filtered() {
  const q = $("q").value.trim().toLowerCase(), st = $("fStatus").value, paid = $("fPaid").value;
  return state.orders.filter(o =>
    (!st || o.status === st) && (paid === "" || String(+o.paid) === paid) &&
    (!q || [o.id, o.customer, o.phone, o.address, o.card_text, ...o.lines.map(l => l.name)].join(" ").toLowerCase().includes(q)));
}
function renderRows() {
  const list = filtered();
  $("ordersCount").textContent = I18n.orders(list.length);
  const cell = (key, html, cls = "") => `<td data-label="${t(key)}"${cls ? ` class="${cls}"` : ""}><div>${html}</div></td>`;
  $("rows").innerHTML = list.slice(0, state.shown).map(o => `
    <tr data-id="${o.id}">
      ${cell("th.num", `<b>${o.id}</b>`, "num")}
      ${cell("th.created", `${dmy(o.created_at)} ${hm(o.created_at)}`, "num")}
      ${cell("th.customer", `${esc(o.customer || "—")}${o.phone ? `<div class="hint">${esc(o.phone)}</div>` : ""}`)}
      ${cell("th.items", esc(o.lines.filter(l => l.name !== "Доставка по городу").map(l => `${l.name} × ${l.quantity}`).join(", ")), "items")}
      ${cell("th.delivery", o.address ? esc(o.address) + (o.slot ? `<div class="hint">${esc(o.slot)}</div>` : "") : `<span class="hint">${t("pickup")}</span>`)}
      ${cell("th.status", `<span class="pill" style="--c:${stColor(o.status)}">${stName(o.status)}</span>`)}
      ${cell("pay.label", `<span class="${o.paid ? "paid" : "unpaid"}">${t(o.paid ? "paid" : "unpaid")}</span>`)}
      ${cell("th.total", `<b>${rub(o.total)}</b>`, "num")}
    </tr>`).join("") || `<tr><td colspan="8"><div class="empty">${t("rows.empty")}</div></td></tr>`;
  $("more").innerHTML = list.length > state.shown ? `<button class="btn" id="showMore">${t("rows.more", { n: Math.min(50, list.length - state.shown) })}</button>` : "";
}

/* ---------- карточка заказа ---------- */
async function openOrder(id) {
  document.body.classList.add("open");
  const d = $("drawer");
  d.innerHTML = `<div class="empty">${t("loading")}</div>`;
  const closeBtn = () => `<button class="btn sm close" id="closeDrawer">${t("close")}</button>`;
  const payWord = raw => t(raw === "1" ? "paid" : "unpaid");
  try {
    const o = await api(`/api/orders/${id}`);
    d.innerHTML = `
      ${closeBtn()}
      <h2>${t("order", { id: o.id })}</h2>
      <div><span class="pill" style="--c:${stColor(o.status)}">${stName(o.status)}</span>
        <span class="${o.paid ? "paid" : "unpaid"}" style="margin-left:10px">${t(o.paid ? "paid" : "unpaid")}</span></div>
      <section><dl class="kv">
        <dt>${t("th.created")}</dt><dd>${dt(o.created_at).toLocaleString(I18n.locale, { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" })}</dd>
        <dt>${t("th.customer")}</dt><dd>${esc(o.customer || "—")} ${esc(o.phone)}
          ${o.whatsapp ? `<div><a class="btn sm wa" href="${esc(o.whatsapp)}" target="_blank" rel="noopener noreferrer">${t("order.whatsapp")}</a></div>` : ""}</dd>
        ${o.recipient ? `<dt>${t("order.recipient")}</dt><dd>${esc(o.recipient)}</dd>` : ""}
        <dt>${t("th.delivery")}</dt><dd>${o.address ? esc(o.address) : t("pickup")}${o.delivery_time ? ", " + esc(o.delivery_time) : ""}</dd>
        ${o.comment ? `<dt>${t("order.comment")}</dt><dd>${esc(o.comment)}</dd>` : ""}
      </dl></section>
      ${o.card_text ? `<section><h3>${t("order.card")}</h3><div class="quote">«${esc(o.card_text)}»</div></section>` : ""}
      <section><h3>${t("th.items")}</h3><table class="lines"><thead><tr><th>${t("order.item")}</th><th>${t("order.qty")}</th><th>${t("th.total")}</th></tr></thead><tbody>
        ${o.lines.map(l => `<tr><td>${esc(l.name)}</td><td class="num">${fmt.format(l.quantity)} ${esc(l.unit)}</td><td class="num">${l.amount != null ? rub(l.amount) : "—"}</td></tr>`).join("")}
        <tr><td><b>${t("order.sum")}</b></td><td></td><td class="num"><b>${rub(o.total)}</b></td></tr>
      </tbody></table></section>
      <section><h3>${t("order.history")}</h3><ul class="timeline">
        ${o.history.map(h => `<li>${h.field === "status" ? stName(h.raw) : t("order.payment", { value: payWord(h.raw) })}
          <div class="when">${dt(h.at).toLocaleString(I18n.locale, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}${h.by ? " · " + esc(h.by) : ""}</div></li>`).join("")}
      </ul></section>`;
    $("closeDrawer").focus();
  } catch (e) {
    d.innerHTML = `${closeBtn()}<div class="empty">${esc(t("order.fail", { msg: e.message }))}</div>`;
  }
}
const closeOrder = () => document.body.classList.remove("open");

/* ---------- события ---------- */
function pressed(group, attr, value) {
  group.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset[attr] === value)));
}
$("period").addEventListener("click", e => {
  const p = e.target.closest("button")?.dataset.p; if (!p) return;
  state.period = p; state.shown = 50; localSet("period", p); pressed($("period"), "p", p); load();
});
$("dayMetric").addEventListener("click", e => {
  const m = e.target.closest("button")?.dataset.m; if (!m) return;
  state.dayMetric = m; pressed($("dayMetric"), "m", m); renderDays();
});
$("itemMetric").addEventListener("click", e => {
  const m = e.target.closest("button")?.dataset.m; if (!m) return;
  state.itemMetric = m; pressed($("itemMetric"), "m", m); renderItems();
});
$("refresh").addEventListener("click", load);
["q", "fStatus", "fPaid"].forEach(id => $(id).addEventListener("input", () => { state.shown = 50; renderRows(); }));
$("more").addEventListener("click", e => { if (e.target.id === "showMore") { state.shown += 50; renderRows(); } });
$("rows").addEventListener("click", e => { const id = e.target.closest("tr")?.dataset.id; if (id) openOrder(id); });
$("board").addEventListener("click", e => { const id = e.target.closest(".tcard")?.dataset.id; if (id) openOrder(id); });
$("board").addEventListener("keydown", e => { const id = e.target.closest(".tcard")?.dataset.id; if (id && e.key === "Enter") openOrder(id); });
$("drawerBg").addEventListener("click", closeOrder);
$("drawer").addEventListener("click", e => { if (e.target.id === "closeDrawer") closeOrder(); });
document.addEventListener("keydown", e => { if (e.key === "Escape") closeOrder(); });
let resizeTimer;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(redrawCharts, 150);
});
// обновление раз в минуту, пока вкладка открыта
setInterval(() => { if (!document.hidden) load(); }, 60000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });

$("fStatus").insertAdjacentHTML("beforeend", STATUSES.map(k => `<option value="${k}">${stName(k)}</option>`).join(""));
pressed($("period"), "p", state.period);

/* один раздел на экране: выбирается в боковом меню (#overview, #today, …) */
function showView() {
  const view = Session.currentView(session);
  document.querySelectorAll(".view").forEach(v => v.classList.toggle("on", v.dataset.view === view));
  $("title").textContent = t("nav." + view);
  document.title = `${t("nav." + view)} · Флорачек`;
  $("period").hidden = view === "today";
  $("export").hidden = !allowed("orders:export") || !(view === "overview" || view === "orders");
  closeOrder();
  window.scrollTo(0, 0);
  redrawCharts();
}
function redrawCharts() {
  if (!state.stats) return;
  renderDays(); renderHours(state.stats.by_hour); renderWeek(state.stats.by_weekday);
}

async function init() {
  try {
    session = await Session.me();
  } catch (e) {
    if (e.status !== 401) { $("error").textContent = t("err.session", { msg: e.message }); $("error").style.display = "block"; document.body.classList.remove("booting"); }
    return;
  }
  currency = session.currency || currency;
  document.querySelectorAll("[data-perm]").forEach(el => { el.hidden = !allowed(el.dataset.perm); });
  Session.renderShell(session);
  window.addEventListener("hashchange", showView);
  showView();
  document.body.classList.remove("booting");
  load();
  if (allowed("ai:analyze")) initAi();
}

/* ---------- ИИ-анализ (Qwen через Ollama) ---------- */
/* Ответ модели — обычный текст. Показываем его через DOM: «## » — заголовок, «- » — пункт,
 * **…** — жирный. HTML из ответа модели не исполняется. */
function aiRender(text, box) {
  const nodes = [];
  let list = null;
  const inline = line => {
    const p = document.createDocumentFragment();
    line.split(/(\*\*[^*]+\*\*)/).forEach(part => {
      if (/^\*\*[^*]+\*\*$/.test(part)) { const b = document.createElement("b"); b.textContent = part.slice(2, -2); p.append(b); }
      else if (part) p.append(document.createTextNode(part));
    });
    return p;
  };
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) { list = null; continue; }
    if (/^#{1,4}\s/.test(line)) {
      list = null;
      const h = document.createElement("h4"); h.append(inline(line.replace(/^#+\s*/, ""))); nodes.push(h);
    } else if (/^[-*•]\s/.test(line) || /^\d+[.)]\s/.test(line)) {
      if (!list) { list = document.createElement("ul"); nodes.push(list); }
      const li = document.createElement("li"); li.append(inline(line.replace(/^([-*•]|\d+[.)])\s*/, ""))); list.append(li);
    } else {
      list = null;
      const p = document.createElement("p"); p.append(inline(line)); nodes.push(p);
    }
  }
  box.replaceChildren(...nodes);
}

async function initAi() {
  try {
    const st = await api("/api/ai/status");
    $("aiStatus").textContent = st.ready ? t("ai.model", { model: st.model }) : I18n.server(st.reason);
  } catch {}
  $("aiRun").addEventListener("click", runAi);
}

async function runAi() {
  const out = $("aiOut"), btn = $("aiRun");
  const label = t("period." + state.period);
  btn.disabled = true;
  btn.textContent = t("ai.running");
  out.classList.add("loading");
  out.replaceChildren();
  const started = performance.now();
  let text = "";
  try {
    let r = await fetch("/api/ai/analyze", aiRequest());
    if (r.status === 401 && await Session.refresh()) r = await fetch("/api/ai/analyze", aiRequest());
    if (!r.ok) {
      const data = await r.json().catch(() => ({}));
      throw new Error(data.error ? I18n.server(data.error) : t("err.status", { code: r.status }));
    }
    const reader = r.body.getReader(), decoder = new TextDecoder();
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      text += decoder.decode(value, { stream: true });
      aiRender(text, out);
    }
    const meta = document.createElement("div");
    meta.className = "ai-meta";
    meta.textContent = t("ai.meta", { period: label, sec: ((performance.now() - started) / 1000).toFixed(0) });
    out.append(meta);
  } catch (e) {
    const p = document.createElement("p");
    p.className = "unpaid";
    p.textContent = t("ai.fail", { msg: e.message });
    out.replaceChildren(p);
  } finally {
    out.classList.remove("loading");
    btn.disabled = false;
    btn.textContent = t("ai.run");
  }
}

function aiRequest() {
  return {
    method: "POST", credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": Session.csrf() },
    body: JSON.stringify({ period: state.period, lang: I18n.lang }),
  };
}

init();
