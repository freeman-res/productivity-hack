from playwright.sync_api import sync_playwright
from pathlib import Path
import subprocess, sys, os, tempfile

os.chdir(Path(__file__).resolve().parents[1])
tmp = tempfile.TemporaryDirectory()
out = Path(tmp.name)

s = subprocess.Popen(
    [sys.executable, "-B", "-u", "backend/server.py", "--bundled", "--no-browser"],
    stdout=subprocess.PIPE,
    text=True,
    stderr=subprocess.DEVNULL,
)
try:
    while True:
        line = s.stdout.readline()
        if not line:
            raise ValueError("server failed")
        if "http://" in line:
            url = line.split()[0]
            break
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        p = b.new_page(viewport={"width": 1440, "height": 955})
        p.set_default_timeout(6000)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on(
            "response",
            lambda r: (
                errors.append(str(r.status) + " " + r.url)
                if r.status >= 400 and r.status != 422
                else None
            ),
        )

        def widths():
            assert p.evaluate(
                "() => Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)<=window.innerWidth+1"
            )

        def shot(name):
            p.screenshot(path=str(out / (name + ".png")))

        p.goto(url + "?district=70504000&crop=wheat")
        p.locator(".weather-values").wait_for()
        p.locator(".weather summary").click()
        p.locator(".drought summary").click()
        p.get_by_text("Как получен прогноз").click()
        print(
            p.locator(".weather").inner_text()[:480],
            p.locator(".drought").inner_text()[:140],
        )
        widths()
        p.evaluate("window.scrollTo(0,0)")
        shot("overview")
        p.locator(".timeline select").select_option("650")
        p.locator(".timeline button").first.click()
        p.wait_for_function(
            'document.querySelector(".time-track strong").innerText.includes("2013")'
        )
        p.locator(".timeline button").first.click()
        y = p.locator(".time-track strong").inner_text()
        p.wait_for_timeout(900)
        assert p.locator(".time-track strong").inner_text() == y
        domain = p.locator(".map-legend").inner_text()
        p.get_by_label("Год", exact=True).select_option("2024")
        assert domain == p.locator(".map-legend").inner_text()
        p.get_by_text("Точка Серии IV", exact=False).first.wait_for()
        p.locator(".timeline button").last.click()
        p.locator(".tab").filter(has_text="Проверка прогноза").click()
        p.locator(".weather-check").wait_for()
        print(p.locator(".weather-check").inner_text()[:260])
        p.locator(".tab").filter(has_text="План хозяйства").click()
        p.locator(".totals").wait_for()
        p.evaluate("window.scrollTo(0,0)")
        shot("plan")
        print(p.locator(".totals").inner_text())
        p.locator(".potato input").first.fill("65")
        p.get_by_text("Площадь культур превышает доступную площадь").wait_for()
        p.locator(".potato input").first.fill("30,5")
        p.locator(".totals").wait_for()
        p.get_by_text("Сохранить вариант").click()
        p.locator(".potato input").first.fill("32")
        p.locator(".totals").wait_for()
        p.get_by_text("Сохранить вариант").click()
        p.reload()
        p.get_by_text("Открыть", exact=True).first.click()
        assert p.locator(".potato input").first.input_value() == "30,5"
        p.locator(".totals").wait_for()
        with p.expect_download() as e:
            p.get_by_text("Экспорт CSV").click()
        assert (
            len(Path(e.value.path()).read_text(encoding="utf-8-sig").splitlines()) == 4
        )
        p.pdf(path=str(out / "plan.pdf"), format="A4", prefer_css_page_size=True)
        p.get_by_text("Удалить", exact=True).first.click()
        assert p.get_by_text("Удалить", exact=True).count() == 1
        p.set_viewport_size({"width": 390, "height": 860})
        p.wait_for_timeout(300)
        widths()
        shot("plan_mobile")
        for tab in [
            "Обзор",
            "Проверка прогноза",
            "Сравнение",
            "О методике",
            "Калькуляторы",
        ]:
            p.locator(".tab").filter(has_text=tab).click()
            p.wait_for_timeout(350)
            print(tab)
            widths()
            if tab == "Обзор":
                shot("mobile")
        frame = p.frame_locator("iframe")
        frame.locator("[data-tab=money]").click()
        frame.locator("#example").click()
        frame.locator("#report").get_by_text("Экономика хозяйства").wait_for(
            state="attached"
        )
        print("ERRORS", errors)
        assert not errors
        b.close()
finally:
    s.terminate()
    s.wait(timeout=10)
    tmp.cleanup()
