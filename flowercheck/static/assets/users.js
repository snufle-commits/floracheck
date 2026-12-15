/* Управление сотрудниками (только администратор — сервер отдаёт /api/users лишь ему).
 * Таблица строится через createElement/textContent: имена и логины из базы не могут стать HTML. */
(() => {
  const $ = id => document.getElementById(id);
  const t = I18n.t;
  let session = null, data = { users: [], roles: {}, me: null }, filter = "pending";

  const fmtDate = iso => iso ? new Date(iso).toLocaleString(I18n.locale, { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—";
  function el(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children.filter(c => c != null));
    return node;
  }
  let toastTimer;
  function toast(text) {
    $("toast").textContent = text;
    $("toast").classList.add("on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => $("toast").classList.remove("on"), 2600);
  }
  function showError(message) {
    $("error").textContent = message;
    $("error").hidden = !message;
  }

  async function change(user, body, done) {
    try {
      const res = await Session.api(`/api/users/${user.id}`, { method: "PATCH", body });
      Object.assign(user, res.user);
      showError("");
      toast(done);
    } catch (e) {
      showError(e.message);
    }
    render();
  }

  async function remove(user) {
    const ask = t(user.status === "pending" ? "users.askReject" : "users.askDelete", { name: user.full_name, login: user.username });
    if (!confirm(ask)) return;
    try {
      await Session.api(`/api/users/${user.id}`, { method: "DELETE" });
      data.users = data.users.filter(u => u.id !== user.id);
      showError("");
      toast(t(user.status === "pending" ? "users.rejected" : "users.deleted"));
    } catch (e) {
      showError(e.message);
    }
    render();
  }

  function roleSelect(user, self) {
    const select = el("select", { disabled: self, title: self ? t("users.selfRole") : t("users.role") });
    select.setAttribute("aria-label", `${t("users.role")}: ${user.full_name}`);
    for (const value of Object.keys(data.roles)) {
      select.append(el("option", { value, textContent: t("role." + value), selected: value === user.role }));
    }
    select.addEventListener("change", () => change(user, { role: select.value }, t("users.roleChanged", { role: t("role." + select.value) })));
    return select;
  }

  function actions(user, self) {
    const box = el("div", { className: "actions" });
    if (self) { box.append(el("span", { className: "hint", textContent: t("users.you") })); return box; }
    if (user.status === "pending") {
      const ok = el("button", { className: "btn sm primary", type: "button", textContent: t("users.confirm") });
      ok.addEventListener("click", () => change(user, { status: "active", role: user.role }, t("users.approved", { name: user.full_name })));
      const no = el("button", { className: "btn sm danger", type: "button", textContent: t("users.reject") });
      no.addEventListener("click", () => remove(user));
      box.append(ok, no);
    } else {
      const blocked = user.status === "blocked";
      const toggle = el("button", { className: "btn sm" + (blocked ? "" : " danger"), type: "button", textContent: t(blocked ? "users.unblock" : "users.block") });
      toggle.addEventListener("click", () => change(user, { status: blocked ? "active" : "blocked" },
        t(blocked ? "users.restored" : "users.blockedDone")));
      const del = el("button", { className: "btn sm", type: "button", textContent: t("users.delete") });
      del.addEventListener("click", () => remove(user));
      box.append(toggle, del);
    }
    return box;
  }

  function render() {
    const pending = data.users.filter(u => u.status === "pending").length;
    $("pendingBadge").textContent = String(pending);
    $("pendingBadge").hidden = !pending;
    Session.setBadge(pending);
    const list = filter === "pending" ? data.users.filter(u => u.status === "pending") : data.users;
    $("count").textContent = `${t("users.all")}: ${data.users.length}`;
    const rows = list.map(user => {
      const self = user.id === data.me;
      const who = el("div", { className: "who" },
        el("span", { className: "avatar", textContent: (user.full_name[0] || "?").toUpperCase() }),
        el("div", {}, el("div", { textContent: user.full_name }), el("small", { textContent: "@" + user.username })));
      const row = el("tr", {},
        el("td", {}, who),
        el("td", { className: "num", textContent: user.phone || "—" }),
        el("td", {}, roleSelect(user, self)),
        el("td", {}, el("span", { className: "st st-" + user.status, textContent: t("users.st." + user.status) })),
        el("td", { className: "num", textContent: fmtDate(user.created_at) }),
        el("td", { className: "num", textContent: fmtDate(user.last_login_at) }),
        el("td", {}, actions(user, self)));
      const labels = ["users.employee", "users.phone", "users.role", "th.status", "users.created", "users.lastLogin", "users.actions"];
      [...row.children].forEach((td, i) => { td.dataset.label = t(labels[i]); });
      return row;
    });
    if (!rows.length) {
      const text = t(filter === "pending" ? "users.noPending" : "users.none");
      rows.push(el("tr", {}, el("td", { colSpan: 7 }, el("div", { className: "empty", textContent: text }))));
    }
    $("rows").replaceChildren(...rows);
  }

  async function load() {
    try {
      data = await Session.api("/api/users");
      if (filter === "pending" && !data.users.some(u => u.status === "pending")) setFilter("all", false);
      showError("");
      render();
    } catch (e) {
      if (e.status !== 401) showError(t("users.loadFail", { msg: e.message }));
    }
  }

  function setFilter(f, rerender = true) {
    filter = f;
    $("tabs").querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.f === f)));
    if (rerender) render();
  }
  $("tabs").addEventListener("click", e => { const f = e.target.closest("button")?.dataset.f; if (f) setFilter(f); });

  (async () => {
    try { session = await Session.me(); } catch { return; }
    if (!Session.can(session, "users:manage")) return location.replace("/");
    Session.renderShell(session);
    document.title = `${t("nav.users")} · Флорачек`;
    document.body.classList.remove("booting");
    load();
  })();
})();
