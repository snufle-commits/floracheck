/* Панель заказов и аналитики. Разделы показываются по правам роли (data-perm),
 * но проверяет права сервер: флористу /api/stats всё равно ответит 403.
 * Все данные из базы выводятся через esc() — HTML из заказов не исполняется. */
const STATUS = {
  new: ["🆕", "Новый"], assembling: ["🌷", "Собирается"], ready: ["✅", "Готов"],
  courier: ["🚚", "У курьера"], done: ["📦", "Выполнен"], cancelled: ["❌", "Отменён"],
};
const WEEK = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
const fmt = new Intl.NumberFormat("ru-RU");
let currency = "₸";  // приходит с сервера из shop.json
const rub = v => fmt.format(Math.round(v)) + " " + currency;
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = id => document.getElementById(id);
const cssVar = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const stColor = s => `var(--st-${s})`;
const dt = iso => new Date(iso);
const dmy = iso => dt(iso).toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" });
const hm = iso => dt(iso).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
const plural = (n, one, few, many) => {
  const m10 = n % 10, m100 = n % 100;
  return m10 === 1 && m100 !== 11 ? one : m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20) ? few : many;
};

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
    $("updated").textContent = "обновлено " + new Date().toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
  } catch (e) {
    if (e.status === 401) return;  // уже уходим на страницу входа
    $("error").textContent = "Не удалось загрузить данные: " + e.message + (e.status ? "" : ". Проверьте, что бот или панель запущены.");
    $("error").style.display = "block";
  }
}

