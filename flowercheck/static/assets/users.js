/* Управление сотрудниками (только администратор — сервер отдаёт /api/users лишь ему).
 * Таблица строится через createElement/textContent: имена и логины из базы не могут стать HTML. */
(() => {
  const $ = id => document.getElementById(id);
  let session = null, data = { users: [], roles: {}, me: null }, filter = "pending";

  const fmtDate = iso => iso ? new Date(iso).toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—";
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
    const what = user.status === "pending" ? "Отклонить заявку" : "Удалить учётную запись";
    if (!confirm(`${what} «${user.full_name}» (${user.username})? Это нельзя отменить.`)) return;
    try {
      await Session.api(`/api/users/${user.id}`, { method: "DELETE" });
      data.users = data.users.filter(u => u.id !== user.id);
      showError("");
      toast(user.status === "pending" ? "Заявка отклонена" : "Учётная запись удалена");
    } catch (e) {
      showError(e.message);
    }
    render();
  }

  function roleSelect(user, self) {
    const select = el("select", { disabled: self, title: self ? "Свою роль может изменить только другой администратор" : "Роль" });
    select.setAttribute("aria-label", `Роль: ${user.full_name}`);
    for (const [value, label] of Object.entries(data.roles)) {
      select.append(el("option", { value, textContent: label, selected: value === user.role }));
    }
    select.addEventListener("change", () => change(user, { role: select.value }, `Роль изменена: ${data.roles[select.value]}`));
    return select;
  }

  function actions(user, self) {
    const box = el("div", { className: "actions" });
    if (self) { box.append(el("span", { className: "hint", textContent: "это вы" })); return box; }
    if (user.status === "pending") {
      const ok = el("button", { className: "btn sm primary", type: "button", textContent: "Подтвердить" });
      ok.addEventListener("click", () => change(user, { status: "active", role: user.role }, `${user.full_name}: доступ открыт`));
      const no = el("button", { className: "btn sm danger", type: "button", textContent: "Отклонить" });
      no.addEventListener("click", () => remove(user));
      box.append(ok, no);
    } else {
      const blocked = user.status === "blocked";
      const toggle = el("button", { className: "btn sm" + (blocked ? "" : " danger"), type: "button", textContent: blocked ? "Разблокировать" : "Заблокировать" });
      toggle.addEventListener("click", () => change(user, { status: blocked ? "active" : "blocked" },
        blocked ? "Доступ восстановлен" : "Заблокирован — все его сессии закрыты"));
      const del = el("button", { className: "btn sm", type: "button", textContent: "Удалить", title: "Удалить учётную запись" });
      del.addEventListener("click", () => remove(user));
      box.append(toggle, del);
    }
    return box;
  }

  function render() {
    const pending = data.users.filter(u => u.status === "pending").length;
    $("pendingBadge").textContent = String(pending);
    $("pendingBadge").hidden = !pending;
    const list = filter === "pending" ? data.users.filter(u => u.status === "pending") : data.users;
    $("count").textContent = `· ${data.users.length}`;
    const rows = list.map(user => {
      const self = user.id === data.me;
      const who = el("div", { className: "who" },
        el("span", { className: "avatar", textContent: (user.full_name[0] || "?").toUpperCase() }),
        el("div", {}, el("div", { textContent: user.full_name }), el("small", { textContent: "@" + user.username })));
      return el("tr", {},
        el("td", {}, who),
        el("td", { className: "num", textContent: user.phone || "—" }),
        el("td", {}, roleSelect(user, self)),
        el("td", {}, el("span", { className: "st st-" + user.status, textContent: user.status_label })),
        el("td", { className: "num", textContent: fmtDate(user.created_at) }),
        el("td", { className: "num", textContent: fmtDate(user.last_login_at) }),
        el("td", {}, actions(user, self)));
    });
    if (!rows.length) {
      const text = filter === "pending" ? "Новых заявок нет 🎉" : "Сотрудников пока нет";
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
      if (e.status !== 401) showError("Не удалось загрузить сотрудников: " + e.message);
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
    Session.renderUser($("user"), session);
    document.body.classList.remove("booting");
    load();
  })();
})();
