/* Светлая и тёмная тема. Подключается в <head> без defer, чтобы страница не мигала чужими цветами.
 * По умолчанию — светлая; выбор хранится в браузере. */
const Theme = (() => {
  let current = "light";
  try { if (localStorage.getItem("fc.theme") === "dark") current = "dark"; } catch {}
  document.documentElement.dataset.theme = current;

  function set(next) {
    current = next;
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("fc.theme", next); } catch {}
    document.querySelectorAll(".theme button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.theme === next)));
  }

  /* переключатель «Светлая / Тёмная»; функцию перевода передаёт вызывающий: i18n.js строит переключатель, пока сам ещё загружается */
  function switcher(t) {
    const box = document.createElement("div");
    box.className = "lang theme";
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", t("theme"));
    for (const name of ["light", "dark"]) {
      const b = document.createElement("button");
      b.type = "button"; b.dataset.theme = name; b.textContent = t("theme." + name);
      b.setAttribute("aria-pressed", String(name === current));
      b.addEventListener("click", () => set(name));
      box.append(b);
    }
    return box;
  }

  return { switcher };
})();
