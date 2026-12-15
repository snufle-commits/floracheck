/* Сессия сотрудника: запросы к API с CSRF-токеном и тихим обновлением JWT, боковое меню.
 *
 * Сами токены лежат в HttpOnly-cookie — отсюда их не видно и не украсть. Скрипт читает
 * только CSRF-токен (cookie fc_csrf) и повторяет его в заголовке X-CSRF-Token.
 * Когда access-токен истёк (401), один раз просим новый через /api/auth/refresh и повторяем запрос.
 */
const Session = (() => {
  function csrf() {
    const m = document.cookie.match(/(?:^|;\s*)fc_csrf=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  let refreshing = null;
  function refresh() {
    // несколько одновременных 401 — один запрос на обновление
    refreshing ??= fetch("/api/auth/refresh", {
      method: "POST", credentials: "same-origin",
      headers: { Accept: "application/json", "Content-Type": "application/json" }, body: "{}",
    }).then(r => r.ok).catch(() => false).finally(() => setTimeout(() => { refreshing = null; }, 0));
    return refreshing;
  }

  function toLogin() {
    location.replace("/login?next=" + encodeURIComponent(location.pathname));
  }

  async function request(path, { method = "GET", body } = {}) {
    const headers = { Accept: "application/json" };
    const init = { method, headers, credentials: "same-origin" };
    if (method !== "GET") {
      headers["Content-Type"] = "application/json";
      headers["X-CSRF-Token"] = csrf();
      init.body = JSON.stringify(body ?? {});
    }
    return fetch(path, init);
  }

  /* JSON-запрос к API. Ошибка — исключение с .status, .code, .fields и понятным .message */
  async function api(path, options = {}) {
    let r = await request(path, options);
    if (r.status === 401 && !options.noRetry) {
      await refresh();  // даже если не вышло — возможно, токен обновила соседняя вкладка
      r = await request(path, options);
      if (r.status === 401) { toLogin(); throw Object.assign(new Error(I18n.t("err.expired")), { status: 401 }); }
    }
    const isJson = (r.headers.get("Content-Type") || "").includes("application/json");
    const data = isJson ? await r.json() : null;
    if (!r.ok) {
      const err = new Error(data?.error ? I18n.server(data.error) : I18n.t("err.status", { code: r.status }));
      const fields = Object.fromEntries(Object.entries(data?.fields || {}).map(([k, v]) => [k, I18n.server(v)]));
      Object.assign(err, { status: r.status, code: data?.code, fields, data });
      throw err;
    }
    return data;
  }

  async function me() { return api("/api/auth/me"); }

  async function logout() {
    try { await request("/api/auth/logout", { method: "POST" }); } finally { location.replace("/login"); }
  }

  function el(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children.filter(c => c != null));
    return node;
  }

  const NAV = [
    { id: "overview", href: "/#overview", perm: "analytics:read" },
    { id: "today", href: "/#today" },
    { id: "orders", href: "/#orders" },
    { id: "analytics", href: "/#analytics", perm: "analytics:read" },
    { id: "ai", href: "/#ai", perm: "ai:analyze" },
    { id: "board", href: "/board" },
    { id: "users", href: "/admin/users", perm: "users:manage" },
  ];

  /* какой пункт меню открыт: на главной — по #разделу */
  function currentView(session) {
    if (location.pathname === "/board") return "board";
    if (location.pathname === "/admin/users") return "users";
    const open = NAV.filter(n => n.href.startsWith("/#") && (!n.perm || session.permissions.includes(n.perm)));
    const wanted = location.hash.slice(1);
    return open.some(n => n.id === wanted) ? wanted : open[0].id;
  }

  /* Боковое меню с разделами, аккаунтом и языком. Только textContent — никакого HTML из данных. */
  function renderShell(session) {
    const t = I18n.t;
    const close = () => { document.body.classList.remove("nav-open"); burger.setAttribute("aria-expanded", "false"); };

    const links = NAV.filter(n => !n.perm || session.permissions.includes(n.perm)).map(n => {
      const a = el("a", { href: n.href }, el("span", { textContent: t("nav." + n.id) }));
      a.dataset.view = n.id;
      a.addEventListener("click", close);
      return a;
    });
    const nav = el("nav", {}, ...links);
    nav.setAttribute("aria-label", t("nav.sections"));

    const out = el("button", { className: "btn", type: "button", textContent: t("logout") });
    out.addEventListener("click", logout);
    const account = el("div", { className: "account" },
      el("div", { className: "who" },
        el("span", { className: "avatar", textContent: (session.user.full_name[0] || "?").toUpperCase() }),
        el("div", {}, el("b", { textContent: session.user.full_name }),
          el("small", { textContent: t("role." + session.user.role) }))),
      Theme.switcher(t), I18n.switcher(), out);

    const side = el("aside", { className: "side", id: "side" },
      el("a", { className: "brand", href: "/", textContent: "Флорачек" }), nav, account);

    const burger = el("button", { className: "btn burger", type: "button" }, el("i"), el("i"), el("i"));
    burger.setAttribute("aria-label", t("nav.menu"));
    burger.setAttribute("aria-expanded", "false");
    burger.setAttribute("aria-controls", "side");
    burger.addEventListener("click", () => {
      burger.setAttribute("aria-expanded", String(document.body.classList.toggle("nav-open")));
    });
    const top = el("div", { className: "topbar" }, burger, el("b", { textContent: "Флорачек" }));
    const shade = el("div", { className: "nav-bg" });
    shade.addEventListener("click", close);
    document.body.prepend(top, side, shade);
    document.addEventListener("keydown", e => { if (e.key === "Escape") close(); });

    const mark = () => {
      const view = currentView(session);
      links.forEach(a => a.toggleAttribute("aria-current", a.dataset.view === view));
    };
    window.addEventListener("hashchange", mark);
    mark();

    if (session.permissions.includes("users:manage")) {  // администратору — сколько заявок ждут подтверждения
      api("/api/users").then(d => setBadge(d.users.filter(u => u.status === "pending").length)).catch(() => {});
    }
  }

  function setBadge(count) {
    const link = document.querySelector('.side a[data-view="users"]');
    if (!link) return;
    link.querySelector(".badge")?.remove();
    if (count) link.append(el("span", { className: "badge", textContent: String(count) }));
  }

  return { api, me, refresh, logout, csrf, renderShell, currentView, setBadge, toLogin, can: (s, p) => s.permissions.includes(p) };
})();
