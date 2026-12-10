/* Вход и регистрация. Проверки здесь — только для удобства; сервер проверяет всё заново.
 * Текст из ответов сервера выводится через textContent: HTML в нём не исполняется. */
(() => {
  const $ = id => document.getElementById(id);
  const form = $("form");
  const isRegister = !!$("password2");
  const SAFE_NEXT = ["/", "/board", "/admin/users"];  // тот же белый список, что на сервере
  const next = (v => SAFE_NEXT.includes(v) ? v : "/")(new URLSearchParams(location.search).get("next"));

  const EYE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>';
  const EYE_OFF = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3l18 18"/><path d="M10.6 5.1A10.8 10.8 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.6 6.6A17.4 17.4 0 0 0 2 12s3.6 7 10 7a10 10 0 0 0 4.4-1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>';

  /* показать / скрыть пароль (иконки — наши константы, не данные) */
  document.querySelectorAll(".toggle").forEach(btn => {
    btn.innerHTML = EYE;
    btn.addEventListener("click", () => {
      const input = $(btn.dataset.for), show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.innerHTML = show ? EYE_OFF : EYE;
      btn.setAttribute("aria-pressed", String(show));
      btn.setAttribute("aria-label", show ? "Скрыть пароль" : "Показать пароль");
    });
  });

  /* ошибки полей */
  function setError(name, message) {
    const input = form.elements[name], box = $(name + "-err");
    if (box) box.textContent = message || "";
    if (input && input.setAttribute) input.setAttribute("aria-invalid", message ? "true" : "false");
  }
  function clearErrors() {
    form.querySelectorAll(".err").forEach(e => { e.textContent = ""; });
    form.querySelectorAll("[aria-invalid]").forEach(e => e.setAttribute("aria-invalid", "false"));
    $("formError").textContent = "";
  }
  function showServerErrors(err) {
    const fields = err.fields || {};
    let shown = false;
    for (const [name, message] of Object.entries(fields)) {
      if ($(name + "-err")) { setError(name, message); shown = true; }
    }
    if (!shown || err.status !== 422) $("formError").textContent = err.message;
    const first = form.querySelector('[aria-invalid="true"]');
    if (first) first.focus();
  }
  function busy(on, label) {
    const b = $("submit");
    b.disabled = on;
    b.replaceChildren();
    if (on) { const s = document.createElement("span"); s.className = "spinner"; b.append(s); }
    b.append(document.createTextNode(label));
  }

  /* ---------- вход ---------- */
  async function initLogin() {
    // уже вошли (или живой refresh-токен) — сразу в панель
    try {
      await Session.api("/api/auth/me", { noRetry: true });
      return location.replace(next);
    } catch {}
    if (await Session.refresh()) return location.replace(next);
    $("checking").hidden = true;
    $("loginBox").hidden = false;
    $("username").focus();

    form.addEventListener("submit", async e => {
      e.preventDefault();
      clearErrors();
      const username = form.username.value.trim(), password = form.password.value;
      if (!username) setError("username", "Введите логин");
      if (!password) setError("password", "Введите пароль");
      if (!username || !password) return form.querySelector('[aria-invalid="true"]').focus();
      busy(true, "Входим…");
      try {
        await Session.api("/api/auth/login", { method: "POST", body: { username, password }, noRetry: true });
        location.replace(next);
      } catch (err) {
        busy(false, "Войти");
        form.password.value = "";
        showServerErrors(err);
        if (err.code === "bad_credentials") form.password.focus();
      }
    });
  }

  /* ---------- регистрация ---------- */
  const COMMON = ["password", "12345678", "123456789", "qwerty123", "1q2w3e4r", "admin123", "11111111", "йцукен123", "пароль123"];
  function passwordChecks(pw, login) {
    return {
      length: pw.length >= 8,
      letter: /\p{L}/u.test(pw),
      digit: /\d/.test(pw),
      login: !login || login.length < 3 || !pw.toLowerCase().includes(login.toLowerCase()),
    };
  }
  function passwordScore(pw, checks) {
    if (!pw) return 0;
    if (!checks.length || COMMON.includes(pw.toLowerCase())) return 1;
    let score = 1 + (checks.letter && checks.digit) + (pw.length >= 12);
    if (/[^\p{L}\d]/u.test(pw) || (/\p{Lu}/u.test(pw) && /\p{Ll}/u.test(pw))) score += 1;
    return Math.min(score, 4);
  }
  function updatePasswordUi() {
    const pw = form.password.value, checks = passwordChecks(pw, form.username.value.trim());
    document.querySelectorAll("#password-rules li").forEach(li => li.classList.toggle("ok", !!pw && checks[li.dataset.rule]));
    $("meter").dataset.score = String(passwordScore(pw, checks));
    return checks;
  }

  const NAME_RE = /^[\p{L}]+(?:(?:[ '’-]|\. ?)[\p{L}]+)*\.?$/u;
  const LOGIN_RE = /^[a-z0-9][a-z0-9._-]{2,31}$/;
  function validateRegister() {
    const v = {
      full_name: form.full_name.value.trim().replace(/\s+/g, " "),
      username: form.username.value.trim().toLowerCase(),
      phone: form.phone.value.trim(),
      password: form.password.value,
      role: form.role.value,
    };
    const errors = {};
    if (v.full_name.length < 2) errors.full_name = "Укажите имя и фамилию";
    else if (!NAME_RE.test(v.full_name)) errors.full_name = "Только буквы, пробел, дефис и апостроф";
    if (!LOGIN_RE.test(v.username)) errors.username = v.username.length < 3 ? "Не короче 3 символов" : "Латиница, цифры, точка, дефис и _";
    const digits = v.phone.replace(/\D/g, "");
    if (v.phone && (digits.length < 10 || digits.length > 15 || /[^\d\s()+\-]/.test(v.phone))) errors.phone = "Номер в формате +7 7XX XXX XX XX";
    const checks = passwordChecks(v.password, v.username);
    if (!checks.length) errors.password = "Не короче 8 символов";
    else if (!checks.letter || !checks.digit) errors.password = "Нужны буква и цифра";
    else if (!checks.login) errors.password = "Пароль не должен содержать логин";
    else if (COMMON.includes(v.password.toLowerCase())) errors.password = "Слишком простой пароль";
    if (form.password2.value !== v.password) errors.password2 = "Пароли не совпадают";
    if (!["florist", "manager", "admin"].includes(v.role)) errors.role = "Выберите роль";
    if (!v.phone) delete v.phone;
    return { values: v, errors };
  }

  async function initRegister() {
    let firstUser = false;
    try {
      const setup = await Session.api("/api/auth/setup", { noRetry: true });
      const note = $("setupNote");
      if (setup.first_user && setup.local) {
        firstUser = true;
        note.className = "note info";
        note.textContent = "👑 Вы первый сотрудник: учётная запись сразу станет администратором. Остальных вы подтвердите сами.";
        form.querySelectorAll('[name="role"]').forEach(r => { r.checked = r.value === "admin"; r.disabled = r.value !== "admin"; });
        $("submit").textContent = "Создать администратора";
      } else if (setup.first_user) {
        note.className = "note warn";
        note.textContent = "Администратора ещё нет. Первую учётную запись создают на компьютере магазина (http://127.0.0.1) или командой python -m flowercheck.users create-admin.";
      } else {
        note.className = "note";
        note.textContent = "ℹ️ После отправки заявку подтвердит администратор — тогда можно будет войти.";
      }
    } catch {}

    form.password.addEventListener("input", updatePasswordUi);
    form.username.addEventListener("input", updatePasswordUi);
    // ошибка поля исчезает, как только его начали исправлять
    form.addEventListener("input", e => { if (e.target.name) setError(e.target.name, ""); });

    form.addEventListener("submit", async e => {
      e.preventDefault();
      clearErrors();
      updatePasswordUi();
      const { values, errors } = validateRegister();
      if (Object.keys(errors).length) {
        Object.entries(errors).forEach(([k, m]) => setError(k, m));
        return form.querySelector('[aria-invalid="true"]')?.focus();
      }
      const label = firstUser ? "Создать администратора" : "Отправить заявку";
      busy(true, "Отправляем…");
      try {
        const res = await Session.api("/api/auth/register", { method: "POST", body: values, noRetry: true });
        if (res.status === "active") return location.replace("/");
        $("doneText").textContent = `${values.full_name}, заявка на роль «${{ florist: "Флорист", manager: "Менеджер", admin: "Администратор" }[values.role]}» у администратора. Как только он подтвердит доступ, войдите с логином ${values.username}.`;
        $("formCard").hidden = true;
        $("doneCard").hidden = false;
      } catch (err) {
        busy(false, label);
        showServerErrors(err);
      }
    });
  }

  (isRegister ? initRegister : initLogin)();
})();
