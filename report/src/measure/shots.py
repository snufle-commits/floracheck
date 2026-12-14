"""Скриншоты веб-панели на демо-базе (локальный сервер 127.0.0.1:8090, тестовые учётные записи)."""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

S = Path(sys.argv[1])
OUT = S / "png"
OUT.mkdir(exist_ok=True)
PW = json.loads((S / "creds.json").read_text(encoding="utf-8"))["password"]
BASE = "http://127.0.0.1:8090"
only = set(sys.argv[2:])


def login(page, user):
    page.goto(BASE + "/login")
    page.wait_for_selector("#username")
    page.fill("#username", user)
    page.fill("#password", PW)
    page.click("#submit")
    page.wait_for_url(lambda u: "/login" not in u, timeout=15000)
    page.wait_for_timeout(2500)


with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)

    def ctx(w=1440, h=900, mobile=False):
        return b.new_context(viewport={"width": w, "height": h}, device_scale_factor=1.5,
                             locale="ru-RU", is_mobile=mobile, has_touch=mobile)

    if not only or "login" in only:
        c = ctx(1280, 760)
        pg = c.new_page()
        pg.goto(BASE + "/login")
        pg.wait_for_selector("#username")
        pg.wait_for_timeout(800)
        pg.fill("#username", "olga")
        pg.screenshot(path=str(OUT / "login.png"))
        pg.goto(BASE + "/register")
        pg.wait_for_timeout(1200)
        pg.screenshot(path=str(OUT / "register.png"), full_page=True)
        c.close()

    if not only or "manager" in only:
        c = ctx()
        pg = c.new_page()
        login(pg, "admin")
        pg.select_option("#period", index=2) if pg.locator("#period option").count() > 2 else None
        pg.wait_for_timeout(2500)
        pg.screenshot(path=str(OUT / "dash_top.png"))
        pg.locator("#daysChart").scroll_into_view_if_needed()
        pg.wait_for_timeout(800)
        pg.screenshot(path=str(OUT / "dash_charts.png"))
        pg.locator("#hoursChart").scroll_into_view_if_needed()
        pg.wait_for_timeout(800)
        pg.screenshot(path=str(OUT / "dash_hours.png"))
        pg.locator("#rows").scroll_into_view_if_needed()
        pg.wait_for_timeout(800)
        pg.screenshot(path=str(OUT / "dash_orders.png"))
        pg.locator("#rows tr").first.click()
        pg.wait_for_timeout(1500)
        pg.screenshot(path=str(OUT / "order_card.png"))
        pg.goto(BASE + "/board")
        pg.wait_for_timeout(2500)
        pg.screenshot(path=str(OUT / "board.png"))
        pg.goto(BASE + "/admin/users")
        pg.wait_for_timeout(2000)
        pg.screenshot(path=str(OUT / "users.png"))
        c.close()

    if not only or "florist" in only:
        c = ctx()
        pg = c.new_page()
        login(pg, "olga")
        pg.wait_for_timeout(1500)
        pg.screenshot(path=str(OUT / "florist.png"))
        c.close()

    if not only or "mobile" in only:
        c = ctx(390, 844, mobile=True)
        pg = c.new_page()
        login(pg, "olga")
        pg.goto(BASE + "/board")
        pg.wait_for_timeout(2000)
        pg.screenshot(path=str(OUT / "mobile_board.png"))
        c.close()

    if "ai" in only:
        c = ctx(1440, 1100)
        pg = c.new_page()
        login(pg, "manager")
        pg.click("#aiRun")
        import time as _t
        t0 = _t.time()
        while _t.time() - t0 < 600:
            pg.wait_for_timeout(2000)
            if len(pg.locator("#aiOut").inner_text()) > 400 and pg.locator("#aiRun").is_enabled():
                break
        pg.wait_for_timeout(1500)
        pg.locator("#aiCard").screenshot(path=str(OUT / "ai.png"))
        (S / "ai_text.txt").write_text(pg.locator("#aiOut").inner_text(), encoding="utf-8")
        c.close()
    b.close()
print("ok")