/* ---------- показатели ---------- */
function delta(cur, prev) {
  if (!prev) return "";
  const d = Math.round((cur - prev) / prev * 100);
  if (!d) return `<span class="delta up">±0%</span>`;
  return `<span class="delta ${d > 0 ? "up" : "down"}">${d > 0 ? "▲" : "▼"} ${Math.abs(d)}%</span>`;
}
function renderKpis(k) {
  const prevNote = state.period === "all" ? "" : "к прошлому периоду";
  const cards = [
    { label: "💰 Выручка", value: rub(k.revenue), sub: `${delta(k.revenue, k.prev_revenue)} ${k.prev_revenue ? prevNote : "без отменённых"}` },
    { label: "🧾 Заказов", value: fmt.format(k.orders), sub: `${delta(k.orders, k.prev_orders)} ${k.cancelled ? `отменено: ${k.cancelled}` : ""}` },
    { label: "🛒 Средний чек", value: rub(k.avg_check), sub: "на один заказ" },
    { label: "❗ Не оплачено", value: rub(k.unpaid_sum), sub: `${k.unpaid_count} ${plural(k.unpaid_count, "заказ", "заказа", "заказов")} за всё время`, alert: k.unpaid_count > 0 },
    { label: "🌷 В работе сейчас", value: fmt.format(k.active_now), sub: "новые, сборка, готовы, у курьера" },
    { label: "🚚 С доставкой", value: Math.round(k.delivery_share * 100) + "%", sub: "остальное — самовывоз" },
  ];
  $("kpis").innerHTML = cards.map(c => `
    <div class="card kpi${c.alert ? " alert" : ""}">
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
  if (v >= 1e6) return fmt.format(+(v / 1e6).toFixed(1)) + " млн";
  if (v >= 1e3) return fmt.format(+(v / 1e3).toFixed(1)) + "к";
  return fmt.format(v);
}
function barChart(el, data, { height = 240, tip, labelEvery = 1, color = "var(--accent)", yFormat = short } = {}) {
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
    labelEvery: Math.ceil(data.length / 10),
    yFormat: m === "revenue" ? short : v => fmt.format(Math.round(v)),
    tip: d => `<b>${dt(d.date).toLocaleDateString("ru-RU", { weekday: "short", day: "numeric", month: "long" })}</b><br>${rub(d.revenue)} · ${d.orders} ${plural(d.orders, "заказ", "заказа", "заказов")}`,
  });
}
function renderHours(byHour) {
  const first = Math.min(8, ...byHour.map((v, h) => v ? h : 24)), last = Math.max(21, ...byHour.map((v, h) => v ? h : 0));
  const data = byHour.slice(first, last + 1).map((v, i) => ({ value: v, label: String(first + i), hour: first + i }));
  barChart($("hoursChart"), data, {
    height: 150, color: "var(--rose)", labelEvery: 2, yFormat: v => fmt.format(Math.round(v)),
    tip: d => `${d.hour}:00–${d.hour + 1}:00 · ${d.value} ${plural(d.value, "заказ", "заказа", "заказов")}`,
  });
}
function renderWeek(byWeekday) {
  const data = byWeekday.map((v, i) => ({ value: v, label: WEEK[i] }));
  barChart($("weekChart"), data, {
    height: 130, color: "var(--amber)", yFormat: v => fmt.format(Math.round(v)),
    tip: d => `${d.label} · ${d.value} ${plural(d.value, "заказ", "заказа", "заказов")}`,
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
    arcs += `<circle r="${R}" cx="75" cy="75" fill="none" stroke="${stColor(k)}" stroke-width="20" stroke-dasharray="${Math.max(len - 2, 0.5)} ${C}" stroke-dashoffset="${-off}" transform="rotate(-90 75 75)"><title>${STATUS[k][1]}: ${v}</title></circle>`;
    off += len;
  }
  if (!total) arcs = `<circle r="${R}" cx="75" cy="75" fill="none" stroke="var(--line)" stroke-width="20"/>`;
  $("statusChart").innerHTML = `
    <svg viewBox="0 0 150 150" role="img" aria-label="Статусы заказов">${arcs}
      <text x="75" y="72" text-anchor="middle" style="font-size:26px;font-weight:700;fill:var(--ink)">${total}</text>
      <text x="75" y="92" text-anchor="middle" style="font-size:11px;fill:var(--muted)">${plural(total, "заказ", "заказа", "заказов")}</text>
    </svg>
    <div class="legend">${Object.entries(STATUS).map(([k, [ic, name]]) =>
      `<div><i style="background:${stColor(k)}"></i>${ic} ${name}<b class="num">${by[k] || 0}</b></div>`).join("")}</div>`;
}

/* ---------- доска на сегодня ---------- */
function renderBoard(today) {
  const cols = ["new", "assembling", "ready", "courier", "done"];
  $("todayHint").textContent = `${today.length} ${plural(today.length, "заказ", "заказа", "заказов")} · по времени доставки`;
  $("board").innerHTML = cols.map(s => {
    const list = today.filter(o => o.status === s);
    return `<div class="col"><h3>${STATUS[s][0]} ${STATUS[s][1]} <span>${list.length}</span></h3>
      ${list.map(o => `<div class="tcard" style="--c:${stColor(s)}" data-id="${o.id}">
        <div class="top"><span>${esc(o.slot.split(" ").pop() || "без времени")}</span><span>№${o.id}</span></div>
        <div class="who">${esc(o.customer || "—")}${o.address ? " · " + esc(o.address) : " · самовывоз"}</div>
        <div class="top"><span class="num">${rub(o.total)}</span><span class="${o.paid ? "paid" : "unpaid"}">${o.paid ? "оплачен" : "не оплачен"}</span></div>
      </div>`).join("") || `<div class="empty">пусто</div>`}</div>`;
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
    : `<div class="empty">Нет заказов за период</div>`;
}
function renderPeople(list) {
  $("people").innerHTML = list.length ? list.map(c => `
    <div class="person"><span class="avatar">${esc(c.name[0].toUpperCase())}</span>
      <div><div>${esc(c.name)}</div><div class="meta">${c.orders} ${plural(c.orders, "заказ", "заказа", "заказов")} · последний ${dmy(c.last)}</div></div>
      <b class="num">${rub(c.revenue)}</b></div>`).join("")
    : `<div class="empty">Имена клиентов ещё не встречались</div>`;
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
  $("ordersCount").textContent = `· ${list.length}`;
  $("rows").innerHTML = list.slice(0, state.shown).map(o => `
    <tr data-id="${o.id}">
      <td class="num"><b>${o.id}</b></td>
      <td class="num">${dmy(o.created_at)} ${hm(o.created_at)}</td>
      <td>${esc(o.customer || "—")}${o.phone ? `<div class="hint">${esc(o.phone)}</div>` : ""}</td>
      <td class="items">${esc(o.lines.filter(l => l.name !== "Доставка по городу").map(l => `${l.name} × ${l.quantity}`).join(", "))}</td>
      <td>${o.address ? esc(o.address) + (o.slot ? `<div class="hint">${esc(o.slot)}</div>` : "") : `<span class="hint">самовывоз</span>`}</td>
      <td><span class="pill" style="--c:${stColor(o.status)}">${STATUS[o.status][0]} ${STATUS[o.status][1]}</span></td>
      <td class="${o.paid ? "paid" : "unpaid"}">${o.paid ? "💰 да" : "нет"}</td>
      <td class="num"><b>${rub(o.total)}</b></td>
    </tr>`).join("") || `<tr><td colspan="8"><div class="empty">Заказов не найдено</div></td></tr>`;
  $("more").innerHTML = list.length > state.shown ? `<button class="btn" id="showMore">Показать ещё ${Math.min(50, list.length - state.shown)}</button>` : "";
}

/* ---------- карточка заказа ---------- */
async function openOrder(id) {
  document.body.classList.add("open");
  const d = $("drawer");
  d.innerHTML = `<div class="empty">Загрузка…</div>`;
  try {
    const o = await api(`/api/orders/${id}`);
    d.innerHTML = `
      <button class="btn close" id="closeDrawer" aria-label="Закрыть">✕</button>
      <h2>Заказ №${o.id}</h2>
      <div><span class="pill" style="--c:${stColor(o.status)}">${esc(o.status_label)}</span>
        <span class="${o.paid ? "paid" : "unpaid"}" style="margin-left:8px">${o.paid ? "💰 оплачен" : "❗ не оплачен"}</span></div>
      <section><dl class="kv">
        <dt>Оформлен</dt><dd>${dt(o.created_at).toLocaleString("ru-RU", { dateStyle: "medium", timeStyle: "short" })}</dd>
        <dt>Клиент</dt><dd>${esc(o.customer || "—")} ${esc(o.phone)}
          ${o.whatsapp ? `<div><a class="btn wa" href="${esc(o.whatsapp)}" target="_blank" rel="noopener noreferrer">📲 Написать в WhatsApp</a></div>` : ""}</dd>
        ${o.recipient ? `<dt>Получатель</dt><dd>${esc(o.recipient)}</dd>` : ""}
        <dt>Доставка</dt><dd>${o.address ? esc(o.address) : "самовывоз"}${o.delivery_time ? ", " + esc(o.delivery_time) : ""}</dd>
        ${o.comment ? `<dt>Комментарий</dt><dd>${esc(o.comment)}</dd>` : ""}
      </dl></section>
      ${o.card_text ? `<section><h3>Открытка</h3><div class="quote">«${esc(o.card_text)}»</div></section>` : ""}
      <section><h3>Состав</h3><table class="lines"><thead><tr><th>Позиция</th><th>Кол-во</th><th>Сумма</th></tr></thead><tbody>
        ${o.lines.map(l => `<tr><td style="white-space:normal">${esc(l.name)}</td><td class="num">${fmt.format(l.quantity)} ${esc(l.unit)}</td><td class="num">${l.amount != null ? rub(l.amount) : "—"}</td></tr>`).join("")}
        <tr><td><b>Итого</b></td><td></td><td class="num"><b>${rub(o.total)}</b></td></tr>
      </tbody></table></section>
      <section><h3>История</h3><ul class="timeline">
        ${o.history.map(h => `<li>${h.field === "status" ? esc(h.value) : (h.value === "оплачен" ? "💰 " : "") + "Оплата: " + esc(h.value)}
          <div class="when">${dt(h.at).toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}${h.by ? " · " + esc(h.by) : ""}</div></li>`).join("")}
      </ul></section>`;
    $("closeDrawer").focus();
  } catch (e) {
    d.innerHTML = `<button class="btn close" id="closeDrawer">✕</button><div class="empty">Не удалось открыть заказ: ${esc(e.message)}</div>`;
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
$("drawerBg").addEventListener("click", closeOrder);
$("drawer").addEventListener("click", e => { if (e.target.id === "closeDrawer") closeOrder(); });
document.addEventListener("keydown", e => { if (e.key === "Escape") closeOrder(); });
let resizeTimer;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { if (state.stats) { renderDays(); renderHours(state.stats.by_hour); renderWeek(state.stats.by_weekday); } }, 150);
});
// обновление раз в минуту, пока вкладка открыта
setInterval(() => { if (!document.hidden) load(); }, 60000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });

$("fStatus").innerHTML += Object.entries(STATUS).map(([k, [ic, n]]) => `<option value="${k}">${ic} ${n}</option>`).join("");
pressed($("period"), "p", state.period);

async function init() {
  try {
    session = await Session.me();
  } catch (e) {
    if (e.status !== 401) { $("error").textContent = "Не удалось проверить вход: " + e.message; $("error").style.display = "block"; }
    return;
  }
  currency = session.currency || currency;
  document.querySelectorAll("[data-perm]").forEach(el => { el.hidden = !allowed(el.dataset.perm); });
  if (!allowed("analytics:read")) $("subtitle").textContent = "Заказы магазина";
  const links = [{ href: "/board", text: "🗂 Доска заказов" }];
  const staff = allowed("users:manage") ? { href: "/admin/users", text: "👥 Сотрудники" } : null;
  if (staff) links.push(staff);
  Session.renderUser($("user"), session, { links });
  document.body.classList.remove("booting");
  load();
  if (allowed("ai:analyze")) initAi();
  if (staff) {  // администратору — сколько заявок ждут подтверждения
    api("/api/users").then(d => {
      const pending = d.users.filter(u => u.status === "pending").length;
      if (pending) { staff.badge = String(pending); Session.renderUser($("user"), session, { links }); }
    }).catch(() => {});
  }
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
    $("aiStatus").textContent = st.ready ? `${st.model} на этом компьютере · данные не уходят в интернет` : "⚠ " + st.reason;
  } catch {}
  $("aiRun").addEventListener("click", runAi);
}

async function runAi() {
  const out = $("aiOut"), btn = $("aiRun");
  const label = { today: "сегодня", "7": "7 дней", "30": "30 дней", "90": "90 дней", all: "всё время" }[state.period];
  btn.disabled = true;
  btn.textContent = "Анализирую…";
  out.classList.add("loading");
  out.replaceChildren();
  const started = performance.now();
  let text = "";
  try {
    let r = await fetch("/api/ai/analyze", aiRequest());
    if (r.status === 401 && await Session.refresh()) r = await fetch("/api/ai/analyze", aiRequest());
    if (!r.ok) {
      const data = await r.json().catch(() => ({}));
      throw new Error(data.error || `Ошибка ${r.status}`);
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
    meta.textContent = `Период: ${label} · ${((performance.now() - started) / 1000).toFixed(0)} с · проверяйте выводы по цифрам выше`;
    out.append(meta);
  } catch (e) {
    const p = document.createElement("p");
    p.className = "unpaid";
    p.textContent = "Не удалось получить анализ: " + e.message;
    out.replaceChildren(p);
  } finally {
    out.classList.remove("loading");
    btn.disabled = false;
    btn.textContent = "Проанализировать период";
  }
}

function aiRequest() {
  return {
    method: "POST", credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": Session.csrf() },
    body: JSON.stringify({ period: state.period }),
  };
}

init();
