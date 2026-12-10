/* Сессия сотрудника: запросы к API с CSRF-токеном и тихим обновлением JWT.
 *
 * Сами токены лежат в HttpOnly-cookie — отсюда их не видно и не украсть. Скрипт читает
 * только CSRF-токен (cookie fc_csrf) и повторяет его в заголовке X-CSRF-Token.
 * Когда access-токен истёк (401), один раз просим новый через /api/auth/refresh и повторяем запрос.
 */
const Session = (() => {
  const ROLE_ICON = { florist: "🌷", manager: "📊", admin: "🛡" };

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
      if (r.status === 401) { toLogin(); throw Object.assign(new Error("Сессия истекла"), { status: 401 }); }
    }
    const isJson = (r.headers.get("Content-Type") || "").includes("application/json");
    const data = isJson ? await r.json() : null;
    if (!r.ok) {
      const err = new Error(data?.error || `Ошибка ${r.status}`);
      Object.assign(err, { status: r.status, code: data?.code, fields: data?.fields || {}, data });
      throw err;
    }
    return data;
  }

  async function me() { return api("/api/auth/me"); }

  async function logout() {
    try { await request("/api/auth/logout", { method: "POST" }); } finally { location.replace("/login"); }
  }

  /* Плашка «имя · роль · выйти» в шапке. Только textContent — никакого HTML из данных. */
  function renderUser(root, session, { links = [] } = {}) {
    root.replaceChildren();
    for (const { href, text, badge } of links) {
      const a = document.createElement("a");
      a.className = "btn"; a.href = href; a.textContent = text;
      if (badge) { const b = document.createElement("span"); b.className = "badge"; b.textContent = badge; a.append(b); }
      root.append(a);
    }
    const chip = document.createElement("div");
    chip.className = "user-chip";
    const avatar = document.createElement("span");
    avatar.className = "avatar"; avatar.textContent = (session.user.full_name[0] || "?").toUpperCase();
    const who = document.createElement("div");
    const name = document.createElement("b"); name.textContent = session.user.full_name;
    const role = document.createElement("small");
    role.className = "role role-" + session.user.role;
    role.textContent = `${ROLE_ICON[session.user.role] || ""} ${session.user.role_label}`;
    who.append(name, role);
    chip.append(avatar, who);
    const out = document.createElement("button");
    out.className = "btn"; out.type = "button"; out.textContent = "Выйти"; out.title = "Выйти из панели";
    out.addEventListener("click", logout);
    root.append(chip, out);
  }

  return { api, me, refresh, logout, csrf, renderUser, toLogin, can: (s, p) => s.permissions.includes(p) };
})();
