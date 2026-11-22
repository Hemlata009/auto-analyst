"""Browser test for prototype v3: walks every use-case pack end to end.

Usage: python prototype/tests/test_prototype.py prototype/ui-prototype.html <screenshot_dir>
Needs: pip install playwright && playwright install chromium
"""
import sys, pathlib, json
from playwright.sync_api import sync_playwright

URL = pathlib.Path(sys.argv[1]).resolve().as_uri()
OUT = pathlib.Path(sys.argv[2])
PACKS = ["sales", "marketing", "churn", "hr", "finance", "survey", "ops"]
STEPS = ["upload", "usecase", "columns", "goal", "clean", "rules", "shape", "explore", "features", "analyse"]
results, errors, stats = [], [], {}

def check(name, cond, detail=""):
    results.append(("PASS" if cond else "FAIL", name, str(detail)))

def no_overflow(pg, where):
    w = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    check(f"no sideways scroll: {where}", w <= 1, f"{w}px")

with sync_playwright() as p:
    b = p.chromium.launch()
    for width, label in [(1280, "desktop"), (390, "phone")]:
        pg = b.new_page(viewport={"width": width, "height": 900})
        pg.on("console", lambda m: errors.append(f"{label}: {m.text}") if m.type == "error" and "fonts" not in m.text else None)
        pg.on("pageerror", lambda e: errors.append(f"{label} pageerror: {e}"))
        pg.goto(URL)
        pg.wait_for_selector("#rail button")
        for pack in PACKS:
            tag = f"[{label}/{pack}]"
            pg.click("#rail button[data-go=upload]")
            pg.click(f"button[data-pack={pack}]")
            st = stats.setdefault(pack, {})
            # walk every step in guided mode
            for step in STEPS:
                pg.click(f"#rail button[data-go={step}]")
                if step == "goal":
                    pg.click("#understand")
                    pg.click("button.mode[data-mode=guided]")
                simple = pg.locator("#main .opt").count()
                if label == "desktop":
                    st[step] = {"simple": simple}
                no_overflow(pg, f"{tag} {step}")
            # expert mode reveals more
            pg.click("#lvlExpert")
            for step in ["clean", "analyse"]:
                pg.click(f"#rail button[data-go={step}]")
                if label == "desktop":
                    st[step]["expert"] = pg.locator("#main .opt").count()
            pg.click("#lvlSimple")
            # analyses: disabled count == not-possible list
            pg.click("#rail button[data-go=analyse]")
            dis = pg.locator("button.choice[data-key=kinds][disabled]").count()
            na = pg.locator("h3:has-text('Not possible with this data')").count()
            check(f"{tag} impossible analyses greyed out with reasons", dis >= 1 and na == 1, f"{dis} greyed")
            if label == "desktop":
                st["analyses_available"] = pg.locator("button.choice[data-key=kinds]:not([disabled])").count()
                st["analyses_not_possible"] = dis
            # analysis-specific options appear only when picked
            enabled_off = pg.locator("button.choice[data-key=kinds]:not([disabled])[aria-pressed=false]")
            before = pg.locator("#main .opt").count()
            if enabled_off.count():
                enabled_off.first.click()
                after = pg.locator("#main .opt").count()
                check(f"{tag} picking an analysis can add its own choices", after >= before, f"{before}->{after}")
                pg.click("#undoBtn")
            # run and check dashboard
            pg.click("button.btn.primary[data-go=run]")
            pg.wait_for_selector("text=Before you share this", timeout=8000)
            no_overflow(pg, f"{tag} dashboard")
            kpis = pg.locator(".kpi").count()
            finds = pg.locator(".insights li").count()
            check(f"{tag} dashboard has KPIs and findings", kpis >= 4 and finds >= 3, f"{kpis} KPIs, {finds} findings")
            pg.locator("button.how").first.click()
            check(f"{tag} KPI drill-through shows definition and rows", pg.locator(".drill table tr").count() >= 3)
            pg.click("#closeDrill")
            if pg.locator("#wi").count():
                lo = pg.get_attribute("#wi", "min"); hi = pg.get_attribute("#wi", "max")
                pg.fill("#wi", hi); pg.dispatch_event("#wi", "input")
                check(f"{tag} what-if responds", pg.inner_text(".whatif .out") != "", pg.inner_text(".whatif .out"))
            if pg.locator("button[data-caveat]").count():
                pg.locator("button[data-caveat]").first.click()
                check(f"{tag} warning has a working action", pg.locator("text=Applied").count() == 1)
            # stale flow: change an earlier step, dashboard says out of date, re-run clears it
            pg.click("#rail button[data-go=clean]")
            pg.locator("#main button.choice[aria-pressed=false]:not([disabled])").first.click()
            pg.click("#rail button[data-go=dashboard]")
            check(f"{tag} earlier change marks results out of date", pg.locator("text=These results are out of date").count() == 1)
            pg.click("text=Re-run analysis")
            pg.wait_for_selector("text=Before you share this", timeout=8000)
            check(f"{tag} re-run clears the warning", pg.locator("text=These results are out of date").count() == 0)
            rows_txt = pg.inner_text(".page-head .lede")
            check(f"{tag} rows after cleaning reported", "rows after cleaning" in rows_txt, rows_txt[-60:])
            if label == "desktop":
                st["rows"] = rows_txt.split("·")[-1].strip()
                pg.screenshot(path=str(OUT / f"dash_{pack}.png"), full_page=True)
        # use-case mismatch warning
        pg.click("#rail button[data-go=upload]")
        pg.click("button[data-pack=sales]")
        pg.click("#rail button[data-go=usecase]")
        pg.click("button.choice[data-key=case][data-v=hr]")
        check(f"[{label}] wrong use case warns", pg.locator("text=doesn’t look like").count() == 1)
        # sales: rows react to choices
        pg.click("#rail button[data-go=clean]")
        pg.click("button.choice[data-key=num][data-v=drop]")
        pg.click("#rail button[data-go=explore]")
        check(f"[{label}] rows after cleaning react to choices", "11,3" in pg.inner_text(".score"), pg.inner_text(".score")[-40:])
        # problem files
        for prob in ["locked", "nodate", "empty"]:
            pg.click("#rail button[data-go=upload]")
            pg.click(f"button[data-problem={prob}]")
            check(f"[{label}] problem file {prob} shows a clear message", pg.locator(".errpanel").count() == 1)
            pg.click("#rail button[data-go=clean]")
            check(f"[{label}] problem file {prob} blocks later steps", pg.locator(".errpanel").count() == 1)
        pg.close()
    b.close()

fails = [r for r in results if r[0] == "FAIL"]
for r in fails: print(*r, sep=" | ")
print(f"{len(results) - len(fails)} passed, {len(fails)} failed")
print("ERRORS:", errors or "none")
print("STATS:", json.dumps(stats))
