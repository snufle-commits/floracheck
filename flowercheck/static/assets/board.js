/* Доска заказов в стиле Jira: колонки — статусы, карточку можно перетащить или открыть и выбрать переход.
 * Статус меняется на сервере атомарно: если заказ уже передвинули в боте или в другой вкладке,
 * сервер ответит 409 и доска покажет актуальное состояние.
 * Всё строится через createElement/textContent — данные заказов не могут стать HTML. */
(() => {
  const $ = id => document.getElementById(id);
  const t = I18n.t;
  const COLUMNS = ["new", "assembling", "ready", "courier", "done", "cancelled"];
  const stName = s => t("status." + s);
  const fmt = new Intl.NumberFormat(I18n.locale);
  let session = null, currency = "₸", orders = [], days = "7", dragging = null, openId = null;
  const money = v => fmt.format(Math.round(v)) + " " + currency;
  const can = p => Session.can(session, p);

  function el(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children.filter(c => c != null && c !== false));
    return node;
  }
  let toastTimer;
  function toast(text) {
    $("toast").textContent = text;
    $("toast").classList.add("on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => $("toast").classList.remove("on"), 3000);
  }
  function showError(text) { $("error").textContent = text || ""; $("error").hidden = !text; }

  /* куда можно перевести: отмена и возврат из отмены — только менеджеру и администратору */
  function allowed(order, to) {
    if (!can("orders:update") || to === order.status) return false;
    if ((to === "cancelled" || order.status === "cancelled") && !can("orders:cancel")) return false;
    return true;
  }
  /* следующий шаг, как в боте: без адреса после «Готов» — сразу «Выполнен» */
  function nextStep(order) {
    const flow = ["new", "assembling", "ready", "courier", "done"];
    if (order.status === "done" || order.status === "cancelled") return null;
    if (order.status === "ready" && !order.address) return "done";
    return flow[flow.indexOf(order.status) + 1];
  }

  /* ---------- данные ---------- */
  async function load() {
    try {
      orders = await Session.api(`/api/board?days=${days}`);
      showError("");
      render();
      $("updated").textContent = t("updated", { time: new Date().toLocaleTimeString(I18n.locale, { hour: "2-digit", minute: "2-digit" }) });
    } catch (e) {
      if (e.status !== 401) showError(t("err.load", { msg: e.message }));
    }
  }

  async function move(order, to) {
    if (!allowed(order, to)) return;
    const before = order.status;
    order.status = to;  // сразу показываем, сервер подтвердит или вернёт как было
    render();
    try {
      const fresh = await Session.api(`/api/orders/${order.id}/status`, { method: "POST", body: { status: to, expected: before } });
      replace(fresh);
      toast(`№${fresh.id} → ${stName(to)}`);
    } catch (e) {
      if (e.status === 409 && e.data?.order) replace(e.data.order);
      else order.status = before;
      toast(e.message);
    }
    render();
    if (openId === order.id) openOrder(order.id);
  }

  async function togglePaid(order) {
    try {
      const fresh = await Session.api(`/api/orders/${order.id}/paid`, { method: "POST", body: { paid: !order.paid } });
      replace(fresh);
      toast(t(fresh.paid ? "board.paidOn" : "board.paidOff", { id: fresh.id }));
      render();
      if (openId === order.id) renderDrawer(fresh);
    } catch (e) { toast(e.message); }
  }

  function replace(fresh) {
    const i = orders.findIndex(o => o.id === fresh.id);
    if (i >= 0) orders[i] = { ...orders[i], ...fresh }; else orders.unshift(fresh);
  }

  /* ---------- фильтры ---------- */
  function visible() {
    const q = $("q").value.trim().toLowerCase();
    const unpaid = $("fUnpaid").checked, onlyToday = $("fToday").checked;
    const today = new Date().toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" });
    const todayIso = new Date().toISOString().slice(0, 10);
    return orders.filter(o =>
      (!unpaid || (!o.paid && o.status !== "cancelled")) &&
      (!onlyToday || (o.slot ? o.slot.startsWith(today) : o.created_at.startsWith(todayIso))) &&
      (!q || [o.id, o.customer, o.phone, o.address, o.card_text, ...o.lines.map(l => l.name)].join(" ").toLowerCase().includes(q)));
  }

  /* ---------- доска ---------- */
  function ago(iso) {
    const min = Math.round((Date.now() - new Date(iso)) / 60000);
    if (min < 60) return t("age.min", { n: Math.max(min, 1) });
    if (min < 1440) return t("age.h", { n: Math.round(min / 60) });
    return t("age.d", { n: Math.round(min / 1440) });
  }

  function card(o) {
    const draggable = can("orders:update");
    const items = o.lines.filter(l => l.name !== "Доставка по городу").map(l => `${l.name} × ${l.quantity}`).join(", ");
    const node = el("article", { className: "kcard", tabIndex: 0, draggable },
      el("div", { className: "krow" },
        el("span", { className: "kkey", textContent: `№${o.id}` }),
        el("span", { className: "kage", textContent: ago(o.created_at), title: t("board.age") })),
      el("div", { className: "ktitle", textContent: o.customer || t("board.noName") }),
      el("div", { className: "kitems", textContent: items || "—" }),
      el("div", { className: "ktags" },
        o.slot ? el("span", { className: "ktag time", textContent: o.slot }) : null,
        el("span", { className: "ktag", textContent: t(o.address ? "delivery" : "pickup") }),
        el("span", { className: "ktag " + (o.paid ? "ok" : "warn"), textContent: t(o.paid ? "paid" : "unpaid") })),
      el("div", { className: "krow" }, el("b", { className: "num", textContent: money(o.total) })));
    node.dataset.id = o.id;
    node.style.setProperty("--c", `var(--st-${o.status})`);
    node.setAttribute("aria-label", `${t("order", { id: o.id })}, ${o.customer || t("board.noName")}, ${stName(o.status)}`);
    node.addEventListener("click", () => openOrder(o.id));
    node.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openOrder(o.id); } });
    node.addEventListener("dragstart", e => {
      dragging = o;
      e.dataTransfer.setData("text/plain", String(o.id));
      e.dataTransfer.effectAllowed = "move";
      requestAnimationFrame(() => node.classList.add("dragging"));
      document.querySelectorAll(".kcol").forEach(c => c.classList.toggle("blocked", !allowed(o, c.dataset.status) && c.dataset.status !== o.status));
    });
    node.addEventListener("dragend", () => {
      dragging = null;
      document.querySelectorAll(".kcol").forEach(c => c.classList.remove("over", "blocked"));
      node.classList.remove("dragging");
    });
    return node;
  }

  function render() {
    const list = visible();
    $("kanban").replaceChildren(...COLUMNS.map(status => {
      const name = stName(status);
      const items = list.filter(o => o.status === status);
      const sum = items.reduce((s, o) => s + o.total, 0);
      const col = el("section", { className: "kcol" },
        el("header", {},
          el("h2", {}, el("i", { className: "dot" }), name),
          el("span", { className: "kcount", textContent: items.length }),
          el("span", { className: "ksum num", textContent: items.length ? money(sum) : "" })),
        el("div", { className: "kcards" }, ...(items.length ? items.map(card) : [el("div", { className: "empty", textContent: t("empty") })])));
      col.dataset.status = status;
      col.style.setProperty("--c", `var(--st-${status})`);
      col.setAttribute("aria-label", `${name}: ${items.length}`);
      col.addEventListener("dragover", e => {
        if (!dragging || !allowed(dragging, status)) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "move";
        col.classList.add("over");
      });
      col.addEventListener("dragleave", e => { if (!col.contains(e.relatedTarget)) col.classList.remove("over"); });
      col.addEventListener("drop", e => {
        e.preventDefault();
        col.classList.remove("over");
        if (dragging) move(dragging, status);
      });
      return col;
    }));
  }

  /* ---------- карточка заказа ---------- */
  async function openOrder(id) {
    openId = id;
    document.body.classList.add("open");
    $("drawer").replaceChildren(el("div", { className: "empty", textContent: t("loading") }));
    try {
      renderDrawer(await Session.api(`/api/orders/${id}`));
    } catch (e) {
      $("drawer").replaceChildren(closeButton(), el("div", { className: "empty", textContent: t("order.fail", { msg: e.message }) }));
    }
  }
  const closeOrder = () => { document.body.classList.remove("open"); openId = null; };
  function closeButton() {
    const b = el("button", { className: "btn sm close", type: "button", textContent: t("close") });
    b.addEventListener("click", closeOrder);
    return b;
  }
  function kv(label, value) { return value ? [el("dt", { textContent: label }), el("dd", { textContent: value })] : []; }

  function renderDrawer(o) {
    const local = orders.find(x => x.id === o.id);
    if (local) Object.assign(local, o);
    const target = local || o;
    const next = nextStep(o);
    const transitions = el("div", { className: "transitions" },
      ...COLUMNS.filter(s => s !== o.status && allowed(target, s)).map(s => {
        const b = el("button", { type: "button", className: "btn sm" + (s === next ? " primary" : s === "cancelled" ? " danger" : ""), textContent: stName(s) });
        b.addEventListener("click", () => move(target, s));
        return b;
      }));
    const paidBtn = can("orders:update")
      ? el("button", { type: "button", className: "btn sm", textContent: t(o.paid ? "board.unmarkPaid" : "board.markPaid") }) : null;
    paidBtn?.addEventListener("click", () => togglePaid(target));
    const pill = el("span", { className: "pill", textContent: stName(o.status) });
    pill.style.setProperty("--c", `var(--st-${o.status})`);

    $("drawer").replaceChildren(...[
      closeButton(),
      el("h2", { textContent: t("order", { id: o.id }) }),
      el("div", {}, pill,
        el("span", { className: o.paid ? "paid" : "unpaid", textContent: t(o.paid ? "paid" : "unpaid"), style: "margin-left:10px" })),
      can("orders:update") ? el("section", {}, el("h3", { textContent: t("board.move") }), transitions, paidBtn) : null,
      el("section", {}, el("dl", { className: "kv" },
        ...kv(t("th.created"), new Date(o.created_at).toLocaleString(I18n.locale, { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" })),
        ...kv(t("th.customer"), [o.customer, o.phone].filter(Boolean).join(" ") || "—"),
        ...kv(t("order.recipient"), o.recipient),
        ...kv(t("th.delivery"), o.address ? o.address + (o.delivery_time ? ", " + o.delivery_time : "") : t("pickup")),
        ...kv(t("order.comment"), o.comment))),
      o.whatsapp ? el("a", { className: "btn sm wa", href: o.whatsapp, target: "_blank", rel: "noopener noreferrer", textContent: t("order.whatsapp") }) : null,
      o.card_text ? el("section", {}, el("h3", { textContent: t("order.card") }), el("div", { className: "quote", textContent: `«${o.card_text}»` })) : null,
      el("section", {}, el("h3", { textContent: t("th.items") }), el("table", { className: "lines" },
        el("tbody", {},
          ...o.lines.map(l => el("tr", {},
            el("td", { textContent: l.name }),
            el("td", { className: "num", textContent: `${fmt.format(l.quantity)} ${l.unit}` }),
            el("td", { className: "num", textContent: l.amount != null ? money(l.amount) : "—" }))),
          el("tr", {}, el("td", {}, el("b", { textContent: t("order.sum") })), el("td"), el("td", { className: "num" }, el("b", { textContent: money(o.total) })))))),
      el("section", {}, el("h3", { textContent: t("order.history") }), el("ul", { className: "timeline" },
        ...(o.history || []).slice().reverse().map(h => el("li", {},
          el("span", { textContent: h.field === "status" ? stName(h.raw) : t("order.payment", { value: t(h.raw === "1" ? "paid" : "unpaid") }) }),
          el("div", { className: "when", textContent: new Date(h.at).toLocaleString(I18n.locale, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) + (h.by ? " · " + h.by : "") }))))),
    ].filter(Boolean));
    render();
  }

  /* ---------- события ---------- */
  ["q", "fUnpaid", "fToday"].forEach(id => $(id).addEventListener("input", render));
  $("days").addEventListener("click", e => {
    const d = e.target.closest("button")?.dataset.d; if (!d) return;
    days = d;
    $("days").querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.d === d)));
    load();
  });
  $("refresh").addEventListener("click", load);
  $("drawerBg").addEventListener("click", closeOrder);
  document.addEventListener("keydown", e => { if (e.key === "Escape") closeOrder(); });
  setInterval(() => { if (!document.hidden && !dragging) load(); }, 30000);  // видно, что двигают в боте
  document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });

  (async () => {
    try { session = await Session.me(); } catch { return; }
    currency = session.currency || currency;
    Session.renderShell(session);
    document.title = `${t("nav.board")} · Флорачек`;
    document.body.classList.remove("booting");
    load();
  })();
})();
