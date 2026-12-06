#!/usr/bin/env python3
"""Hard-day checks for the handbook. Run from the repo root:  python3 tests/solid.py
Needs the same Python Playwright with Chromium as tests/run.py.

tests/run.py checks that everything works. This checks that nothing breaks on a bad day:
  A. a brand-new phone: every page opens with no saved data at all
  B. damaged saved data (cut off, null, a number, the wrong shape) in every jpb- key: the app still opens every page,
     and damaged jobs are set aside, never thrown away
  C. a full phone: a job or setting that can't save says so on screen, and nothing crashes
  D. no signal: once opened, every page, My jobs and the fonts work offline from the app's own cache
Unlike run.py this serves the folder on a real local web address (127.0.0.1), because the offline cache only runs there.
Exit code 0 = all passed. Not part of the app: the app never downloads this folder."""
import functools, http.server, json, re, sys, threading, pathlib
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}/"
FAILS = []
def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok: FAILS.append(what)

src = (ROOT / "index.html").read_text(encoding="utf-8") + (ROOT / "jobs.js").read_text(encoding="utf-8")
KEYS = sorted(set(re.findall(r"""["'`](jpb-[a-z0-9-]+)["'`]""", src)) - {"jpb-", "jpb-snap", "jpb-files"})
PAGES_JS = "Object.entries(GROUPS).flatMap(([g,v])=>v.map(x=>g+'/'+x[0]))"
SAMPLE = {"jobs": [{"id": "j1", "made": 1, "name": "Test Lot 12", "a": "123 Pretend St", "city": "Lehi", "st": "open", "log": [], "t": 1, "insp": [], "hrs": [], "punch": [], "xs": [], "tags": []}], "people": [], "builders": [], "subs": []}

with sync_playwright() as pw:
    br = pw.chromium.launch()
    def fresh(sw="allow", init=None):
        ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, service_workers=sw)
        if init: ctx.add_init_script(init)
        pg = ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200]))
        return ctx, pg
    def open_book(pg):
        pg.goto(BASE + "index.html"); pg.wait_for_load_state("load")
        pg.evaluate("()=>{const d=document.getElementById('terms-dlg'); if(d&&d.open) document.getElementById('terms-ok').click()}")
        pg.wait_for_timeout(2500)
    def walk(pg):
        empty = []
        for p in pg.evaluate(PAGES_JS):
            pg.evaluate(f"location.hash='#{p}'"); pg.wait_for_timeout(40)
            if not pg.evaluate("[...document.querySelectorAll('.book > section[data-sec]')].some(s=>!s.hidden)"): empty.append(p)
        return empty
    def app_errs(pg): return pg.errs + pg.evaluate("(window.jpbErrs||[]).map(String)")

    print("A. First install on a brand-new phone")
    ctx, pg = fresh(); open_book(pg); e = walk(pg)
    check(not e and not app_errs(pg), f"every page opens, no errors{(': ' + str(app_errs(pg)[:3])) if app_errs(pg) else ''}{(' empty: ' + str(e)) if e else ''}")
    ctx.close()

    print(f"B. Damaged saved data ({len(KEYS)} saved keys, 4 kinds of damage each)")
    for label, bad in [("cut-off text", "{\"half"), ("the word null", "null"), ("a bare number", "12"), ("wrong shape", "{\"jobs\":7,\"people\":\"x\",\"a\":[1]}")]:
        init = "if(!sessionStorage.d){sessionStorage.d=1;for(const k of %s)localStorage.setItem(k,%s)}" % (json.dumps(KEYS), json.dumps(bad))
        ctx, pg = fresh(sw="block", init=init); open_book(pg); e = walk(pg)
        for h in ["mine/jobs", "mine/notes", "home/home"]: pg.evaluate(f"location.hash='#{h}'"); pg.wait_for_timeout(300)
        er = app_errs(pg)
        check(not e and not er, f"{label}: app still opens every page{(' errors: ' + str(er[:3])) if er else ''}{(' empty: ' + str(e)) if e else ''}")
        if label == "cut-off text":
            kept = pg.evaluate("localStorage.getItem('jpb-jobs-unreadable')")
            now = pg.evaluate("localStorage.getItem('jpb-jobs')")
            check(kept == bad or now == bad, "damaged jobs are kept aside, not thrown away")
        ctx.close()

    print("C. A full phone (saving fails)")
    init = ("if(!sessionStorage.f){sessionStorage.f=1;localStorage.setItem('jpb-jobs',%s)}"
            "window.addEventListener('load',()=>setTimeout(()=>{const o=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(String(k).startsWith('jpb-'))throw new DOMException('full','QuotaExceededError');return o.call(this,k,v)}},2600))") % json.dumps(json.dumps(SAMPLE))
    ctx, pg = fresh(sw="block", init=init); open_book(pg)
    pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(500)
    for p in pg.evaluate(PAGES_JS)[:12]: pg.evaluate(f"location.hash='#{p}'"); pg.wait_for_timeout(40)
    pg.evaluate("location.hash='#mine/jobs'"); any(pg.evaluate("typeof window.jbTplPut") == "function" or pg.wait_for_timeout(300) for _ in range(50))
    pg.evaluate("window.jbTplPut('under', ['test item'])"); pg.wait_for_timeout(400)
    jobs_warn = pg.evaluate("document.body.innerText.includes(\"Jobs didn't save\")")
    pg.evaluate("storeFullT = 0; store.set('jpb-tape', {x: 1})"); pg.wait_for_timeout(400)
    set_warn = pg.evaluate("document.body.innerText.includes(\"That didn't save\")")
    check(jobs_warn, "saving a job on a full phone shows 'Jobs didn't save'")
    check(set_warn, "saving a setting on a full phone shows 'That didn't save'")
    check(not pg.errs, "a full phone never crashes the app" + (f": {pg.errs[:3]}" if pg.errs else ""))
    ctx.close()

    print("D. No signal (after the app was opened once)")
    ctx, pg = fresh(sw="allow"); open_book(pg)
    ready = pg.evaluate("navigator.serviceWorker ? Promise.race([navigator.serviceWorker.ready.then(()=>true), new Promise(r=>setTimeout(()=>r(false), 15000))]) : false")
    pg.wait_for_timeout(4000)
    caches = pg.evaluate("caches.keys()")
    check(ready, f"offline cache installs ({', '.join(caches)})")
    if not ready:   # no cache means the offline checks below could only time out
        ctx.close(); br.close(); srv.shutdown(); print(f"\n{len(FAILS)} FAILED"); sys.exit(1)
    ctx.set_offline(True)
    pg.reload(); pg.wait_for_load_state("load"); pg.wait_for_timeout(2500)
    e = walk(pg)
    jobs_ok = pg.evaluate("typeof window.jbReset === 'function'")
    fonts = pg.evaluate("document.fonts.check('16px \"Barlow\"') || [...document.fonts].some(f=>f.status==='loaded')")
    check(not e and jobs_ok, f"with no signal every page and My jobs still open{(' empty: ' + str(e)) if e else ''}{'' if jobs_ok else ' (jobs.js missing)'}")
    check(fonts, "fonts still load with no signal")
    check(not app_errs(pg), "no errors offline" + (f": {app_errs(pg)[:3]}" if app_errs(pg) else ""))
    ctx.close()
    br.close()

srv.shutdown()
print("\nALL PASSED" if not FAILS else f"\n{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
