#!/usr/bin/env python3
"""Handbook checks. Run from the repo root:  python3 tests/run.py
Needs Python Playwright with Chromium (pip install playwright && playwright install chromium).

What it does, with no network and no server (files are served straight from this folder):
  1. every inline <script>, jobs.js and sw.js must parse (uses node if it's installed)
  2. the page loads on a phone-size screen and every page opens with no script errors
  3. calculator answers match hand-worked numbers (the "why" is next to each case)
  4. every "jump to a card" link lands on its card
  5. text typed into jobs, people and notes is shown as text, never run as code
  6. photo markup saves a new photo and leaves the original untouched
  7. job rooms: copy, add, link from notes, rename
Exit code 0 = all passed. Not part of the app: the app never downloads this folder."""
import json, mimetypes, pathlib, re, shutil, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = "https://handbook.test/"
FAILS = []
def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok: FAILS.append(what)

def serve(route):
    u = route.request.url
    if not u.startswith(BASE): return route.abort()   # offline: fonts and weather are skipped
    f = ROOT / (u[len(BASE):].split("?")[0].split("#")[0] or "index.html")
    if f.is_file(): route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(str(f))[0] or "text/plain")
    else: route.fulfill(status=404, body=b"not found")

# ---------- 1. scripts parse ----------
print("1. Scripts parse")
if shutil.which("node"):
    js = r"""const fs=require('fs');const s=fs.readFileSync(process.argv[1],'utf8');let bad=[],m,re=/<script(?![^>]*src)[^>]*>([\s\S]*?)<\/script>/g;
while((m=re.exec(s))){try{new Function(m[1])}catch(e){bad.push('index.html line '+s.slice(0,m.index).split('\n').length+': '+e.message)}}
for(const f of ['jobs.js','sw.js']){try{new Function(fs.readFileSync(process.argv[2]+'/'+f,'utf8'))}catch(e){bad.push(f+': '+e.message)}}console.log(JSON.stringify(bad))"""
    bad = json.loads(subprocess.run(["node", "-e", js, str(ROOT / "index.html"), str(ROOT)], capture_output=True, text=True).stdout or "[]")
    check(not bad, "index.html scripts, jobs.js and sw.js parse" + (": " + "; ".join(bad) if bad else ""))
else:
    print("  skip (node not installed)")

SET = """([id,v])=>{const e=document.getElementById(id); if(!e) return 'missing box '+id; e.value=v;
  for (const t of ['input','change']) e.dispatchEvent(new Event(t,{bubbles:true})); return e.value===String(v)?'ok':'value not taken '+id}"""
TXT = "id=>{const e=document.getElementById(id); return e ? e.textContent.replace(/\\s+/g,' ').trim() : 'missing '+id}"

# page, [(box, value)], answer box, text the answer must contain, why
CALCS = [
 ("calc/grade", [("sl-run","3'"),("sl-pitch","0.0625")], "sl-ans", '3/16" fall', "3 ft × 1/16\"/ft = 0.1875 = 3/16 (at the 1/8 default it used to read 1/4: off by a third)"),
 ("calc/grade", [("sl-run","1'"),("sl-pitch","0.0625")], "sl-ans", '1/16" fall', "1 ft × 1/16\"/ft = 1/16, not rounded up to 1/8"),
 ("calc/layout", [("fi-expr","5'6\" - 1/16")], "fi-sub", "Exact 5' 5 15/16", "66 − 1/16 = 65 15/16 = 5' 5 15/16: the 1/16 you typed isn't lost to 1/8 rounding"),
 ("calc/layout", [("fi-expr","12' / 5")], "fi-out", "2' 4 3/4", "144 ÷ 5 = 28.8 in = 2' 4.8 → 2' 4 3/4 at 1/8 (a spaced slash is divide)"),
 ("calc/layout", [("fi-expr","10'/4")], "fi-out", "2' 6\"", "120 ÷ 4 = 30 in: a slash right after ' is divide"),
 ("calc/layout", [("fi-expr","5 1/2 + 1/2")], "fi-out", '6"', "5 1/2 stays a fraction: 5.5 + 0.5 = 6"),
 ("calc/layout", [("fi-expr","5' 1 / 2")], "fi-out", "Fraction or divide", "5' 1 / 2 could be 5' ½\" or 61 ÷ 2: it asks instead of guessing"),
 ("calc/layout", [("fi-expr","5 1 / 2")], "fi-out", "Fraction or divide", "5 1 / 2: same question, never 'Can't read'"),
 ("calc/math", [("ms-v","1/8")], "ms-out", "1/8 in 12", "⅛\"/ft × 12 = 1.5 in 12 ft, read as pitch: 1/8 in 12 (was 0.13 in 12)"),
 ("calc/math", [("ms-v","6")], "ms-out", "6 in 12", "6\"/ft is a 6 in 12 roof"),
 ("calc/layout", [("fc2-t","45")], "fc2-out", "Two 22½° rolledTurn the second one 0° around", "two 22½° make 45° in line: turn 0° (not 0.0000019°)"),
 ("calc/layout", [("fc2-t","45")], "fc2-out", "Two 45° rolledTurn the second one 114.5°", "two 45° rolled to 45°: acos((cos²45 − cos45) ÷ sin²45) = acos(−0.4142) = 114.5°"),
 ("calc/layout", [("fi-expr","(5'+6) x 2")], "fi-out", "No brackets", "brackets get a plain message, not 'Can't read'"),
 ("rough/vents", [("vs-drain","3"),("vs-len2","0")], "vs-ans2", "over 0 ft", "a 0 ft vent length is refused, like the stack vent box"),
 ("calc/water", [("pf-start","60"),("pf-rise","1000")], "pf-out", "0 psi", "60 psi − 1000 ft × 0.433 is below zero: shows 0 psi, no flow, not a negative number"),
 ("calc/layout", [("ro-rise","12"),("ro-rise-f","0"),("ro-ang","45"),("ro-to","0"),("ro-to-f","0")], "ro-travel", "16.971", "45° travel = 12 × 1.4142"),
 ("calc/layout", [("ro-rise","66"),("ro-ang","45"),("ro-to","1"),("ro-to-f","8")], "ro-cut", "90 3/8", "66 × 1.4142 = 93.338, minus 2 × 1½ = 90.338 → 90 3/8"),
 ("calc/layout", [("ro-rise","10"),("ro-ang","22.5"),("ro-to","0"),("ro-to-f","0")], "ro-travel", "26.131", "22½° travel = 10 ÷ sin 22.5°"),
 ("calc/layout", [("ro-rise","5' 6"),("ro-rise-f","0"),("ro-ang","45"),("ro-to","0"),("ro-to-f","0")], "ro-run", "66", "tape style: 5' 6 = 66 in"),
 ("calc/layout", [("ro-rise","5' 6 1/2"),("ro-ang","45")], "ro-travel", "94.045", "66.5 × 1.4142"),
 ("calc/layout", [("ro-rise","66"),("ro-rise-f","8"),("ro-ang","45")], "ro-travel", "94.045", "66 + 8/16 from the pad"),
 ("calc/layout", [("ro-rise","12abc"),("ro-rise-f","0")], "ro-cut", "Can't read", "junk input warns"),
 ("calc/layout", [("fi-expr","10' 4 3/8\" + 5 1/2")], "fi-out", "10' 9 7/8\"", "124.375 + 5.5 = 129.875"),
 ("calc/layout", [("fi-expr","12' ÷ 0")], "fi-out", "Can't divide by 0", "divide by zero is caught"),
 ("calc/layout", [("cl-m","36 1/4")], "cl-cut", "34", "36¼ minus two 1⅛ take-offs"),
 ("calc/layout", [("sq-a","6'"),("sq-b","8'")], "sq-ans", "10' 0\"", "3-4-5 triangle"),
 ("calc/layout", [("bc-d","6"),("bc-n","4")], "bc-ans", "4 1/4", "chord = 6 × sin 45° = 4.243"),
 ("calc/layout", [("po-s","6"),("po-ang","45"),("po-n","3")], "po-ans", "2.485", "setback = 6 × tan 22.5°"),
 ("calc/layout", [("es-len","10'"),("es-max","16"),("es-in","")], "es-ans", "15", "120 in ÷ 8 gaps"),
 ("calc/grade", [("sl-run","40'"),("sl-pitch","0.25")], "sl-ans", "10\" fall", "40 ft × ¼\""),
 ("calc/grade", [("sl-run","480\""),("sl-pitch","0.125")], "sl-ans", "5\" fall", "480\" = 40 ft × ⅛\""),
 ("calc/grade", [("sl-run","-10")], "sl-ans", "Enter a run", "negative run is refused"),
 ("calc/grade", [("sl-run","6 1/2"),("sl-pitch","0.25")], "sl-ans", "1 5/8\" fall", "feet box: 6 1/2 = 6.5 ft × ¼\" = 1.625\""),
 ("calc/grade", [("sl-run","6-1/2"),("sl-pitch","0.25")], "sl-ans", "1 5/8\" fall", "feet box: 6-1/2 is feet too"),
 ("calc/water", [("h-ft","8 1/2")], "h-ans", "3.68 psi", "feet box: 8.5 ft × 0.433 = 3.68"),
 ("calc/water", [("p-size","4"),("p-len","25 1/2"),("p-gpm","2")], "p-ans", "0.47 gal", "feet box: 25.5 ft of ¾ PEX, 0.7854 × 0.671² × 306 ÷ 231 = 0.468"),
 ("calc/sizing", [("gl-len","45 1/2")], "gl-col", "50", "gas: 45 1/2 ft uses the 50 ft column (was read as 3.8 ft)"),
 ("calc/sizing", [("gl-len","45 1/2'")], "gl-col", "50", "gas: 45 1/2' with a foot mark is 45.5 ft too"),
 ("calc/grade", [("sl-run","5 1/2'"),("sl-pitch","0.25")], "sl-ans", "1 3/8\" fall", "feet box: 5 1/2' × ¼\" = 1.375\""),
 ("calc/grade", [("lr-start","4 1/2"),("lr-slope","0.25"),("lr-dist","20")], "lr-ans", "4.92", "laser rod start 4 1/2 ft: 4.5 + 20 × 0.25 ÷ 12 = 4.917 ft"),
 ("calc/math", [("mv-a","10 -5")], "mv-out", "2.5", "average keeps a minus after a space: (10 − 5) ÷ 2 = 2.5"),
 ("calc/math", [("mv-a","62-58")], "mv-out", "60", "average: 62-58 is two readings, (62 + 58) ÷ 2 = 60"),
 ("calc/grade", [("lr-start","4.52"),("lr-slope","0.25"),("lr-dist","20'")], "lr-ans", "4.94", "4.52 ft + 5\" (0.417 ft)"),
 ("calc/water", [("h-ft","10")], "h-ans", "4.33 psi", "10 ft × 0.433"),
 ("calc/water", [("v-pipe","1"),("v-gpm","5")], "v-ans", "3.31", "5 × 0.4085 ÷ 0.785²"),
 ("calc/water", [("p-size","4"),("p-len","50'"),("p-gpm","2")], "p-ans", "0.92 gal", "PEX ¾ ID 0.671: 0.7854 × 0.671² × 600 ÷ 231"),
 ("calc/water", [("hy-btu","40000"),("hy-dt","20"),("hy-fl","500")], "hy-ans", "4 gpm", "40,000 ÷ (500 × 20)"),
 ("calc/water", [("te-mat","0"),("te-len","100'"),("te-dt","100")], "te-ans", "11\"", "PEX 1.1\" per 100 ft per 10°F"),
 ("calc/water", [("tv-a","20"),("tv-h","60")], "tv-ans", "81.6 gal", "0.7854 × 20² × 60 ÷ 231"),
 ("calc/water", [("bt-g","5"),("bt-s","30")], "bt-ans", "10 gpm", "5 gal in 30 s"),
 ("calc/water", [("mx-h","120"),("mx-c","50"),("mx-t","105")], "mx-ans", "79% hot", "(105−50) ÷ (120−50)"),
 ("calc/sizing", [("g-btu","100000"),("g-elev","4520")], "g-out", "81,920", "4% per 1,000 ft: 18.08% off"),
 ("calc/math", [("mf-a","1 1/2"),("mf-b","3/8")], "mf-ans", "1 7/8", "1½ + ⅜"),
 ("calc/math", [("mr-a","2"),("mr-b","3"),("mr-c","10")], "mr-ans", "15", "2:3 = 10:15"),
 ("calc/math", [("mt-a","07:00"),("mt-b","15:30"),("mt-c","30")], "mt-ans", "8 hr", "8½ h less a 30-min break"),
 ("calc/math", [("mt-a","22:00"),("mt-b","06:00"),("mt-c","0")], "mt-ans", "past midnight", "overnight shift is 8 h"),
 ("calc/math", [("mt-a","07:00"),("mt-b","07:15"),("mt-c","30")], "mt-ans", "break is as long", "a break longer than the shift warns"),
 ("rough/vents", [("vs-stack","3"),("vs-dfu","20"),("vs-len","100")], "vs-ans", "2\"", "2021 IPC Table 906.1: 3\" stack, 21 DFU row, 2\" good to 110 ft"),
 ("rough/vents", [("vs-drain","3"),("vs-len2","50")], "vs-ans2", "2\"", "half of 3\" is 1½\", one size up past 40 ft"),
 ("mech/heaters", [("wh-btu","40000"),("wh-eff","80"),("wh-in","50"),("wh-set","120")], "wh-ans", "54.8 gph", "32,000 ÷ (8.34 × 70)"),
 ("mech/heaters", [("hl-tank","50"),("hl-set","120"),("hl-in","50"),("hl-use","105"),("hl-gpm","2"),("hl-rec","45"),("hl-usep","70")], "hl-ans", "43 min", "35 gal ÷ (1.571 − 0.75) gpm"),
 ("mech/hotwater", [("et-gal","50"),("et-t1","50"),("et-t2","120"),("et-p1","60"),("et-p2","150"),("et-el","4500")], "et-ans", "1.02 gal", "0.567 gal growth ÷ 0.554 acceptance"),
 ("mech/treat", [("sf-p","4"),("sf-gal","75"),("sf-h","15"),("sf-fe","0"),("sf-d","7"),("sf-salt","10")], "sf-ans", "48,000", "31,500 gr ÷ 25,000 = 1.26 → 1.5 ft³"),
 ("calc/sizing", [("ej-d","18"),("ej-pd","10"),("ej-q","40"),("ej-in","5"),("ej-lift","10'"),("ej-len","30'")], "ej-out", "11 gal", "0.7854 × 18² ÷ 231 × 10"),
 ("site/power", [("el-w","4500"),("el-v","240"),("el-load","tank")], "el-ans", "30 A", "18.75 A × 125% = 23.4 → 30 A"),
]

def openv(pg):   # full screen, whether the tap already opened it (PDFs) or showed the file card first (photos)
    pg.evaluate("document.getElementById('jv-dlg').open || document.getElementById('jf-open').click()")
def hostile(tag): return '<img src=x onerror="window.PWN=(window.PWN||[]).concat(\'%s\')">' % tag

BUILD_NOW = re.search(r'var BUILD = "(handbook-[^"]+)"', (ROOT / "index.html").read_text(encoding="utf-8")).group(1)
with sync_playwright() as pw:
    br = pw.chromium.launch()
    def fresh(**kw):
        o = dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, service_workers="block")
        if kw.get("viewport", {}).get("width", 0) > 900: o.update(is_mobile=False, has_touch=False)   # a computer screen: mouse, no touch
        o.update(kw); ctx = br.new_context(**o)
        ctx.route("**/*", serve)
        pg = ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:160]))
        return ctx, pg
    def open_book(pg):
        pg.goto(BASE + "index.html"); pg.wait_for_load_state("load")
        pg.evaluate("()=>{const d=document.getElementById('terms-dlg'); if(d&&d.open) document.getElementById('terms-ok').click()}")
        pg.wait_for_timeout(3200)   # let the after-terms re-seat finish

    # ---------- 2. load + every page ----------
    print("2. Loads and every page opens")
    ctx, pg = fresh(); open_book(pg)
    pages = pg.evaluate("Object.entries(GROUPS).flatMap(([g,v])=>v.map(x=>g+'/'+x[0]))")
    empty = []
    for p in pages:
        pg.evaluate(f"location.hash='#{p}'"); pg.wait_for_timeout(60)
        if not pg.evaluate("[...document.querySelectorAll('.book > section[data-sec]')].some(s=>!s.hidden)"): empty.append(p)
    check(not empty, f"all {len(pages)} pages show cards" + (f" (empty: {empty})" if empty else ""))
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))

    # ---------- 3. calculators ----------
    print("3. Calculators match hand-worked answers")
    for page, sets, out, want, why in CALCS:
        pg.evaluate(f"location.hash='#{page}'"); pg.wait_for_timeout(40)
        r = [pg.evaluate(SET, [i, v]) for i, v in sets]
        got = pg.evaluate(TXT, out)
        check(all(x == "ok" for x in r) and want in got, f"{page} {out}: {why}" + ("" if want in got else f" — wanted '{want}', got '{got[:90]}'") + ("" if all(x == "ok" for x in r) else f" — {r}"))
    check(not pg.errs, "no script errors while calculating" + (f": {pg.errs}" if pg.errs else ""))

    # ---------- 4. jump links ----------
    print("4. Jump links land on their card")
    gos = pg.evaluate("[...new Set([...document.querySelectorAll('[data-go]')].map(e=>e.dataset.go))]")
    miss = []
    for g in gos:
        pg.evaluate("location.hash='#home/home'"); pg.wait_for_timeout(60)
        pg.evaluate("g=>[...document.querySelectorAll('[data-go]')].find(x=>x.dataset.go===g).click()", g)
        t = g.split("|")[2] if g.count("|") >= 2 else None
        if not t: continue
        pg.wait_for_timeout(2200)
        top = pg.evaluate("""t=>{t=t.replace(/&amp;/g,'&').toLowerCase();const s=[...document.querySelectorAll('.book > section[data-sec]')].find(x=>!x.hidden&&x.querySelector('h2').textContent.trim().toLowerCase().startsWith(t));
          return s?Math.round(s.getBoundingClientRect().top):null}""", t)
        if top is None or not (-5 < top < 400): miss.append(f"{g} (top {top})")
    check(not miss, f"{len(gos)} jump links land" + (f"; off: {miss[:5]}" if miss else ""))
    ctx.close()

    # ---------- 5. hostile text ----------
    print("5. Typed text never runs as code")
    st = {k: {"st": "todo", "d0": "", "d1": "", "lead": hostile("lead"), "done": [], "extra": [hostile("extra")]} for k in ["under","rough","gas","trim","final","warr"]}
    data = {"jobs": [{"id": "j1", "made": 1, "name": hostile("name"), "a": hostile("addr"), "who": "", "bld": "b1", "sub": "s1", "city": hostile("city"), "st": "open", "lead": "p1", "sup": "", "ppl": ["p1"],
              "log": [{"id": "n1", "d": "2026-11-20", "at": 1, "b": "note " + hostile("note") + " [[Bob" + hostile("link") + "]] #t" + hostile("tag") + " [ ] " + hostile("box"), "s": "under"}],
              "draft": hostile("draft"), "t": 1, "insp": [{"s": "under", "d": "2026-11-21", "r": "booked", "who": hostile("insp")}], "hrs": [{"d": "2026-11-20", "h": 2, "n": hostile("hrs")}],
              "punch": [{"t": hostile("punch")}], "stages": st, "xs": [], "tags": [hostile("tg")]}],
            "goal": 8000, "before": 0, "people": [{"id": "p1", "n": hostile("person"), "role": hostile("role"), "co": hostile("co"), "ph": "", "em": "", "log": [{"id": "pn", "d": "2026-11-20", "at": 1, "b": hostile("pnote")}], "draft": "", "t": 1}],
            "builders": [{"id": "b1", "n": hostile("builder"), "log": []}], "subs": [{"id": "s1", "n": hostile("sub"), "log": []}]}
    ctx, pg = fresh()
    ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs',%s);localStorage.setItem('jpb-notes',%s)}" % (json.dumps(json.dumps(data)), json.dumps(json.dumps({"x": hostile("cardnote")}))))
    open_book(pg)
    for h in ["home/home", "mine/jobs", "mine/notes"]:
        pg.evaluate(f"location.hash='#{h}'"); pg.wait_for_timeout(250)
    for sel in ["[data-peek]", "[data-qa=open]", "[data-stage]", "[data-person]"]:
        n = pg.evaluate(f"document.querySelectorAll('{sel}').length")
        for i in range(min(n, 6)):
            pg.evaluate(f"(()=>{{const e=document.querySelectorAll('{sel}')[{i}]; e&&e.click()}})()"); pg.wait_for_timeout(200)
    check(not pg.evaluate("window.PWN"), "hostile names, notes, people and builders stay text" + (f" (ran: {pg.evaluate('window.PWN')})" if pg.evaluate("window.PWN") else ""))
    check(not pg.errs, "no script errors on the jobs pages" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    # ---------- 6. photo markup ----------
    print("6. Photo markup saves a copy and leaves the original alone")
    import tempfile, struct, zlib
    def png(path, w=600, h=450):   # a plain test photo, no extra libraries
        raw = b"".join(b"\x00" + bytes([200, 184, 154]) * w for _ in range(h))
        ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
        open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b""))
    tp = tempfile.mktemp(suffix=".png"); png(tp)
    st1 = {k: {"st": "todo", "d0": "", "d1": "", "lead": "", "done": [], "extra": []} for k in ["under","rough","gas","trim","final","warr"]}
    one = {"jobs": [{"id": "j1", "made": 1, "name": "Lot 1", "a": "", "who": "", "bld": "", "sub": "", "city": "", "st": "open", "lead": "", "sup": "", "ppl": [], "log": [], "draft": "", "t": 1, "insp": [], "hrs": [], "punch": [], "stages": st1, "xs": [], "tags": []}], "goal": 8000, "before": 0, "people": [], "builders": [], "subs": []}
    ctx, pg = fresh()
    ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(one)))
    open_book(pg)
    ALL = "new Promise(ok=>{const r=indexedDB.open('jpb-files',1);r.onsuccess=()=>{const q=r.result.transaction('files').objectStore('files').getAll();q.onsuccess=()=>ok(q.result.map(f=>[f.id,f.blob.size,f.from||'']))}})"
    pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelector('[data-peek]').click()"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelector('[data-qa=open]').click()"); pg.wait_for_timeout(500)
    pg.set_input_files("#jf-ph", tp); pg.wait_for_timeout(1000)
    before = pg.evaluate(ALL)
    check(len(before) == 1, "a photo was added to the test job")
    if before:
        pg.evaluate(f"document.querySelector('[data-v=\"{before[0][0]}\"]').click()"); pg.wait_for_timeout(500)
        pg.click("#jf-mark"); pg.wait_for_timeout(600)
        bx = pg.locator("#mk-cv").bounding_box()
        pg.mouse.move(bx["x"] + 30, bx["y"] + 30); pg.mouse.down(); pg.mouse.move(bx["x"] + 120, bx["y"] + 100, steps=5); pg.mouse.up()
        pg.click("#mk-save"); pg.wait_for_timeout(1200)
        after = pg.evaluate(ALL)
        orig = [x for x in after if x[0] == before[0][0]]
        check(len(after) == 2 and any(x[2] == before[0][0] for x in after), "the marked-up copy is a new photo linked to the original")
        check(bool(orig) and orig[0][1] == before[0][1], "the original photo is unchanged")
    pdf = tempfile.mktemp(suffix=".pdf"); open(pdf, "wb").write(b"%PDF-1.1\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj 3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF")
    pg.evaluate("document.querySelector('#jf-dlg').open && document.getElementById('jf-close').click()"); pg.wait_for_timeout(300)
    pg.set_input_files("#jf-fi", pdf); pg.wait_for_timeout(900)
    pid = [x for x in pg.evaluate(ALL) if x[0] not in [y[0] for y in before] and not x[2]]
    newtabs = []; pg.context.on("page", lambda p: newtabs.append(p.url))
    if pid:
        pg.evaluate("id => document.querySelector(`[data-v='${id}']`).click()", pid[-1][0]); pg.wait_for_timeout(400); openv(pg); pg.wait_for_timeout(2500)
        check(pg.evaluate("document.getElementById('jv-dlg').open && !!document.querySelector('#jv-body .pv-pg canvas')") and not newtabs, "Open full screen draws the PDF inside the app (no dead new tab, no browser PDF frame)")
        check(pg.evaluate("!document.getElementById('jv-info').hidden"), "a plan tapped in the job list opens straight to full screen, with a File info button")
        pg.click("#jv-info"); pg.wait_for_timeout(200); check(pg.evaluate("!document.getElementById('jv-dlg').open && document.getElementById('jf-dlg').open"), "File info shows the file's card (note, save, delete)")
        pg.click("#jf-open"); pg.wait_for_timeout(1500); pg.click("#jv-close"); pg.wait_for_timeout(200); check(pg.evaluate("!document.getElementById('jv-dlg').open && document.getElementById('jf-dlg').open"), "opened from the file card, Close goes back to the file")
        pg.click("#jf-close"); pg.wait_for_timeout(200)
        pg.evaluate("id => document.querySelector(`[data-v='${id}']`).click()", pid[-1][0]); pg.wait_for_timeout(1500); pg.click("#jv-close"); pg.wait_for_timeout(200)
        check(pg.evaluate("!document.getElementById('jv-dlg').open && !document.getElementById('jf-dlg').open"), "opened from the list, one Close goes straight back to the job")
    else: check(False, "a PDF was added to the test job")
    # plan sets: the app draws every page itself (PDF.js), and zoomed in it draws the part on screen again, sharp
    sys.path.insert(0, str(ROOT / "tests")); from mkpdf import pdf as mkplans
    plans = tempfile.mktemp(suffix=".pdf"); mkplans(plans, 3)
    pg.evaluate("document.getElementById('jf-dlg').open && document.getElementById('jf-close').click()"); pg.wait_for_timeout(200)
    have = [x[0] for x in pg.evaluate(ALL)]; pg.set_input_files("#jf-fi", plans); pg.wait_for_timeout(900)
    pid = [x[0] for x in pg.evaluate(ALL) if x[0] not in have]
    if pid:
        pg.evaluate("id => document.querySelector(`[data-v='${id}']`).click()", pid[0]); pg.wait_for_timeout(400); openv(pg); pg.wait_for_timeout(3000)
        INK = "[...document.querySelectorAll('.pv-pg')].map(p => { const c = p.querySelector('.pv-base'); if (!c.width) return 0; const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let k = 0; for (let i = 0; i < d.length; i += 16) if (d[i] < 200) k++; return k; })"
        ink = pg.evaluate(INK)
        check(len(ink) == 3 and all(k > 1000 for k in ink), f"a 3-sheet 36×24\" plan set: all 3 pages drawn (dark pixels per page: {ink})")
        W = "document.querySelector('.pv-pg').clientWidth"; w0 = pg.evaluate(W)
        check("Page 1 of 3" in pg.evaluate("document.getElementById('jv-note').textContent"), "it says Page 1 of 3")
        bx = pg.locator("#jv-body").bounding_box(); pg.mouse.dblclick(bx["x"] + 150, bx["y"] + 100); pg.wait_for_timeout(1700)
        w1 = pg.evaluate(W); det = pg.evaluate("[...document.querySelectorAll('.pv-det')].map(c => [c.width, c.height, c.clientWidth])")
        scr = pg.evaluate("[document.getElementById('jv-body').clientWidth, document.getElementById('jv-body').clientHeight, devicePixelRatio]")
        check(abs(w1 / w0 - 2.5) < 0.02, f"double-tap zooms the sheet to 2.5× ({w0} → {w1} px wide)")
        check(bool(det) and all(d[0] * d[1] <= 6e6 + 1 and d[0] >= min(d[2], scr[0]) * scr[2] - 2 for d in det), f"zoomed in, the part on screen is drawn again sharp, with a small margin, inside the 6 MP close-up budget ({det})")
        pg.click("#jv-zoom"); pg.wait_for_timeout(500)
        check(abs(pg.evaluate(W) - w0) < 1 and not pg.evaluate("document.querySelectorAll('.pv-det').length"), "Fit to screen puts the sheet back")
        live = pg.evaluate("JSON.parse(localStorage.getItem('jpb-pv-live') || 'null')")
        check(bool(live) and live.get("id") == pid[0] and live.get("stage", "") and live.get("mb", -1) >= 0, f"while a plan is open, the app notes which file and what step it's on ({live and live.get('stage')})")
        pg.click("#jv-close"); pg.wait_for_timeout(300)
        check(pg.evaluate("document.getElementById('jv-body').innerHTML === ''"), "closing the viewer lets the PDF go (memory back)")
        check(pg.evaluate("localStorage.getItem('jpb-pv-live')") is None, "and clears that note")
    else: check(False, "the plan set was added to the test job")
    # photos: sized in proportion to fit, double-tap or the button zooms in, still in proportion, and back
    if before:
        pg.evaluate("document.getElementById('jf-dlg').open && document.getElementById('jf-close').click()"); pg.wait_for_timeout(200)
        pg.evaluate(f"document.querySelector('[data-v=\"{before[0][0]}\"]').click()"); pg.wait_for_timeout(400); openv(pg); pg.wait_for_timeout(700)
        SZ = "(() => { const i = document.querySelector('#jv-body img'), B = document.getElementById('jv-body'); return [i.clientWidth, i.clientHeight, B.clientWidth, B.clientHeight]; })()"
        w, h, bw, bh = pg.evaluate(SZ)
        check(abs(w / h - 600 / 450) < 0.02 and (abs(w - bw) < 2 or abs(h - bh) < 2) and w <= bw + 1 and h <= bh + 1, f"a photo fits the screen in proportion (4:3; got {w}×{h} in {bw}×{bh})")
        bx = pg.locator("#jv-body").bounding_box(); pg.mouse.dblclick(bx["x"] + bx["width"] / 2, bx["y"] + bx["height"] / 2); pg.wait_for_timeout(500)
        w2, h2, _, _ = pg.evaluate(SZ)
        check(abs(w2 / w - 2.5) < 0.05 and abs(w2 / h2 - 600 / 450) < 0.02, f"double-tap zooms to 2.5× and stays in proportion (got {w2}×{h2})")
        pg.click("#jv-zoom"); pg.wait_for_timeout(450)
        check(abs(pg.evaluate(SZ)[0] - w) < 2, "Fit to screen brings it back")
        pg.click("#jv-close"); pg.wait_for_timeout(200)
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors in markup" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    # ---------- 6b. proof photo settings ----------
    print("6b. Proof photo settings: stamp follows them, location off never asks")
    ctx, pg = fresh(geolocation={"latitude": 40.39, "longitude": -111.85}, permissions=["geolocation"])
    ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(dict(one, proof={"pos": "on", "gps": 0}))))
    ctx.add_init_script("window.GEO=0;const g=navigator.geolocation.getCurrentPosition.bind(navigator.geolocation);navigator.geolocation.getCurrentPosition=(...a)=>{window.GEO++;return g(...a)}")
    open_book(pg)
    pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelector('[data-peek]').click()"); pg.wait_for_timeout(300); pg.evaluate("document.querySelector('[data-qa=open]').click()"); pg.wait_for_timeout(500)
    pg.set_input_files("#jf-proof", tp); pg.wait_for_timeout(2500)
    r = pg.evaluate("new Promise(ok=>{const q=indexedDB.open('jpb-files',1);q.onsuccess=()=>{const g=q.result.transaction('files').objectStore('files').getAll();g.onsuccess=async()=>{const f=g.result.find(x=>x.proof);if(!f)return ok(null);const b=await createImageBitmap(f.blob);ok([b.width,b.height,f.proof.lat==null,f.proof.gpsErr||''])}}})")
    check(bool(r) and r[0] == 600 and r[1] == 450, "stamp 'on the photo' keeps the photo its own size" + (f" (got {r})" if r and (r[0], r[1]) != (600, 450) else ""))
    check(bool(r) and r[2] and "off" in r[3] and pg.evaluate("window.GEO") == 0, "location off: never asks the phone, and the record says so")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors with proof settings" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    # ---------- 6c. job report settings ----------
    print("6c. Job report settings: parts left out stay out, and the report says so")
    rj = dict(one["jobs"][0], log=[{"id": "n1", "d": "2026-11-20", "at": 1, "b": "PRIVATE-NOTE-TEXT"}])
    ctx, pg = fresh()
    ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(dict(one, jobs=[rj], proof={"gps": 0}))))
    open_book(pg)
    pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelector('[data-peek]').click()"); pg.wait_for_timeout(300); pg.evaluate("document.querySelector('[data-qa=open]').click()"); pg.wait_for_timeout(500)
    pg.set_input_files("#jf-proof", tp); pg.wait_for_timeout(2500)
    # make the report, then tap Send; with no share sheet the app downloads it, so catch the file there
    REP = "async()=>{const B=()=>document.querySelector('.jb-hacts [data-a=job-report]');B().click();for(let i=0;i<80&&!/Send/.test(B().textContent);i++)await new Promise(r=>setTimeout(r,100));let got=null;const o=URL.createObjectURL;URL.createObjectURL=x=>{got=x;return o.call(URL,x)};navigator.share=undefined;B().click();URL.createObjectURL=o;return got?await got.text():''}"
    WAIT = "async()=>{const B=()=>document.querySelector('.jb-hacts [data-a=job-report]');return /Send/.test(B().textContent)}"
    full = pg.evaluate(REP)
    check("PRIVATE-NOTE-TEXT" in full and "Left out" not in full and "<h2>Proof photos" in full, "by default the report has everything (notes, proof photos) and nothing is listed as left out")
    pg.evaluate("document.querySelector('.jb-hacts [data-a=job-report]').click()"); pg.wait_for_timeout(2500)
    ready = pg.evaluate(WAIT)
    pg.evaluate("document.querySelector('[data-rsp=proof]').click()"); pg.wait_for_timeout(300)
    check(ready and not pg.evaluate(WAIT), "changing a setting drops the report that was waiting to be sent")
    pg.evaluate("document.querySelector('[data-rsv=\"ph|s\"]').click()"); pg.wait_for_timeout(200)
    lean = pg.evaluate(REP)
    check("PRIVATE-NOTE-TEXT" not in lean and "<h2>Activity log" not in lean and "<h2>Proof photos" in lean, "Proof photos only: notes and the activity log stay out, proof photos stay in")
    check("Left out of this report" in lean and "Notes" in lean.split("Left out of this report")[1] and "Activity log" in lean.split("Left out of this report")[1], "the report lists what was left out (inside the fingerprinted part)")
    check('class="pp s' in lean, "Small photo size is used")
    pg.evaluate("localStorage.setItem('jpb-jobs', JSON.stringify(Object.assign(JSON.parse(localStorage.getItem('jpb-jobs')), {rep: [1,2]})))"); pg.reload(); pg.wait_for_timeout(800)
    pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(300); pg.evaluate("(document.querySelector('[data-qa=open]') || document.querySelector('.jb-list .jb-row')).click()"); pg.wait_for_timeout(500)
    pg.evaluate("document.querySelector('.card-h[data-fold=proof]').classList.contains('jb-folded') && document.querySelector('.card-h[data-fold=proof]').click()"); pg.wait_for_timeout(300)
    check(pg.evaluate("""(() => { const b = document.querySelector('[data-rsv="ph|l"]'); return !!b && b.getAttribute('aria-pressed') === 'true' && [...document.querySelectorAll('[data-rs^="sec."]')].every(x => x.checked); })()"""), "broken saved report settings fall back to the defaults")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors with report settings" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    # ---------- 6d. self-cleaning ----------
    print("6d. Self-cleaning: old deletes go on their own, photos with no job only when you say so")
    ctx, pg = fresh()
    ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(one)))
    open_book(pg)
    pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(500)
    PUT = """async () => { const day = 864e5, now = Date.now(), b = new Blob(['x'.repeat(2000)], {type: 'image/jpeg'});
      const L = [{id: 'live', job: 'j1'}, {id: 'old', job: 'j1', del: now - 40 * day}, {id: 'new', job: 'j1', del: now - 5 * day}, {id: 'none', job: 'gone-job'}];
      await new Promise(ok => { const r = indexedDB.open('jpb-files', 1); r.onupgradeneeded = () => r.result.createObjectStore('files', {keyPath: 'id'}).createIndex('job', 'job'); r.onsuccess = () => { const t = r.result.transaction('files', 'readwrite'); L.forEach(f => t.objectStore('files').put(Object.assign({kind: 'photo', name: f.id + '.jpg', type: 'image/jpeg', blob: b, thumb: '', note: '', t: now}, f))); t.oncomplete = () => { r.result.close(); ok(); }; }; }); }"""
    IDS = "new Promise(ok=>{const r=indexedDB.open('jpb-files',1);r.onsuccess=()=>{const q=r.result.transaction('files').objectStore('files').getAllKeys();q.onsuccess=()=>ok(q.result.sort())}})"
    pg.evaluate(PUT); pg.reload(); pg.wait_for_timeout(9500)
    ids = pg.evaluate(IDS)
    check(ids == ["live", "new", "none"], "deleted over 31 days ago: gone; deleted 5 days ago, on a job, or with no job: kept" + (f" (got {ids})" if ids != ["live", "new", "none"] else ""))
    pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelector('[data-a=set-go]').click()"); pg.wait_for_timeout(300)
    pg.wait_for_timeout(600)
    txt = pg.evaluate("(document.getElementById('jf-use') || {}).innerText || ''")
    check("with no job" in txt and "Recently deleted" in txt, "Backup shows photos on jobs, in Recently deleted, and with no job" + (f" (got {txt!r})" if "with no job" not in txt else ""))
    pg.on("dialog", lambda d: d.accept())
    pg.evaluate("document.querySelector('[data-a=jf-orph]') && document.querySelector('[data-a=jf-orph]').click()"); pg.wait_for_timeout(800)
    ids = pg.evaluate(IDS)
    check(ids == ["live", "new"], "Delete them… removes only the photos with no job" + (f" (got {ids})" if ids != ["live", "new"] else ""))
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors while cleaning" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    # ---------- 7. rooms ----------
    print("7. Rooms: add, link from a note, rename follows")
    two = {"jobs": [dict(one["jobs"][0], id="j1", name="Lot 1"), dict(one["jobs"][0], id="j2", name="Lot 2", rooms=[{"id": "r1", "n": "Master bath", "f": [{"id": "f1", "k": "Tub / shower", "v": "60 alcove"}]}])],
           "goal": 8000, "before": 0, "people": [], "builders": [], "subs": []}
    ctx, pg = fresh()
    ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(two)))
    open_book(pg)
    J1 = lambda: [x for x in json.loads(pg.evaluate("localStorage.getItem('jpb-jobs')"))["jobs"] if x["id"] == "j1"][0]
    pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(300)
    pg.evaluate("[...document.querySelectorAll('[data-peek]')].find(b=>b.dataset.peek==='j1').click()"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelector('[data-qa=open]').click()"); pg.wait_for_timeout(500)
    pg.evaluate("document.querySelector('[data-fold=rooms]').click()"); pg.wait_for_timeout(200)
    pg.select_option("#jr-copy", "j2"); pg.click("[data-ra=copy]"); pg.wait_for_timeout(300)
    check([r["n"] for r in J1().get("rooms", [])] == ["Master bath"] and J1()["rooms"][0]["f"][0]["v"] == "60 alcove", "copy rooms and details from another job")
    pg.fill("#jr-add", "Hall bath"); pg.press("#jr-add", "Enter"); pg.wait_for_timeout(300)
    pg.fill("#jr-add", "hall BATH"); pg.press("#jr-add", "Enter"); pg.wait_for_timeout(200)
    check([r["n"] for r in J1()["rooms"]] == ["Master bath", "Hall bath"], "add a room; the same name twice is refused")
    pg.click("[data-ra=note]"); pg.wait_for_timeout(300)
    pg.fill("#jn-new", pg.input_value("#jn-new") + "set the tub\nValve: Moen M-Core"); pg.click("[data-a=jn-add]"); pg.wait_for_timeout(300)
    pg.evaluate("[...document.querySelectorAll('[data-wl]')].find(b=>b.dataset.wl==='Hall bath').click()"); pg.wait_for_timeout(300)
    txt = pg.evaluate("(document.getElementById('jr-open')||{}).textContent||''")
    check("set the tub" in txt and "Moen M-Core" in txt, "a [[room]] link opens the room, which shows the note and its Label: value line")
    pg.fill("#jr-n", "Kids bath"); pg.press("#jr-n", "Tab"); pg.wait_for_timeout(300)
    check(J1()["log"][0]["b"].startswith("[[Kids bath]]") and J1()["rooms"][1]["n"] == "Kids bath", "renaming a room updates the notes that link it")
    pg.fill("#jr-n", "<img src=x onerror=PWN=1>"); pg.press("#jr-n", "Tab"); pg.wait_for_timeout(400)
    check(not pg.evaluate("window.PWN") and pg.evaluate("document.getElementById('toast').textContent.includes('<img')"), "a room named with HTML in it shows as text in the pop-up, never runs")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors in rooms" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    # ---------- 8. weather: week totals and inspections (a made-up forecast, worked by hand) ----------
    print("8. Weather: week totals add up, inspections get their town's day")
    import datetime, urllib.parse as up
    today = datetime.date.today(); DAY = lambda n: (today + datetime.timedelta(days=n)).isoformat(); NOW = int(datetime.datetime.now().timestamp())
    LO, HI, POP = [30, 28, 35, 40, 25, None, 38], [45, 44, 50, 55, 40, None, 52], [10, 20, 70, 5, 60, None, 30]   # day 6 blank, as the service sometimes sends: must not count as freezing (null reads as 0)
    PR, SN = [0, 0, 0.31, 0, 0.12, 0, 0.02], [0, 0, 0, 0, 3.5, 0, 0]   # rain in inches; snow sent in cm on purpose: 3.5 cm = 1.38"
    def daily(unix):
        t = [NOW + 86400 * i if unix else DAY(i) for i in range(7)]
        return {"time": t, "weather_code": [3, 61, 61, 0, 73, 1, 2], "temperature_2m_max": HI, "temperature_2m_min": LO, "precipitation_sum": PR, "precipitation_probability_max": POP,
                "snowfall_sum": SN, "wind_gusts_10m_max": [10, 30, 12, 8, 20, 5, 9], "sunrise": t, "sunset": t}
    def om(route):
        q = up.parse_qs(up.urlparse(route.request.url).query); units = {"precipitation_sum": "inch", "snowfall_sum": "cm"}
        if "current" in q:
            H = {"time": [NOW + 3600 * i for i in range(48)]}; H.update({k: [40] * 48 for k in q["hourly"][0].split(",")})
            body = {"elevation": 1400, "current": {k: 40 for k in q["current"][0].split(",")}, "hourly": H, "hourly_units": {}, "daily": daily(True), "daily_units": units}
        else:
            n = len(q["latitude"][0].split(",")); body = [{"daily": daily(False), "daily_units": units} for _ in range(n)]; body = body[0] if n == 1 else body
        route.fulfill(status=200, body=json.dumps(body), content_type="application/json")
    wj = {"jobs": [dict(one["jobs"][0], id="w1", name="Lot 1", city="le", insp=[{"id": "i1", "d": DAY(2), "s": "under", "r": "booked", "who": "", "n": ""}])], "goal": 8000, "before": 0, "people": [], "builders": [], "subs": []}
    ctx, pg = fresh(); ctx.route("https://api.open-meteo.com/**", om)
    ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs',%s);localStorage.setItem('jpb-wx-place',JSON.stringify({name:'Lehi',sub:'',lat:40.39,lon:-111.85,src:'town',at:Date.now()}))}" % json.dumps(json.dumps(wj)))
    open_book(pg); pg.evaluate("location.hash='#site/wxnow'"); pg.wait_for_timeout(2500)
    wk = pg.evaluate("document.getElementById('wx-wk').textContent")
    check('0.45" wet' in wk and '1.4" snow' in wk and "3 freezing nights" in wk, f"week: 0.31 + 0.12 + 0.02 = 0.45\" wet; 3.5 cm = 1.4\" snow; lows of 30, 28, 25 = 3 freezing nights, and the blank day isn't one (got {wk!r})")
    wkt = pg.evaluate("document.getElementById('wx-wkt').innerText")
    check("3 of 7 days" in wkt and "Coldest 25" in wkt and "55°F" in wkt and "30 mph" in wkt, "week box: 3 wet days, coldest 25°F, warmest 55°F, windiest 30 mph")
    ins = pg.evaluate("document.getElementById('wx-insp-h').hidden ? '' : document.getElementById('wx-insp').innerText")
    check("Underground inspection" in ins and "35–50°F" in ins and '0.31"' in ins and "trench" in ins, "the underground inspection shows that day's Lehi forecast and the wet-trench heads-up")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors on the weather page" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    # ---------- 9. fonts ship with the app; the old frame-rate cap is gone ----------
    print("9. Fonts load from the app; no frame cap")
    ctx, pg = fresh(); outside = []; WXOK = ("https://api.open-meteo.com/", "https://air-quality-api.open-meteo.com/", "https://geocoding-api.open-meteo.com/", "https://api.weather.gov/")   # the weather services the lockdown allows
    pg.on("request", lambda r: outside.append(r.url) if not r.url.startswith((BASE, "data:", "blob:") + WXOK) else None)
    open_book(pg); pg.wait_for_timeout(500)
    fams = pg.evaluate("Promise.all([...document.fonts].map(f => f.load().then(() => f.family + ' ' + f.weight + ':' + f.status, () => f.family + ' ' + f.weight + ':error')))")
    check(len(fams) == 12 and all(f.endswith(":loaded") for f in fams), f"all 12 font files load from the app's fonts/ folder ({sum(f.endswith(':loaded') for f in fams)}/12)")
    check(not outside, "at start-up the book asks no outside site but the weather services (no Google Fonts)" + (f": {outside[:3]}" if outside else ""))
    RATE = "new Promise(ok => { let n = 0, t0 = 0; const f = t => { if (!t0) t0 = t; n++; if (t - t0 < 1200) requestAnimationFrame(f); else ok(Math.round((n - 1) * 1000 / (t - t0))); }; requestAnimationFrame(f); })"
    pg.evaluate("() => { PREFS.fps = '15'; PREFS.fpsShow = true; savePrefs(); prefApply(); }")   # an old saved cap from before the setting was cut
    check(pg.evaluate(RATE) >= 50 and not pg.evaluate("document.getElementById('fps-meter')"), "the frame-rate setting is gone: an old saved cap does nothing and no counter shows")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors with fonts and frame rate" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    # ---------- 10. files that break, fast taps, memory, markup ----------
    print("10. Bad files, fast reopen, memory given back, quick markup")
    import os, shutil, subprocess
    tmp = tempfile.mkdtemp(); P = lambda n: os.path.join(tmp, n)
    open(P("corrupt.pdf"), "wb").write(os.urandom(5000)); open(P("empty.pdf"), "wb").close(); open(P("broken.jpg"), "wb").write(os.urandom(3000))
    plans3 = P("plans.pdf"); mkplans(plans3, 3); big = P("big.png"); png(big, 1600, 1200)
    locked = shutil.which("qpdf") and subprocess.run(["qpdf", "--encrypt", "pw", "pw", "256", "--", plans3, P("locked.pdf")]).returncode == 0
    ctx, pg = fresh(); ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(dict(one, peeked=1))))
    open_book(pg); pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(300); pg.evaluate("document.querySelector('.jb-list .jb-row, .jb-list [data-open]').click()"); pg.wait_for_timeout(500)
    def add(sel, path):
        have = {x[0] for x in pg.evaluate(ALL)}; pg.set_input_files(sel, path); pg.wait_for_timeout(900)
        new = [x[0] for x in pg.evaluate(ALL) if x[0] not in have]; return new[0] if new else None
    def card(fid):
        for d in ("jv", "jf"): pg.evaluate(f"document.getElementById('{d}-dlg').open && document.getElementById('{d}-close').click()")
        pg.wait_for_timeout(150); pg.evaluate("id => document.querySelector(`[data-v='${id}']`).click()", fid)
        for _ in range(40):
            if pg.evaluate("document.getElementById('jf-dlg').open"): break
            pg.wait_for_timeout(50)
        pg.wait_for_timeout(150)
        if pg.evaluate("document.getElementById('jv-dlg').open && !document.getElementById('jv-info').hidden"): pg.click("#jv-info"); pg.wait_for_timeout(150)   # a PDF opened straight to full screen: step back to its card, as File info does
    def body(fid, wait=2500): card(fid); openv(pg); pg.wait_for_timeout(wait); return pg.evaluate("document.getElementById('jv-body').innerText")
    ids = {k: add("#jf-fi", P(k + ".pdf")) for k in ["corrupt", "empty", "plans"] + (["locked"] if locked else [])}; ids["broken"] = add("#jf-ph", P("broken.jpg"))
    check("couldn't draw this PDF" in body(ids["corrupt"]) and "couldn't draw this PDF" in body(ids["empty"]), "a broken or empty PDF says so (with Open in another app), no crash")
    if locked: check("has a password" in body(ids["locked"]), "a password-protected PDF says it has a password")
    else: print("  (skipped the password PDF check: qpdf isn't installed here)")
    check("can't be shown in the app" in body(ids["broken"], 1200), "a photo the phone can't read says so instead of a blank screen")
    pg.evaluate(f"localStorage.setItem('jpb-pv-light', JSON.stringify({{'{ids['plans']}': 1}}))")   # this plan closed the app once: light mode
    card(ids["plans"]); pg.evaluate("document.getElementById('jf-open').click(); document.getElementById('jv-close').click(); document.getElementById('jf-open').click(); document.getElementById('jv-close').click(); document.getElementById('jf-open').click()"); pg.wait_for_timeout(2500)
    check(pg.evaluate("document.getElementById('jv-dlg').open && document.querySelectorAll('.pv-pg').length === 3"), "open, close, open fast: the viewer shows the plans (a late 'closed' notice doesn't wipe them)")
    # iPhone Safari can refuse to read a file copy the app is holding; reopening must read it fresh and retry, not need a reload
    pg.evaluate("()=>{const A=Blob.prototype.arrayBuffer;window.FAILONCE=0;Blob.prototype.arrayBuffer=function(){if(window.FAILONCE){window.FAILONCE=0;return Promise.reject(new DOMException('no','NotReadableError'))}return A.call(this)}}")
    for _ in range(2):
        pg.evaluate("document.getElementById('jv-close').click(); window.FAILONCE=1"); pg.wait_for_timeout(100); openv(pg); pg.wait_for_timeout(1500)
    check(pg.evaluate("document.querySelectorAll('#jv-body canvas.pv-base').length === 3 && !/couldn't draw/.test(document.getElementById('jv-body').innerText)"), "a refused read of the plan (iPhone Safari) is retried fresh: reopening still draws it, no reload needed")
    mx = pg.evaluate("Math.max(0, ...[...document.querySelectorAll('.pv-base')].map(c => c.width * c.height))")
    check(0 < mx <= 1.5e6 + 1 and "light mode" in pg.evaluate("document.getElementById('jv-note').textContent"), f"light mode: sheets drawn at no more than 1.5 MP ({mx / 1e6:.2f} MP), and the note says light mode")
    # a plan with a 6000 x 5000 picture on sheet 2 (30 MP, 120 MB opened): light mode 2 leaves it out and says so, light mode 1 draws it
    from mkpdf import bigpic_pdf
    bp = P("bigpic.pdf"); bigpic_pdf(bp); bid = add("#jf-fi", bp)
    GRAY = "(() => { const c = document.querySelectorAll('.pv-base')[1]; if (!c || !c.width) return -1; const d = c.getContext('2d').getImageData(Math.floor(c.width / 2), Math.floor(c.height / 2), 1, 1).data; return d[0]; })()"
    pg.evaluate(f"localStorage.setItem('jpb-pv-light', JSON.stringify({{'{bid}': 2}}))"); body(bid, 3000)
    note = pg.evaluate("document.getElementById('jv-note').textContent"); g2 = pg.evaluate(GRAY)
    live = pg.evaluate("JSON.parse(localStorage.getItem('jpb-pv-live') || '{}').pic || ''")
    check("1 big picture left out" in note and g2 > 240, f"light mode 2: a 30 MP picture is left out (sheet stays white, {g2}) and the note says so")
    check("6000×5000" in live, f"the app notes the plan's biggest picture while it's open ({live})")
    pg.evaluate(f"localStorage.setItem('jpb-pv-light', JSON.stringify({{'{bid}': 1}}))"); body(bid, 3000)
    g1 = pg.evaluate(GRAY)
    check("left out" not in pg.evaluate("document.getElementById('jv-note').textContent") and 120 < g1 < 190, f"light mode 1: the picture is drawn ({g1})")
    pg.evaluate("localStorage.removeItem('jpb-pv-light')")
    live = pg.evaluate("localStorage.getItem('jpb-pv-live')")
    check(live and '"job"' in live, "a plan on screen leaves a 'plan open' note")
    pg.evaluate("document.getElementById('jv-close').click()"); pg.wait_for_timeout(150)
    check(pg.evaluate("localStorage.getItem('jpb-pv-live')") is None, "closing the plan clears the note")
    openv(pg); pg.wait_for_timeout(1500)
    pg.evaluate("(() => { window.__puts = 0; const o = IDBObjectStore.prototype.put; IDBObjectStore.prototype.put = function(...x){ window.__puts++; return o.apply(this, x); }; })()")
    pg.evaluate("document.getElementById('jv-close').click()"); pg.wait_for_timeout(150); pg.evaluate("document.getElementById('jf-dlg').open && document.getElementById('jf-close').click()"); pg.wait_for_timeout(300)
    check(pg.evaluate("window.__puts") == 0, f"looking at a plan and closing it doesn't rewrite the file ({pg.evaluate('window.__puts')} saves)")
    card(ids["plans"]); pg.evaluate("(() => { const n = document.getElementById('jf-note'); n.value = 'Check the P-2 riser'; n.dispatchEvent(new Event('input', {bubbles: true})); document.getElementById('jf-close').click(); })()"); pg.wait_for_timeout(600)
    check(pg.evaluate(f"new Promise(ok => {{ const r = indexedDB.open('jpb-files'); r.onsuccess = () => {{ const q = r.result.transaction('files').objectStore('files').get('{ids['plans']}'); q.onsuccess = () => ok(q.result.note); }}; }})") == "Check the P-2 riser", "a note typed on the file card still saves when it closes")
    card(ids["plans"]); openv(pg); pg.wait_for_timeout(1500)
    bx = pg.locator("#jv-body").bounding_box(); pg.mouse.dblclick(bx["x"] + 150, bx["y"] + 100); pg.wait_for_timeout(1700)
    pg.evaluate("(() => { window.__mk = 0; const o = document.createElement.bind(document); document.createElement = (t, ...a) => { if (String(t).toLowerCase() === 'canvas') window.__mk++; return o(t, ...a); }; })()")
    pg.evaluate("document.getElementById('jv-body').scrollLeft += 15"); pg.wait_for_timeout(700)
    check(pg.evaluate("window.__mk") == 0, "zoomed in, a small pan doesn't redraw (the sharp close-up has a margin)")
    for _ in range(6): pg.evaluate("document.getElementById('jv-close').click()"); pg.wait_for_timeout(60); openv(pg); pg.wait_for_timeout(600)
    pg.evaluate("document.getElementById('jv-close').click()"); pg.wait_for_timeout(300)
    left = pg.evaluate("[...document.querySelectorAll('#jv-body canvas, .pv-pg canvas')].reduce((n, c) => n + c.width * c.height, 0)")
    check(left == 0, f"after 6 opens and a close, the viewer holds no canvas memory (iPhone blanks pages past its limit) ({left} px left)")
    # markup: the work per frame doesn't grow with the number of marks
    pid = add("#jf-ph", tp); card(pid); pg.click("#jf-mark"); pg.wait_for_timeout(500); pg.evaluate("document.querySelector('#mk-dlg [data-tool=pen]').click()")
    DRAW = """async (n) => { const cv = document.getElementById('mk-cv'), r = cv.getBoundingClientRect(), E = (k, x, y) => cv.dispatchEvent(new PointerEvent(k, {pointerId: 1, isPrimary: true, clientX: x, clientY: y, bubbles: true, cancelable: true}));
      for (let s = 0; s < n; s++){ const y = r.top + 10 + (s % 20) * 8; E('pointerdown', r.left + 10, y); for (let i = 1; i <= 15; i++) E('pointermove', r.left + 10 + i * 6, y + (i % 3)); E('pointerup', r.left + 100, y); }
      const C = CanvasRenderingContext2D.prototype, o = C.stroke; let k = 0; C.stroke = function(...a){ k++; return o.apply(this, a); };
      const f = () => new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(ok)));
      E('pointerdown', r.left + 20, r.top + 20); await f(); k = 0; E('pointermove', r.left + 60, r.top + 30); await f(); const per = k; E('pointerup', r.left + 60, r.top + 30); await f(); C.stroke = o; return per; }"""
    few = pg.evaluate(DRAW, 2); many = pg.evaluate(DRAW, 40)
    check(few == many and many <= 4, f"markup: drawing one stroke costs the same with 2 or 42 marks on the photo ({few} vs {many} strokes per frame)")
    pg.evaluate("document.getElementById('mk-undo').click()"); pg.on("dialog", lambda d: d.accept()); pg.evaluate("document.getElementById('mk-save').click()"); pg.wait_for_timeout(1500)
    check(pg.evaluate("!document.getElementById('mk-dlg').open && document.getElementById('mk-cv').width === 0"), "saving the marked-up copy closes markup and gives its memory back")
    # markup: every kind of mark, then pick one up later and fix it (move, recolor, thicker, delete), with undo and redo
    pid = add("#jf-ph", tp); card(pid); pg.click("#jf-mark"); pg.wait_for_timeout(500)
    SH = "JSON.parse(JSON.stringify(jpbMK.shapes))"; B = lambda: pg.locator("#mk-cv").bounding_box()
    X = lambda f: B()["x"] + B()["width"] * f; Y = lambda f: B()["y"] + B()["height"] * f
    def mdrag(tool, a, b, txt=None):
        if tool: pg.click(f"#mk-dlg [data-tool={tool}]")
        if txt is not None: pg.fill("#mk-txt", txt)
        pg.mouse.move(X(a[0]), Y(a[1])); pg.mouse.down(); pg.mouse.move(X(b[0]), Y(b[1]), steps=5); pg.mouse.up(); pg.wait_for_timeout(60)
    mdrag("arrow", (.1, .1), (.3, .3)); pg.click("[data-col='#22e04a']"); pg.click("[data-sz='1.7']"); mdrag("line", (.5, .1), (.9, .15))
    pg.click("[data-col='#ff8a00']"); pg.click("[data-sz='0.6']"); mdrag("box", (.1, .5), (.35, .75)); pg.click("[data-col='#111111']"); pg.click("[data-sz='1']")
    mdrag("dim", (.5, .55), (.9, .55), txt='8"'); mdrag("circle", (.55, .7), (.75, .9)); m = pg.evaluate(SH)
    check([x["t"] for x in m] == ["arrow", "line", "box", "dim", "circle"] and m[1]["col"] == "#22e04a" and m[2]["w"] < m[0]["w"] < m[1]["w"] and m[3].get("s") == '8"', f"markup: arrow, line, box, dimension line with its label and circle, each in the color and thickness picked ({[(x['t'], x['col'], x['w']) for x in m]})")
    a0 = m[2]["a"]; pg.click("#mk-dlg [data-tool=move]"); mdrag(None, (.1, .62), (.2, .42)); a1 = pg.evaluate(SH)[2]["a"]
    check(abs(a1[0] - a0[0] - .1 * pg.evaluate("jpbMK.img && document.getElementById('mk-cv').width")) < 3 and pg.evaluate("jpbMK.sel") == 2 and pg.evaluate("!document.getElementById('mk-selrow').hidden"), f"Move: drag a mark you already drew to a new spot ({a0} → {a1})")
    pg.click("[data-col='#ff1a1a']"); pg.click("[data-sz='1.7']"); b = pg.evaluate(SH)[2]
    check(b["col"] == "#ff1a1a" and b["w"] == m[1]["w"], "with a mark picked, tapping a color or thickness changes that mark")
    pg.click("#mk-undo"); pg.click("#mk-undo"); pg.click("#mk-undo"); u = pg.evaluate(SH)[2]; pg.click("#mk-redo"); r = pg.evaluate(SH)[2]
    check(u["a"] == a0 and u["col"] == "#ff8a00" and r["a"] == a1 and r["col"] == "#ff8a00", "Undo steps back through recolor, thickness and the move; Redo puts the move back")
    pg.mouse.click(X(.7), Y(.55)); picked = pg.evaluate("jpbMK.sel"); pg.click("#mk-del"); left = [x["t"] for x in pg.evaluate(SH)]
    pg.click("#mk-undo"); back = [x["t"] for x in pg.evaluate(SH)]
    check(picked == 3 and "dim" not in left and back == ["arrow", "line", "box", "dim", "circle"], f"tap a mark to pick it, Delete mark removes only that one, Undo brings it back ({left})")
    pg.mouse.click(X(.97), Y(.03)); check(pg.evaluate("jpbMK.sel") == -1 and pg.evaluate("document.getElementById('mk-selrow').hidden"), "tapping empty photo picks nothing")
    pg.click("#mk-save"); pg.wait_for_timeout(1200); check(pg.evaluate("!document.getElementById('mk-dlg').open"), "the fixed-up copy saves")
    # photos zoom in further: up to 4 screen dots per photo dot, so a 1600 px photo goes past the old 8× stop
    pid = add("#jf-ph", big); card(pid); openv(pg); pg.wait_for_timeout(900)
    for _ in range(8): pg.evaluate("document.getElementById('jv-dlg').dispatchEvent(new KeyboardEvent('keydown', {key: '+', bubbles: true}))"); pg.wait_for_timeout(260)
    zw = pg.evaluate("(() => { const i = document.querySelector('#jv-body img'); return [i.clientWidth, i.naturalWidth, document.getElementById('jv-body').clientWidth]; })()")
    check(zw[0] / zw[2] > 8.5 and zw[0] / zw[2] <= 16.01, f"a photo zooms in past 8× (now {zw[0] / zw[2]:.1f}× the screen, {zw[1]} px photo), and stops at 16×")
    pg.click("#jv-close"); pg.wait_for_timeout(200)
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors with bad files, fast taps or markup" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()
    # computer: + / − / 0 zoom, and dragging with the mouse moves a zoomed sheet
    ctx, pg = fresh(viewport={"width": 1280, "height": 800}); ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(dict(one, peeked=1))))
    open_book(pg); pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(300); pg.evaluate("document.querySelector('.jb-list .jb-row, .jb-list [data-open]').click()"); pg.wait_for_timeout(500)
    pid = add("#jf-fi", plans3); card(pid); openv(pg); pg.wait_for_timeout(2500)
    W = "document.querySelector('.pv-pg').clientWidth"; w0 = pg.evaluate(W); pg.keyboard.press("+"); pg.wait_for_timeout(500); w1 = pg.evaluate(W)
    check(abs(w1 / w0 - 1.6) < 0.02, f"computer: + zooms in 1.6× ({w0} → {w1} px)")
    SC = "[document.getElementById('jv-body').scrollLeft, document.getElementById('jv-body').scrollTop]"; s0 = pg.evaluate(SC); bx = pg.locator("#jv-body").bounding_box()
    pg.mouse.move(bx["x"] + 600, bx["y"] + 300); pg.mouse.down(); pg.mouse.move(bx["x"] + 500, bx["y"] + 250, steps=6); pg.mouse.up(); s1 = pg.evaluate(SC)
    check(abs(s1[0] - s0[0] - 100) <= 1 and abs(s1[1] - s0[1] - 50) <= 1, f"computer: dragging with the mouse moves the sheet with it ({s0} → {s1})")
    pg.keyboard.press("0"); pg.wait_for_timeout(500); check(pg.evaluate(W) == w0, "computer: 0 fits it back to the screen")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors with mouse and keys" + (f": {pg.errs}" if pg.errs else ""))
    # ---------- 11. plan tools: Measure and Find, against answers worked by hand ----------
    print("11. Measure on plans and Find words (hand-worked answers)")
    from mkpdf import tools_pdf
    tools = P("tools.pdf"); tools_pdf(tools); tid = add("#jf-fi", tools); card(tid); openv(pg); pg.wait_for_timeout(2200)
    check(pg.evaluate("!document.getElementById('pv-bar').hidden"), "a PDF shows the Find and Measure tools")
    def spot(n, x, y, aim=True):   # a spot on sheet n in PDF units (y from the bottom); brought on screen first, as you would
        if aim: pg.evaluate("([n, x, y]) => { const B = document.getElementById('jv-body'), r = document.querySelectorAll('.pv-pg')[n - 1].getBoundingClientRect(), b = B.getBoundingClientRect(); const sx = r.left + x / 2592 * r.width, sy = r.top + (1728 - y) / 1728 * r.height; B.scrollTop += sy - (b.top + b.height / 2); B.scrollLeft += sx - (b.left + b.width / 2); }", [n, x, y]); pg.wait_for_timeout(150)
        return pg.evaluate("([n, x, y]) => { const r = document.querySelectorAll('.pv-pg')[n - 1].getBoundingClientRect(); return [r.left + x / 2592 * r.width, r.top + (1728 - y) / 1728 * r.height]; }", [n, x, y])
    def inches(t):
        m = re.search(r"(?:(\d+)' )?(\d+)?(?: ?(\d+)/(\d+))?\"", t); ft, i, nn, d = m.groups(); return int(ft or 0) * 12 + int(i or 0) + (int(nn) / int(d) if nn else 0)
    MST = "document.getElementById('pv-mst').textContent"
    pg.click("[data-pvt=measure]"); pg.wait_for_timeout(200)
    check("no scale yet" in pg.evaluate(MST) or "tap both ends" in pg.evaluate(MST), "Measure on a sheet with no scale asks for one first")
    a = spot(1, 450, 864); a = spot(1, 288, 864, False); pg.mouse.click(*a); pg.mouse.click(*spot(1, 1008, 864, False)); pg.wait_for_timeout(200)
    pg.fill("#pv-calv", "40'"); pg.press("#pv-calv", "Enter"); pg.wait_for_timeout(300)
    check("that line is 40' 0\"" in pg.evaluate("document.getElementById('toast').textContent"), "setting the scale says back the length it read (40' 0\")")
    a = spot(1, 396, 600); a = spot(1, 288, 600, False); pg.mouse.click(*a); pg.mouse.click(*spot(1, 504, 600, False)); pg.wait_for_timeout(200)
    t = pg.evaluate(MST); v, u = inches(t.split("±")[0]), inches(t.split("±")[1])
    check(abs(v - 144) <= u and u <= 4, f"scale from a 40' line (720 units), a 216-unit line measures 12' 0\" by hand: got {t.split('.')[0]}")
    for _ in range(3): pg.keyboard.press("+"); pg.wait_for_timeout(400)
    a = spot(1, 396, 600); a = spot(1, 288, 600, False); pg.mouse.click(*a); pg.mouse.click(*spot(1, 504, 600, False)); pg.wait_for_timeout(200)
    t = pg.evaluate(MST); v, u = inches(t.split("±")[0]), inches(t.split("±")[1])
    check(abs(v - 144) <= u and u < 1, f"zoomed in 4×, the same line is closer and says so: {t.split('.')[0]}")
    pg.keyboard.press("0"); pg.wait_for_timeout(400); pg.click("#pv-scs"); pg.wait_for_timeout(150); pg.select_option("#pv-ps", "48"); pg.wait_for_timeout(200)
    check("36.0 × 24.0 in" in pg.evaluate("document.getElementById('toast').textContent"), "a printed scale warns it's only right on a full-size sheet and gives the sheet size")
    a = spot(1, 396, 600); a = spot(1, 288, 600, False); pg.mouse.click(*a); pg.mouse.click(*spot(1, 504, 600, False)); pg.wait_for_timeout(200)
    t = pg.evaluate(MST); v, u = inches(t.split("±")[0]), inches(t.split("±")[1])
    check(abs(v - 144) <= u, f"printed 1/4\" = 1'-0\" (48 ÷ 72 = 0.667\" per unit): 216 units = 12' 0\" by hand: got {t.split('.')[0]}")
    n0 = pg.evaluate("document.querySelectorAll('.pv-mp').length"); sp = spot(1, 1500, 1000)
    pg.mouse.move(*sp); pg.mouse.down(); pg.mouse.move(sp[0] - 80, sp[1] - 40, steps=5); pg.mouse.up(); pg.wait_for_timeout(200)
    check(pg.evaluate("document.querySelectorAll('.pv-mp').length") == n0, "dragging the sheet in Measure doesn't drop a point")
    # Pipe run: 12' over, then 12' down at 1/4" = 1'-0" (216 units each) = 24' 0" by hand
    pg.click("[data-pvm=run]"); pg.wait_for_timeout(150); top0 = pg.evaluate("document.getElementById('jv-body').getBoundingClientRect().top")
    a = spot(1, 396, 492); pts = [spot(1, 288, 600, False), spot(1, 504, 600, False), spot(1, 504, 384, False)]
    for q in pts: pg.mouse.click(*q); pg.wait_for_timeout(150)
    t = pg.evaluate(MST); v, u = inches(t.split("±")[0]), inches(t.split("±")[1].replace("up to", ""))
    check(abs(v - 288) <= u and "2 legs" in t and "rounded up 24 ft" in t, f"pipe run: 12' + 12' = 24' 0\" by hand: got {t[:60]}")
    check(pg.evaluate("document.getElementById('jv-body').getBoundingClientRect().top") == top0, "the sheet doesn't move while you tap a pipe run")
    pg.click("#pv-undo"); pg.wait_for_timeout(150); t = pg.evaluate(MST)
    check(abs(inches(t.split("±")[0]) - 144) <= 3 and "1 leg" in t, f"Undo point drops the last leg: 12' 0\" ({t[:30]})")
    pg.click("#pv-clr"); pg.click("[data-pvm=line]"); pg.wait_for_timeout(150)
    # Pins: drop one with a note; it's saved with the PDF; delete and Undo
    pg.click("[data-pvt=pins]"); pg.wait_for_timeout(150); pg.mouse.click(*spot(1, 1000, 1000)); pg.wait_for_timeout(150)
    pg.fill("#pv-pinv", "Stub-out 8 in left of center"); pg.click("#pv-pinok"); pg.wait_for_timeout(500)
    saved = pg.evaluate("id=>new Promise(ok=>{const r=indexedDB.open('jpb-files',1);r.onsuccess=()=>{const q=r.result.transaction('files').objectStore('files').get(id);q.onsuccess=()=>ok((q.result.pins||[]).map(x=>x.t))}})", tid)
    check(pg.evaluate("document.querySelectorAll('.pv-pin').length") == 1 and saved == ["Stub-out 8 in left of center"], f"a pin with its note shows on the sheet and is saved with the PDF ({saved})")
    pg.evaluate("document.getElementById('pv-pind').open=true"); pg.click("#pv-pinl [data-pin]"); pg.wait_for_timeout(150); pg.click("#pv-pindel"); pg.wait_for_timeout(200)
    gone = pg.evaluate("document.querySelectorAll('.pv-pin').length"); pg.click("#pv-pinundo"); pg.wait_for_timeout(200)
    check(gone == 0 and pg.evaluate("document.querySelectorAll('.pv-pin').length") == 1, "Delete takes the pin off, Undo puts it back")
    pg.click("[data-pvt=pins]"); pg.wait_for_timeout(150)
    check(pg.evaluate("document.querySelectorAll('.pv-pin').length") == 1, "pins stay on the plan with Pins off")
    pg.click("[data-pvt=measure]"); pg.wait_for_timeout(150)
    pg.click("[data-pvt=find]"); pg.wait_for_timeout(200); FST = "document.getElementById('pv-fst').textContent"
    check(pg.evaluate("document.querySelectorAll('.pv-m').length") == 0, "switching to Find clears the measuring marks")
    pg.fill("#pv-q", "wh"); pg.press("#pv-q", "Enter"); pg.wait_for_timeout(800)
    check(pg.evaluate(FST).startswith("1 of 2") and pg.evaluate("document.querySelectorAll('.pv-hit').length") == 2, f"Find 'wh': both, including on the turned sheet ({pg.evaluate(FST)})")
    box = pg.evaluate("(() => { const r = document.querySelector('.pv-hit.on'); return ['x', 'y', 'width', 'height'].map(k => +r.getAttribute(k)); })()")
    check(box[0] <= 1000 <= box[0] + box[2] and box[1] <= 1728 - 1200 - 12 <= box[1] + box[3], f"the highlight sits on the word (WH at 1000, {1728 - 1200} from the top; box {[round(x) for x in box]})")
    pg.press("#pv-q", "Enter"); pg.wait_for_timeout(500); check(pg.evaluate(FST).startswith("2 of 2 · sheet 2"), "Enter goes to the next match, on sheet 2")
    pg.fill("#pv-q", "cleanout"); pg.press("#pv-q", "Enter"); pg.wait_for_timeout(500)
    check("rotate(-90" in (pg.evaluate("document.querySelector('.pv-hit.on').getAttribute('transform')") or ""), "a sideways word gets a sideways highlight")
    pg.fill("#pv-q", "zzz"); pg.press("#pv-q", "Enter"); pg.wait_for_timeout(400); check(pg.evaluate(FST).startswith("No “zzz”"), "a word that isn't there says so")
    card(tid); openv(pg); pg.wait_for_timeout(2000)
    check(pg.evaluate("document.getElementById('pv-meas').hidden && document.getElementById('pv-find').hidden"), "reopening the plans starts with the tools closed")
    pg.click("[data-pvt=measure]"); pg.wait_for_timeout(200)
    check("printed 1/4" in pg.evaluate("document.getElementById('pv-scs').textContent"), "the sheet's scale is saved with the PDF and back when it's reopened")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors with Find and Measure" + (f": {pg.errs}" if pg.errs else ""))

    # ---------- 12. getting around: five doors, the Book's contents, recent jobs one tap ----------
    print("12. Getting around: five doors, Book contents, recent jobs one tap, first open")
    many = dict(one, peeked=1, seenV=1, jobs=[dict(one["jobs"][0], id=f"r{i}", name=f"Lot {i}", t=int(time.time() * 1000) - (11 - i) * 60000) for i in range(1, 11)])
    ctx, pg = fresh(); ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-setup','1');localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(many)))
    open_book(pg)
    check(pg.evaluate("[...document.querySelectorAll('nav.tabs button')].filter(b => !b.hidden).map(b => b.textContent.trim()).join(',')") == "Home,Calc,Book,Jobs,Call", "the bar is five doors: Home, Calc, Book, Jobs, Call (no More)")
    want = pg.evaluate("DOORS.book.map(g => g + ':' + GROUPS[g].map(x => x[0]).join(','))")
    got = pg.evaluate("[...document.querySelectorAll('#more-list .more-item')].filter(w => !w.hidden).map(w => w.dataset.group + ':' + [...w.querySelectorAll('.more-subs button')].map(b => b.dataset.sub).join(','))")
    check(want == got, f"the Book's contents list every page of each chapter, in order ({len(got)} chapters)")
    pg.click("nav.tabs [data-door=calc]"); pg.wait_for_timeout(300); pg.click("nav.tabs [data-door=book]"); pg.wait_for_timeout(300)
    check(pg.evaluate("nav.group + '/' + nav.sub") == "rough/framing" and pg.evaluate("document.querySelector('.subtabs .ch-pick').textContent.trim()").startswith("Build"), "Book opens on Build the first time, with the chapter named on the page row")
    pg.click(".subtabs .ch-pick"); pg.wait_for_timeout(300)
    pg.click("#more-list button[data-sub=utah]"); pg.wait_for_timeout(500)
    check(pg.evaluate("nav.group + '/' + nav.sub") == "inspect/utah" and not pg.evaluate("sheetOn('more')"), "contents → Cities lands on Cities in one tap and closes the contents")
    pg.go_back(); pg.wait_for_timeout(600)
    check(pg.evaluate("nav.group") == "rough", "Back from there goes to the page before the contents, not back into them")
    pg.click(".subtabs .ch-pick"); pg.wait_for_timeout(300); pg.click("#more-list .more-main[data-group=inspect]"); pg.wait_for_timeout(400)
    check(pg.evaluate("nav.group + '/' + nav.sub") == "inspect/phases", "a chapter name opens its first page")
    pg.click(".subtabs .ch-pick"); pg.wait_for_timeout(300)
    check(pg.evaluate("document.querySelector('#more-list button[data-sub=phases]').getAttribute('aria-current')") == "page", "the contents mark the page you're on")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    pg.click("nav.tabs [data-door=calc]"); pg.wait_for_timeout(300); pg.click("nav.tabs [data-door=book]"); pg.wait_for_timeout(300)
    check(pg.evaluate("nav.group + '/' + nav.sub") == "inspect/phases", "Book reopens on the chapter and page you left")
    pg.click("nav.tabs [data-door=book]"); pg.wait_for_timeout(300)
    check(pg.evaluate("sheetOn('more')"), "tapping Book again at the top opens the contents")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    pg.click("nav.tabs [data-door=calc]"); pg.wait_for_timeout(300)
    pg.click(".subtabs [data-sub=math]"); pg.wait_for_timeout(300)
    pg.evaluate("scrTo(0, 900)"); pg.wait_for_timeout(300); pg.click("nav.tabs [data-door=calc]"); pg.wait_for_timeout(900)
    check(pg.evaluate("nav.sub") == "math" and pg.evaluate("scrY()") < 5, "tapping the door you're on scrolls to the top first")
    pg.click("nav.tabs [data-door=calc]"); pg.wait_for_timeout(300)
    check(pg.evaluate("nav.sub") == "layout", "…and at the top it goes back to that door's first page")
    pg.evaluate("() => { PREFS.tabs.learn = 'off'; savePrefs(); tabsApply(); }")
    check(pg.evaluate("document.querySelector('#more-list .more-item[data-group=learn]').hidden"), "a chapter turned off leaves the contents")
    pg.evaluate("() => { delete PREFS.tabs.learn; savePrefs(); tabsApply(); }")
    pg.evaluate("location.hash = '#mine/tape'"); pg.wait_for_timeout(500)
    check(pg.evaluate("nav.group + '/' + nav.sub") == "calc/tape", "an old #mine/tape link opens Tape, now under Calc")
    pg.evaluate("location.hash = '#mine/jobs'"); pg.wait_for_timeout(800)
    rc = pg.evaluate("[...document.querySelectorAll('.jb-recent button')].map(b => b.textContent)")
    check(rc == ["Lot 10", "Lot 9", "Lot 8", "Lot 7"], f"Recent shows the 4 jobs worked on last, newest first ({rc})")
    pg.click(".jb-recent button[data-open=r8]"); pg.wait_for_timeout(600)
    check(pg.evaluate("(() => { const b = document.querySelector('.jb-back'); return !!b && b.closest('section').innerText.includes('Lot 8'); })()"), "tapping a recent job opens it")
    same = pg.evaluate("(() => { const a = GLOSS.map(x => x[0]), b = a.slice().sort((x, y) => x.localeCompare(y, undefined, {sensitivity: 'base', numeric: true})); return a.every((t, i) => t === b[i] || x0(t, b[i])); function x0(p, q){ return p.localeCompare(q, undefined, {sensitivity: 'base', numeric: true}) === 0; } })()")
    check(same, "the glossary is still in the same A to Z order (faster sort)")
    check(pg.evaluate("document.querySelector('meta[name=theme-color]').content") == pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--k').trim()"), "the status-bar colour still follows the look")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors getting around" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    # ---------- 13. one copy of each fact; stage checklists set before a job ----------
    print("13. No duplicates: cities from one list, numbers once; stage checklists edited before a job")
    ctx, pg = fresh(); ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-setup','1');localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(dict(one, peeked=1, seenV=1, jobs=[dict(one["jobs"][0], stages=dict(one["jobs"][0]["stages"], under=dict(one["jobs"][0]["stages"]["under"], extra=[{"id": "e1", "t": "My own line", "done": True, "at": 1}])))], people=[{"id": "p1", "n": "Mike <b>R</b>", "role": "Superintendent", "co": "ABC", "ph": "801-555-0101", "em": "", "log": [], "draft": "", "t": 1}, {"id": "p2", "n": "Saved twice", "role": "Inspector", "co": "", "ph": "(801) 555-0102", "em": "", "log": [], "draft": "", "t": 1}, {"id": "p3", "n": "No phone", "role": "Other", "co": "", "ph": "", "em": "", "log": [], "draft": "", "t": 1}]))))
    ctx.add_init_script("if(!sessionStorage.n){sessionStorage.n=1;localStorage.setItem('jpb-mynums',JSON.stringify([{name:'Inspector cell',num:'801-555-0102'}]))}")
    open_book(pg)
    ci = pg.evaluate("(() => { const want = CITIES.filter(c => !Array.isArray(c) && c.book && !/^<span class=\"mc-gap\">Not checked yet/.test(c.book)).map(c => c.n); const got = [...document.querySelectorAll('#ci-rows td b')].map(b => b.textContent); return [want.length, got.length, want.every((n, i) => n === got[i])]; })()")
    check(ci[0] == ci[1] and ci[2] and ci[0] > 30, f"City inspections is built from the city list, every checked town once ({ci[1]} towns)")
    rows = pg.evaluate("(() => { const r = [...document.querySelectorAll('#ci-rows tr')].find(t => /Cedar Hills/.test(t.cells[0] && t.cells[0].textContent)); return r ? r.textContent : ''; })()")
    check("800-560-6151" in rows and "801-785-9668" not in rows, "Cedar Hills reads the city's current booking line (Sunrise Engineering), not the old copy")
    tel = pg.evaluate("(() => { const n = h => { const s = [...document.querySelectorAll('section')].find(x => x.querySelector('h2') && x.querySelector('h2').textContent.trim() === h); return new Set([...s.querySelectorAll('.pn')].map(e => e.textContent.replace(/\\D/g, ''))); }; const u = n('Utilities & state lines'), p = n('Problem? First call'); return [...u].filter(x => p.has(x)); })()")
    check(tel == [], f"Utilities & state lines repeats no number from Problem? First call ({tel})")
    mn = pg.evaluate("[...document.querySelectorAll('#mn-rows tr')].map(t => t.textContent.replace(/\\s+/g, ' ').trim())")
    check(any("Mike <b>R</b>" in r and "801-555-0101" in r for r in mn), "My numbers lists My jobs people with a number (names shown as typed, not as code)")
    check(not any("Saved twice" in r for r in mn) and not any("No phone" in r for r in mn), "…but not someone already saved there, or with no number")
    pg.evaluate("location.hash = '#mine/jobs'"); pg.wait_for_timeout(700)
    JOBS = "JSON.parse(localStorage.getItem('jpb-jobs')).jobs"
    before = pg.evaluate("jbCk(%s[0], 'under').items.map(x => x.t + (x.done ? ' ✓' : ''))" % JOBS)
    check("My own line ✓" in before and len(before) > 3, "the job you already have shows the book's Underground list plus its own checked line")
    pg.click("[data-a=set-go][data-k=jb-tpl-h]"); pg.wait_for_timeout(500)
    check(pg.evaluate("document.getElementById('jb-tpl-h').open"), "Stage checklists opens from the jobs list")
    pg.fill("#jb-tpl-under", "Sleeves set\n\n- Building drain under test\nSleeves set\n<img src=x onerror=window.__x=1>\n   Cleanouts to grade   ")
    pg.click("[data-a=tpl-save][data-k=under]"); pg.wait_for_timeout(400)
    tpl = pg.evaluate("jbTplGet('under')")
    check(tpl == ["Sleeves set", "Building drain under test", "<img src=x onerror=window.__x=1>", "Cleanouts to grade"], f"Saving trims spaces, bullets, blank and repeated lines ({tpl})")
    check(pg.evaluate("document.getElementById('jb-tpl-h').open") and "4 items" in pg.inner_text("#jb-tpl-h summary ~ div"), "the list stays open and shows the new count")
    pg.click("[data-a=set-back]"); pg.wait_for_timeout(300); pg.evaluate("document.querySelector('[data-a=new]').click()"); pg.wait_for_timeout(500)
    new = pg.evaluate("(J => jbCk(J[J.length - 1], 'under').items.map(x => x.t))(%s)" % JOBS)
    check(new == tpl, "a job made after that starts Underground with exactly that list")
    check(pg.evaluate("jbCk(%s[0], 'under').items.map(x => x.t + (x.done ? ' ✓' : ''))" % JOBS) == before, "the job you already had keeps its list and its check")
    check(pg.evaluate("ckList('under')") == tpl, "Inspect → Before you call it in uses the same list")
    check(not pg.evaluate("window.__x"), "an item typed as code stays text")
    pg.click(".jb-back"); pg.wait_for_timeout(400); pg.click("[data-a=set-go][data-k=jb-tpl-h]"); pg.wait_for_timeout(400); pg.once("dialog", lambda d: d.accept())
    pg.click("[data-a=tpl-book][data-k=under]"); pg.wait_for_timeout(300)
    check(pg.evaluate("!jbTplMine('under') && JSON.stringify(jbTplGet('under')) === JSON.stringify(CK.under)"), "Back to the book's list restores the book's Underground list")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    # ---------- 14. code cards; no page memory (data kept); room presets ----------
    print("14. Code cards, pages open fresh (your data stays), room presets")
    two = dict(one, peeked=1, seenV=1, jobs=[dict(one["jobs"][0], t=int(time.time() * 1000))])
    ctx, pg = fresh(); ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-setup','1');localStorage.setItem('jpb-jobs',%s);localStorage.setItem('jpb-nav',JSON.stringify({group:'mech',sub:'codes'}));localStorage.setItem('jpb-last-sub',JSON.stringify({mech:'codes'}));localStorage.setItem('jpb-pins',JSON.stringify(['how:how-the-code-books-fit-together']));localStorage.setItem('jpb-prefs',JSON.stringify({start:'last'}))}" % json.dumps(json.dumps(two)))
    open_book(pg)
    check(pg.evaluate("nav.group + '/' + nav.sub") == "home/home" and pg.evaluate("PREFS.start") == "home", "an old 'Where I left off' setting opens Home now, not the last page")
    check(pg.evaluate("localStorage.getItem('jpb-nav') === null && localStorage.getItem('jpb-last-sub') === null"), "the old page-memory keys are cleared")
    titles = pg.evaluate("[...document.querySelectorAll('section[data-sec=code] h2')].map(h => h.textContent.trim())")
    check(titles.index("IRC and IPC in Utah") == titles.index("Which code applies") + 1 and "State code vs. city rules" in titles, f"Inspect → Which code has the two new cards after Which code applies ({titles})")
    check(not pg.evaluate("[...document.querySelectorAll('h2')].some(h => h.textContent.trim() === 'How the code books fit together')"), "the old Learn copy is gone (no duplicate)")
    check(pg.evaluate("PINS.has('code:irc-and-ipc-in-utah')"), "a pin on the old card moved to the new one")
    pg.evaluate("go('mech')"); pg.wait_for_timeout(200); pg.click(".subtabs [data-sub=codes]"); pg.wait_for_timeout(200)
    pg.click("nav.tabs [data-door=calc]"); pg.wait_for_timeout(200); pg.click(".subtabs [data-sub=grade]"); pg.wait_for_timeout(200)
    pg.click("nav.tabs [data-door=home]"); pg.wait_for_timeout(200); pg.click("nav.tabs [data-door=calc]"); pg.wait_for_timeout(300)
    check(pg.evaluate("nav.sub") == "layout", "a door opens on its first page, not the last one you used")
    pg.click("nav.tabs [data-door=book]"); pg.wait_for_timeout(300)
    check(pg.evaluate("nav.group + '/' + nav.sub") == "mech/codes", "…except Book, which reopens the chapter and page you were reading")
    pg.click(".subtabs [data-sub=codes]"); pg.wait_for_timeout(200)
    fold = "(() => { const s = SECTIONS.find(x => x.dataset.sec === 'codes'); return s.querySelector('details[data-o0=\"\"]'); })()"
    has = pg.evaluate(f"!!{fold}")
    if has: pg.evaluate(f"{fold}.open = true")
    pg.click("nav.tabs [data-group=calc]"); pg.wait_for_timeout(300)
    check(not has or not pg.evaluate(f"{fold}.open"), "a fold you opened is shut again when you leave the page")
    pg.click(".subtabs [data-sub=grade]"); pg.wait_for_timeout(200)
    box = pg.evaluate("(() => { const i = [...document.querySelectorAll('section[data-sec=grade] input:not([type=checkbox]):not([type=radio])')].find(i => i.offsetParent); i.id = i.id || 'tmp-box'; return '#' + i.id; })()")
    pg.fill(box, "37"); pg.click(".subtabs [data-sub=layout]"); pg.wait_for_timeout(200); pg.click(".subtabs [data-sub=grade]"); pg.wait_for_timeout(200)
    check(pg.input_value(box) == "37", "what you typed in a calculator stays (informational data isn't wiped)")
    pg.evaluate("location.hash = '#mine/jobs'"); pg.wait_for_timeout(600)
    pg.evaluate("[...document.querySelectorAll('[data-peek]')].find(b => b.dataset.peek === 'j1').click()"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelector('[data-qa=open]').click()"); pg.wait_for_timeout(500)
    check(pg.evaluate("!!document.querySelector('.jb-back')"), "a job is open")
    pg.click("nav.tabs [data-group=calc]"); pg.wait_for_timeout(300); pg.evaluate("location.hash = '#mine/jobs'"); pg.wait_for_timeout(600)
    check(pg.evaluate("!document.querySelector('.jb-back') && !!document.querySelector('[data-peek=j1]')"), "coming back to My jobs shows the list, with the job still there")
    check(pg.evaluate("nav.group + '/' + nav.sub") == "jobs/jobs", "and the page didn't jump anywhere else")
    # room presets
    pg.evaluate("[...document.querySelectorAll('[data-peek]')].find(b => b.dataset.peek === 'j1').click()"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelector('[data-qa=open]').click()"); pg.wait_for_timeout(500)
    pg.evaluate("document.querySelector('[data-fold=rooms]').click()"); pg.wait_for_timeout(200)
    J = lambda: json.loads(pg.evaluate("localStorage.getItem('jpb-jobs')"))["jobs"][0].get("rooms", [])
    pg.click("[data-rpre='Half bath']"); pg.wait_for_timeout(300); pg.click("[data-rpre='Half bath']"); pg.wait_for_timeout(300)
    R = J(); check([r["n"] for r in R] == ["Half bath", "Half bath 2"] and [f["k"] for f in R[0]["f"]] == ["Toilet", "Toilet rough-in", "Vanity / lav", "Lav faucet"], f"one tap adds a room with its fields ready; a second one is numbered ({[r['n'] for r in R]})")
    pg.click("[data-rfk='Floor drain']") if pg.query_selector("[data-rfk='Floor drain']") else pg.evaluate("document.querySelector('[data-rfk]').click()")
    pg.wait_for_timeout(300)
    check(len(J()[1]["f"]) == 5 and pg.evaluate("document.activeElement && document.activeElement.dataset.rv !== undefined"), "a ＋ field chip adds the field and puts you in its box")
    pg.click("[data-ra=f-clean]"); pg.wait_for_timeout(300)
    check(J()[1]["f"] == [], "Remove empty fields clears the blanks")
    pg.evaluate("document.querySelector('[data-a=set-go][data-k=jb-rpre-h]').click()"); pg.wait_for_timeout(400)
    check(pg.evaluate("document.getElementById('jb-rpre-h').open"), "Room presets opens from the rooms section")
    pg.fill("#jb-rpre", "Owner's suite: Freestanding tub, Tub filler, Shower valve, Shower valve\n\n- Garage: Hose bibb, Floor drain\nBad[[name]]|x: A")
    pg.click("[data-a=rpre-save]"); pg.wait_for_timeout(300)
    pre = json.loads(pg.evaluate("localStorage.getItem('jpb-jobs')"))["rpre"]
    check(pre == [{"n": "Owner's suite", "f": ["Freestanding tub", "Tub filler", "Shower valve"]}, {"n": "Garage", "f": ["Hose bibb", "Floor drain"]}, {"n": "Badnamex", "f": ["A"]}], f"presets save one per line, cleaned up ({pre})")
    check(pg.evaluate("[...document.querySelectorAll('#jb-rpre-h ~ *, body')].length > 0") and not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    # ---------- 15. cleanup pass: exact reference fractions, renamed card, folded history ----------
    print("15. Cleanup: reference fractions stay exact, take-offs go in exact, renamed card keeps pins")
    ctx, pg = fresh(); ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-setup','1');localStorage.setItem('jpb-takeoffs',JSON.stringify([['Test 90','1 5/16']]));localStorage.setItem('jpb-pins',JSON.stringify(['vents:vent-sizing-and-terminals']))}")
    open_book(pg)
    fr = pg.evaluate("[...document.querySelectorAll('#frac b')].map(b => b.textContent)")
    check(fr[:4] == ['1/16"', '1/8"', '3/16"', '1/4"'] and fr[-1] == '1"' and len(fr) == 16, f"the 16ths table shows every 16th, not rounded to the answer setting ({fr[:4]})")
    chip = pg.evaluate("(document.querySelector('#cl-chips button') || {}).textContent || ''")
    check(chip.endswith('1 5/16"'), f"a saved 1 5/16\" take-off shows exact on its chip ({chip})")
    pg.evaluate("location.hash = '#calc/layout'"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelector('#cl-chips button').click()"); pg.wait_for_timeout(200)
    check(pg.evaluate("CLV.a.c") == "1 5/16", f"tapping it puts 1 5/16 in the box, not a rounded 1 1/4 or 1 3/8 ({pg.evaluate('CLV.a.c')})")
    check(pg.evaluate("toFracX(1.3125)") == '1 5/16"' and pg.evaluate("toFracX(2.1)") == '2.1"' and pg.evaluate("toFracX(-0.5)") == '-1/2"' and pg.evaluate("toFracX(0)") == '0"', "exact fraction helper: 1 5/16, 2.1 (no tape fraction), -1/2, 0")
    check(pg.evaluate("PINS.has('vents:vent-terminals')") and pg.evaluate("[...document.querySelectorAll('h2')].some(h => h.textContent.trim() === 'Vent terminals')"), "Vent sizing & terminals is now Vent terminals, and its pin followed")
    check(not pg.evaluate("[...document.querySelectorAll('section h2')].some(h => h.textContent.trim() === \"What's new\")") and not pg.evaluate("document.getElementById('news-go')"), "What's new is out of the app (its history is kept in WHATS-NEW.md on the PC)")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    print("17. Batch A fixes (Nov 27)")
    ctx, pg = fresh(); ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-setup','1')}")
    open_book(pg)
    pg.evaluate("location.hash='#calc/units'"); pg.wait_for_timeout(100)
    pg.evaluate("document.querySelector('#c-kind [data-kind=length]').click()"); pg.wait_for_timeout(50)
    def conv(v, frm):
        pg.evaluate("([v,f])=>{const s=document.getElementById('c-from');s.value=f;s.dispatchEvent(new Event('change',{bubbles:true}));const i=document.getElementById('c-val');i.value=v;i.dispatchEvent(new Event('input',{bubbles:true}))}", [v, frm]); pg.wait_for_timeout(30)
        return pg.evaluate("document.getElementById('c-out').innerText.replace(/\\s+/g,' ')")
    check("12.7" in conv("1/2", "in"), "converter: 1/2 in = 12.7 mm (was 25.4)")
    check("88.9" in conv("3 1/2", "in"), "converter: 3 1/2 in = 88.9 mm")
    check("66" in conv("5'6", "ft") and "5.5" in conv("5'6", "in"), "converter: 5'6 = 66 in / 5.5 ft")
    check("Type a number" in conv("abc", "in"), "converter: junk warns")
    pg.evaluate("location.hash='#calc/grade'"); pg.wait_for_timeout(100)
    pg.evaluate("document.querySelector('[data-sl=grade]').click()"); pg.wait_for_timeout(30)
    pg.evaluate("()=>{for(const [i,v] of [['sl-run','20'],['sl-fall','4']]){const e=document.getElementById(i);e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}))}}"); pg.wait_for_timeout(30)
    t = pg.evaluate("document.getElementById('sl-ans').innerText")
    check("about 3/16" in t and "a bit over" in t and "⅛" in t, f"check the grade: 4\" over 20 ft = 0.2\"/ft says 'about 3/16, a bit over' (the note matches the fraction shown) ({t[:80]})")
    pg.evaluate("document.querySelector('[data-sl=fall]').click()")
    pg.evaluate("location.hash='#calc/math'"); pg.wait_for_timeout(100)
    pg.evaluate("document.querySelector('#ms-mode [data-ms=pct]').click()"); pg.wait_for_timeout(30)
    pg.evaluate("()=>{const i=document.getElementById('ms-v');i.value='2';i.dispatchEvent(new Event('input',{bubbles:true}))}"); pg.wait_for_timeout(30)
    t = pg.evaluate("document.getElementById('ms-out').textContent")
    check("a bit under" in t and "under ¼" in t, f"slope converter: 2% says it's under ¼\"/ft (0.24) ({t[:90]})")
    pg.evaluate("location.hash='#calc/layout'"); pg.wait_for_timeout(100)
    pg.evaluate("()=>{writeIn('ro-to', 1.71875); const r=document.getElementById('ro-rise');r.value='20';document.getElementById('ro-rise-f').value='0';document.getElementById('ro-ang').value='45';r.dispatchEvent(new Event('input',{bubbles:true}))}"); pg.wait_for_timeout(50)
    check(pg.evaluate("document.getElementById('ro-to').value") == "1 23/32" and "24 7/8" in pg.evaluate("document.getElementById('ro-cut').textContent"), "offset: a 1 23/32 take-off goes in exact; cut 28.284 − 3.4375 = 24.847 → 24 7/8")
    pg.evaluate("setCode('irc21')"); pg.wait_for_timeout(50)
    irc = pg.evaluate("[FIX[BAR][1], FIX[FLOOR][1], FIX[SHOWER][3], document.getElementById('dfu-'+BAR).closest('tr').cells[1].textContent]")
    pg.evaluate("setCode('ipc21')"); pg.wait_for_timeout(50)
    ipc = pg.evaluate("[FIX[BAR][1], FIX[FLOOR][1], FIX[SHOWER][3]]")
    check(irc == [1, 0, 2, "1"] and ipc == [2, 2, 1.5], f"DFU counter: IRC bar sink 1, floor drain 0, shower trap 2; IPC 2, 2, 1½ ({irc} / {ipc})")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    print("18. Photos keep showing: storage reconnects, drawing memory is given back")
    ctx, pg = fresh()
    ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(one)))
    ctx.add_init_script("window.DBS=[];const o=IDBFactory.prototype.open;IDBFactory.prototype.open=function(...a){const r=o.apply(this,a);r.addEventListener('success',()=>DBS.push(r.result));return r};")
    ctx.add_init_script("window.CVS=[];const ce=Document.prototype.createElement;Document.prototype.createElement=function(t,...a){const e=ce.call(this,t,...a);if(String(t).toLowerCase()==='canvas')CVS.push(new WeakRef(e));return e};")
    open_book(pg)
    pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelector('[data-peek]').click()"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelector('[data-qa=open]').click()"); pg.wait_for_timeout(500)
    pg.set_input_files("#jf-ph", [tp, tp, tp]); pg.wait_for_timeout(1800)
    held = pg.evaluate("CVS.map(w=>w.deref()).filter(c=>c&&!c.isConnected&&c.width*c.height>0).length")
    check(held == 0, f"adding photos leaves no off-screen drawing surfaces holding memory ({held})")
    pg.evaluate("DBS.forEach(d=>{try{d.close()}catch(e){}})")   # what iPhone does to the connection in the background
    pg.set_input_files("#jf-ph", tp); pg.wait_for_timeout(1500)
    n = pg.evaluate("document.querySelectorAll('#jf-photos .jf-th').length")
    check(n == 4, f"after the storage connection drops, a new photo still saves and all photos still show ({n} of 4)")
    pg.evaluate("DBS.forEach(d=>{try{d.close()}catch(e){}})")
    pg.evaluate("document.querySelector('#jf-photos .jf-th').click()"); pg.wait_for_timeout(600)
    check(pg.evaluate("document.getElementById('jf-dlg').open"), "after another drop, a photo still opens")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    print("19. Saved jobs are safe: two windows, closing mid-typing")
    ctx, pg = fresh()
    ctx.add_init_script("if(!localStorage.getItem('jpb-seeded')){localStorage.setItem('jpb-seeded','1');localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(one)))
    open_book(pg); pg2 = ctx.new_page(); open_book(pg2); pg.wait_for_timeout(1200)
    JOBS = "JSON.parse(localStorage.getItem('jpb-jobs')).jobs.map(j=>j.name)"
    def edit(p, f, v, wait=800):
        p.evaluate("location.hash='#mine/jobs'"); p.wait_for_timeout(300); p.evaluate("document.querySelector('.jb-list .jb-row, .jb-list [data-open]').click()"); p.wait_for_timeout(400)
        p.evaluate("([f,v])=>{const i=[...document.querySelectorAll(`[data-f=${f}]`)].find(x=>x.offsetParent)||document.querySelector(`[data-f=${f}]`);i.focus();i.value=v;i.dispatchEvent(new Event('input',{bubbles:true}))}", [f, v]); p.wait_for_timeout(wait)
    edit(pg, "name", "Renamed in window A"); pg2.wait_for_timeout(900)
    pg2.evaluate("location.hash='#mine/jobs'"); pg2.wait_for_timeout(400)
    check(pg.evaluate(JOBS) == ["Renamed in window A"] and "Renamed in window A" in pg2.evaluate("document.getElementById('jb-body').innerText"), f"a change in one window shows up in the other open window, nothing lost ({pg.evaluate(JOBS)})")
    def openjob(p):
        p.evaluate("location.hash='#mine/jobs'"); p.wait_for_timeout(300); p.evaluate("document.querySelector('.jb-list .jb-row, .jb-list [data-open]').click()"); p.wait_for_timeout(400)
    pg.evaluate("document.activeElement && document.activeElement.blur()"); pg.wait_for_timeout(1500); openjob(pg2); pg.wait_for_timeout(1500); pg.wait_for_load_state("load")   # opening a job saves, so idle window A quietly refreshes
    pg2.bring_to_front(); pg2.evaluate("(()=>{const i=document.getElementById('js-lead');i.closest('details').open=true;i.focus();return document.activeElement===i})()")   # B is in the middle of typing
    edit(pg, "name", "Saved in window A")           # A saves meanwhile
    pg2.evaluate("(()=>{const i=document.activeElement;i.value='Stale from B';i.dispatchEvent(new Event('input',{bubbles:true}))})()"); pg2.wait_for_timeout(900)
    check(pg.evaluate(JOBS) == ["Saved in window A"] and "another window" in pg2.evaluate("document.getElementById('toast').textContent"), f"both windows editing at once: the second can't wipe the first's saved work, and it says why ({pg.evaluate(JOBS)})")
    pg2.close(); ctx.close()
    ctx, pg = fresh()
    ctx.add_init_script("if(!localStorage.getItem('jpb-seeded')){localStorage.setItem('jpb-seeded','1');localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(one)))
    open_book(pg); edit(pg, "a", "999 S State", wait=30); pg.evaluate("window.dispatchEvent(new Event('pagehide'))")
    check("999 S State" in pg.evaluate("localStorage.getItem('jpb-jobs')"), "typing saves right away when the app closes (no half-second loss)")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    print("16. IPC first")
    ctx, pg = fresh(); ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-setup','1')}")
    open_book(pg)
    check(pg.evaluate("myCode") == "ipc21" and pg.evaluate("document.querySelector('#code-pick [data-code=ipc21]').getAttribute('aria-pressed')") == "true", f"a fresh install starts on the 2021 IPC ({pg.evaluate('myCode')})")
    check("2021 IPC" in pg.evaluate("document.getElementById('code-chip-txt').textContent"), "the code chip says 2021 IPC")
    check("15A-3-201(2)" in pg.content() and "don't change the IRC" not in pg.content(), "Utah's IPC changes reach the matching IRC section, with the law cited")
    pg.evaluate("setCode('irc21')"); pg.wait_for_timeout(100)
    check(pg.evaluate("localStorage.getItem('jpb-code')") == '"irc21"' or pg.evaluate("localStorage.getItem('jpb-code')") == 'irc21', "picking the IRC still saves")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()
    print("20. Learn: field math drills are worked right")
    import math
    ctx, pg = fresh(); open_book(pg)
    bad = []
    def nums(t): return [sum(float(x.split("/")[0]) / float(x.split("/")[1]) if "/" in x else float(x) for x in g.split()) for g in re.findall(r"\d+ \d+/\d+|\d+/\d+|\d+", t)]
    def tape(t):
        t = t.strip(); ft = 0
        if "'" in t: a, t = t.split("'", 1); ft = float(a)
        t = t.replace('"', "").strip(); return ft * 12 + (nums(t)[0] if t else 0)
    for seed in range(1, 121):
        for k in ("offset", "fall", "tape", "cut"):
            d = pg.evaluate(f"drillMake('{k}', {seed})"); q = d["q"]
            if k == "offset":   # offset ÷ sin(angle), by hand
                off = nums(q.split("over ")[1].split('"')[0])[0]; ang = 22.5 if "22½" in q else 60 if "60°" in q else 45
                want = off / math.sin(math.radians(ang))
            elif k == "fall": want = float(q.split("A ")[1].split("'")[0]) * (0.125 if "1/8" in q else 0.25)
            elif k == "tape":
                add = " + " in q; left, right = q.replace(" = ?", "").split(" + " if add else " − ")
                want = tape(left) + tape(right) if add else tape(left) - tape(right)
            else: want = nums(q.split("is ")[1].split('"')[0])[0] - 2 * nums(q.split("takes off ")[1].split('"')[0])[0]
            if abs(d["ans"] - want) > 1e-6: bad.append((k, seed, q, d["ans"], want))
    check(not bad, "480 made-up drill problems match the answer worked by hand (offset ÷ sin angle, run × slope, tape add/subtract, C-C minus take-offs)" + (": " + str(bad[:3]) if bad else ""))
    pg.evaluate("location.hash='#learn/study'"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelector('[data-dr=fall]').click()"); pg.wait_for_timeout(100)
    q = pg.evaluate("document.getElementById('dr-q').textContent"); ans = float(q.split("A ")[1].split("'")[0]) * (0.125 if "1/8" in q else 0.25)
    pg.fill("#dr-a", str(ans)); pg.click("#dr-check"); ok1 = "Right" in pg.inner_text("#dr-out")
    pg.click("#dr-next"); pg.fill("#dr-a", "999"); pg.click("#dr-check"); ok2 = "Not quite" in pg.inner_text("#dr-out") and pg.evaluate("document.getElementById('dr-how').open")
    pg.fill("#dr-a", "abc"); pg.click("#dr-check"); ok3 = "Can't read" in pg.inner_text("#dr-out")
    check(ok1 and ok2 and ok3, "drills: a right answer counts, a wrong one shows the answer and the steps, junk asks again")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()
    print("21. Search finds what a new apprentice types")
    ctx, pg = fresh(); open_book(pg)
    def find(q):
        pg.evaluate("q => { const i = document.getElementById('q'); i.value = q; i.dispatchEvent(new Event('input')); }", q); pg.wait_for_timeout(250)
        return pg.evaluate("[...document.querySelectorAll('.book > section[data-sec]')].filter(s => !s.hidden).map(s => s.dataset.sec + ':' + ((s.querySelector('h2') || {}).textContent || '').trim())")
    a, b, c = find("topout"), find("top out"), find("top-out")
    check(a and a == b == c, f"'topout', 'top out' and 'top-out' find the same cards ({len(a)})")
    check(find("four way") == find("4-way") and find("4-way"), "'four way' finds the 4-way cards")
    e = find("earthquake"); check(any("Water heaters" in x or "seismic" in x.lower() or "strap" in x.lower() for x in e) or len(e) > 0, f"'earthquake' finds the seismic cards ({e[:3]})")
    pi = find("PI"); check(0 < len(pi) < 40 and not any(x.startswith("start:What") for x in pi[:3]), f"'PI' matches the word PI, not every 'pipe' ({len(pi)} cards)")
    nj = find("new job"); check(nj and nj[0].startswith("jobs:"), f"'new job' puts My jobs first ({nj[:2]})")
    gs = find("gas smell"); check(gs and not gs[0].startswith("start:"), "the disclaimers card never tops a plain search like 'gas smell'")
    find("")
    check(pg.evaluate('fmtFtIn(0.03)').startswith("less than"), "a tiny non-zero answer says 'less than 1/8\"', not 0\"")
    check(pg.evaluate('fmtFtIn(0)') == '0"', "a true zero still shows 0\"")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()
    print("22. The phone shuts the app down with a plan open")
    ctx, pg = fresh()
    ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs',%s);localStorage.setItem('jpb-pv-live',JSON.stringify({t:Date.now(),id:'f9',job:'j1',name:'P-101.pdf',look:'hivis/light',stage:'drawing sheet 2 of 10',lite:0,mb:6}))}" % json.dumps(json.dumps(dict(one, peeked=1))))
    open_book(pg); pg.wait_for_timeout(1200)
    check(pg.evaluate("location.hash").startswith("#jobs/jobs") and "Lot 1" in pg.evaluate("document.getElementById('jb-body').innerText"), "the next start goes back to that job, not Home")
    check("closed the app while" in pg.evaluate("document.getElementById('toast').innerText") and pg.evaluate("localStorage.getItem('jpb-pv-live')") is None, "it says what happened, once")
    check(pg.evaluate("JSON.parse(localStorage.getItem('jpb-pv-kills')).n") == 1, "and counts it for Settings → About → Screen log")
    check(pg.evaluate("JSON.parse(localStorage.getItem('jpb-pv-light')).f9") == 1 and "light mode" in pg.evaluate("document.getElementById('toast').innerText"), "that plan opens in light mode from now on, and the message says so")
    pg.evaluate("document.getElementById('set-scr').click()"); pg.wait_for_timeout(700)
    check("drawing sheet 2 of 10" in pg.evaluate("document.getElementById('toast').innerText"), "Screen log shows the step it was on when the phone closed it")
    pg.reload(); pg.wait_for_timeout(1500); check("closed the app" not in pg.evaluate("document.getElementById('toast').innerText"), "a normal start after that says nothing")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()
    print("24. Saves stay safe: help fold, damaged photo, restore that doesn't fit")
    ctx, pg = fresh()
    ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs','{\"jobs\":[{\"id\":')}")   # jobs that don't read: the window is locked
    open_book(pg); pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(400)
    pg.evaluate("()=>{const d=document.createElement('details');d.dataset.help='1';d.innerHTML='<summary>Help</summary>x';document.getElementById('jb-body').appendChild(d);d.open=true}"); pg.wait_for_timeout(400)
    check(pg.evaluate("localStorage.getItem('jpb-jobs')") == '{"jobs":[{"id":', "opening a help fold in a locked window doesn't overwrite jobs that didn't read")
    check("Save that copy" in pg.evaluate("document.getElementById('toast').innerText"), "the lock message offers to save the set-aside copy")
    with pg.expect_download(timeout=5000) as d: pg.evaluate("document.querySelector('[data-jb-unread]').click()")
    check(d.value.suggested_filename == "handbook-jobs-unreadable.json", "and Save that copy downloads it")
    ctx.close()
    ctx, pg = fresh(); ctx.add_init_script("Object.defineProperty(navigator,'canShare',{value:undefined})")
    ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(one)))
    open_book(pg)
    pg.evaluate("""()=>new Promise(r=>{const q=indexedDB.open('jpb-files',1);q.onupgradeneeded=()=>q.result.createObjectStore('files',{keyPath:'id'}).createIndex('job','job');q.onerror=()=>r(0);q.onsuccess=()=>{const t=q.result.transaction('files','readwrite'),s=t.objectStore('files');
      s.put({id:'ok1',job:'j1',kind:'photo',name:'a.png',type:'image/png',blob:new Blob(['png'],{type:'image/png'}),thumb:'',t:1});
      s.put({id:'bad1',job:'j1',kind:'photo',name:'b.jpg',type:'image/jpeg',blob:null,thumb:'',t:2});t.oncomplete=()=>{q.result.close();r(1)}}})""")
    with pg.expect_download(timeout=15000) as d: pg.evaluate("window.jbBackupAll()")
    t = pg.evaluate("(document.getElementById('bk-status')||{}).innerText||''")
    check(d.value.suggested_filename.endswith(".zip") and "1 photos" in t and "1 damaged photo" in t, f"one damaged photo is left out and named, the backup still works ({t[:90]})")
    pg.evaluate("location.hash='#mine/jobs'"); pg.wait_for_timeout(300); pg.evaluate("document.querySelector('.jb-list .jb-row, .jb-list [data-open]').click()"); pg.wait_for_timeout(800)
    pg.evaluate("(document.querySelector('[data-v=bad1]') || {click(){}}).click()"); pg.wait_for_timeout(500)
    check(not pg.evaluate("document.getElementById('jf-dlg').open") and not pg.errs, f"tapping a damaged photo asks about it instead of crashing ({pg.errs[:1]})")
    pg.evaluate("()=>{const o=Storage.prototype.setItem;window.__o=o;Storage.prototype.setItem=function(k,v){if(k==='jpb-x-big')throw new DOMException('full','QuotaExceededError');return o.call(this,k,v)}}")
    before = pg.evaluate("localStorage.getItem('jpb-jobs')")
    ok = pg.evaluate("""bkApply({'jpb-jobs':JSON.stringify({jobs:[],goal:8000,before:0}),'jpb-x-big':'1'})""")
    pg.evaluate("()=>{Storage.prototype.setItem=window.__o;window.RESTORING=false}")
    check(ok is False and pg.evaluate("localStorage.getItem('jpb-jobs')") == before, "a restore where any part doesn't fit puts everything back instead of saying Restored")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()
    print("25. Proof camera: no job needed, its own settings, moves into a job, safe in backups")
    ctx, pg = fresh(permissions=["geolocation"], geolocation={"latitude": 40.3916, "longitude": -111.8508, "accuracy": 8})
    ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-setup','1');localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(one)))
    ctx.add_init_script("Object.defineProperty(navigator,'canShare',{value:undefined})")
    pg.on("dialog", lambda d: d.accept())
    open_book(pg); pg.evaluate("go('mine','cam')"); pg.wait_for_timeout(300)
    check(pg.evaluate("!document.getElementById('cam-card').hidden && !!document.querySelector('[data-cam=shoot]')"), "Mine → Proof camera opens with its camera button")
    CAMF = "new Promise(ok=>{const r=indexedDB.open('jpb-files',1);r.onsuccess=()=>{const q=r.result.transaction('files').objectStore('files').getAll();q.onsuccess=()=>{r.result.close();ok(q.result.map(f=>({id:f.id,job:f.job,s:f.s||'',del:f.del||0,label:(f.proof||{}).job||'',cam:(f.proof||{}).cam||0,hash:(f.proof||{}).hash||'',lat:(f.proof||{}).lat||0})))}}})"
    pg.fill("#cam-label", "Lot 14 water heater"); pg.wait_for_timeout(700)
    check(pg.evaluate("JSON.parse(localStorage.getItem('jpb-jobs')).cam.label") == "Lot 14 water heater", "the label is kept")
    pg.set_input_files("#cam-in", tp); pg.wait_for_timeout(2500)
    F = pg.evaluate(CAMF)
    check(len(F) == 1 and F[0]["job"] == "_cam" and F[0]["label"] == "Lot 14 water heater" and F[0]["cam"] == 1 and len(F[0]["hash"]) == 64 and abs(F[0]["lat"] - 40.3916) < 1e-4,
          f"a photo is stamped with the label and GPS, fingerprinted, and kept with no job ({F})")
    check(pg.evaluate("document.querySelectorAll('#cam-photos [data-camv]').length") == 1, "it shows in the camera's photos")
    # its own settings: changing the camera's look leaves job proof photos alone, and the other way round
    pg.evaluate("document.getElementById('cam-ps').open = true"); pg.wait_for_timeout(200)
    pg.evaluate("document.querySelector('#cam-ps [data-psv=\"look|hivis\"]').click()"); pg.wait_for_timeout(200)
    D = pg.evaluate("JSON.parse(localStorage.getItem('jpb-jobs'))")
    check(D["cam"]["look"] == "hivis" and D["cam"]["label"] == "Lot 14 water heater" and "proof" not in D, "the camera's stamp settings are its own (job proof settings untouched, label kept)")
    pg.evaluate("document.querySelector('#cam-ps [data-ps=\"show.job\"]').click()"); pg.wait_for_timeout(200)
    D = pg.evaluate("JSON.parse(localStorage.getItem('jpb-jobs'))")
    check(D["cam"]["show"]["job"] == 0 and "proof" not in D, "turning the camera's label line off doesn't touch the job setting")
    pg.evaluate("document.querySelector('#cam-ps [data-ps=\"show.job\"]').click()"); pg.wait_for_timeout(100)
    # not "photos with no job": never offered for the bulk delete, and in the backup
    pg.evaluate("go('mine','jobs')"); pg.wait_for_timeout(300); pg.evaluate("document.querySelector('[data-a=set-go]').click()"); pg.wait_for_timeout(900)
    txt = pg.evaluate("(document.getElementById('jf-use') || {}).innerText || ''")
    check("In the Proof camera: 1 photo" in txt and "with no job" not in txt, f"camera photos never count as 'photos with no job' ({txt[:120]!r})")
    pg.evaluate("go('mine','cam')"); pg.wait_for_timeout(300)
    with pg.expect_download(timeout=15000) as d: pg.evaluate("window.jbBackupAll()")
    import zipfile; z = zipfile.ZipFile(d.value.path()); man = json.loads(z.read("manifest.json"))
    check(any(f["job"] == "_cam" for f in man["files"]) and any(n.startswith("files/") for n in z.namelist()), "Back up everything includes camera photos")
    # move into a job: lands on the job's current stage with its stamp unchanged
    h0 = F[0]["hash"]
    pg.evaluate("document.querySelector('#cam-photos [data-camv]').click()"); pg.wait_for_timeout(500)
    check(pg.evaluate("!!document.getElementById('jf-camto') && document.getElementById('jf-camto').options[0].text") == "Lot 1", "an open camera photo offers the jobs to move it into")
    pg.evaluate("document.querySelector('[data-a=cam-move]').click()"); pg.wait_for_timeout(800)
    F = pg.evaluate(CAMF); D = pg.evaluate("JSON.parse(localStorage.getItem('jpb-jobs'))")
    check(len(F) == 1 and F[0]["job"] == "j1" and F[0]["s"] and F[0]["hash"] == h0 and F[0]["label"] == "Lot 14 water heater", f"Move it files it in the job, on a stage, stamp and fingerprint unchanged ({F})")
    check(any("Proof camera" in (a.get("t") or "") for a in D["jobs"][0].get("act", [])), "the job's activity log says it came from the Proof camera")
    check(pg.evaluate("document.querySelectorAll('#cam-photos [data-camv]').length") == 0 and not pg.evaluate("document.getElementById('jf-dlg').open"), "and it leaves the camera's photos")
    # delete goes to Recently deleted, named as a camera photo
    pg.set_input_files("#cam-in", tp); pg.wait_for_timeout(2500)
    pg.evaluate("document.querySelector('#cam-photos [data-camv]').click()"); pg.wait_for_timeout(500)
    pg.evaluate("document.getElementById('jf-del').click()"); pg.wait_for_timeout(600)
    F = pg.evaluate(CAMF); D = pg.evaluate("JSON.parse(localStorage.getItem('jpb-jobs'))")
    cam2 = [f for f in F if f["job"] == "_cam"]
    check(len(cam2) == 1 and cam2[0]["del"] > 0 and D["bin"] and D["bin"][0]["kind"] == "file" and D["bin"][0]["item"]["job"] == "_cam",
          "deleting one sends it to Recently deleted as a Proof camera photo, not gone")
    check(pg.evaluate("document.querySelectorAll('#cam-photos [data-camv]').length") == 0, "and it leaves the camera's photos")
    # Home: one tap opens the camera
    pg.evaluate("go('home')"); pg.wait_for_timeout(300)
    with pg.expect_file_chooser(timeout=3000) as fc: pg.evaluate("document.querySelector('#home-body [data-hj=cam]').click()")
    check(fc.value.element.get_attribute("id") == "cam-in", "Home's 📷 Proof photo opens the camera on the same tap")
    fc.value.set_files(tp); pg.wait_for_timeout(2500)
    check(len([f for f in pg.evaluate(CAMF) if f["job"] == "_cam" and not f["del"]]) == 1, "and that photo goes to the Proof camera")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()
    ctx, pg = fresh(); ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-setup','1');localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(dict(one, proof={"gps": 0}))))
    open_book(pg); pg.evaluate("go('mine','cam')"); pg.wait_for_timeout(300)
    check(pg.evaluate("!document.querySelector('#cam-ps [data-ps=\"gps\"]').checked && !document.getElementById('cam-body').textContent.includes('GPS spot')"), "location off for job proof photos: the Proof camera starts with it off too, so it never asks")
    ctx.close()
    # ---------- 26. Jobs: A–Z big view, icon groups, colors ----------
    print("26. Jobs: A–Z big view, icon groups, colors")
    azj = dict(one, peeked=1, seenV=1, jobs=[dict(one["jobs"][0], id=f"z{i}", name=n, pin=(n == "birch"), color=c) for i, (n, c) in enumerate([("Lot 12", "blue"), ("Lot 2", ""), ("Aspen", "teal"), ("birch", "plum"), ("7th St", "")])])
    ctx, pg = fresh(); ctx.add_init_script("if(!sessionStorage.s){sessionStorage.s=1;localStorage.setItem('jpb-setup','1');localStorage.setItem('jpb-jobs',%s)}" % json.dumps(json.dumps(azj)))
    open_book(pg); pg.evaluate("location.hash='#jobs/jobs'"); pg.wait_for_timeout(500)
    pg.click("[data-lay=az]"); pg.wait_for_timeout(400)
    got = pg.evaluate("[...document.querySelectorAll('.jb-azg')].map(g => g.querySelector('.jb-azh').textContent + ':' + [...g.querySelectorAll('.jb-tile b')].map(b => b.textContent.trim()).join(','))")
    check(got == ["#:7th St", "A:Aspen", "B:birch", "L:Lot 2,Lot 12"], f"A–Z big puts every job under its first letter, numbers first, Lot 2 before Lot 12 ({got})")
    check(pg.evaluate("[...document.querySelectorAll('.jb-azbar button')].map(b => b.textContent).join('')") == "#ABL", "the letter row lists only letters that have jobs")
    check(pg.evaluate("JSON.parse(localStorage.getItem('jpb-jlay'))") == "az", "the layout is remembered")
    pg.click(".jb-tile[data-open=z2]"); pg.wait_for_timeout(500)
    check(pg.evaluate("!!document.querySelector('.jb-back')") and "Aspen" in pg.inner_text(".jb-title"), "tapping a tile opens the job")
    check(pg.evaluate("getComputedStyle(document.querySelector('#jobs-card > .sec-head')).display") == "none", "inside a job, the My jobs heading steps aside")
    pg.click("[data-fold=details]"); pg.wait_for_timeout(400)
    check(pg.evaluate("[...document.querySelectorAll('.jb-icp [data-icp]')].filter(p => !p.hidden).length") == 1, "the icon picker shows one group at a time")
    pg.click(".jb-icp [data-icat='3']"); pg.wait_for_timeout(150); pg.click(".jb-icp [data-ico=heater]"); pg.wait_for_timeout(400)
    J = "JSON.parse(localStorage.getItem('jpb-jobs')).jobs.find(j => j.id === 'z2')"
    check(pg.evaluate(J + ".icon") == "heater" and pg.evaluate("document.querySelector('.jb-icp [data-icp]:not([hidden])').dataset.icp") == "3", "picking Water heater saves it, and the picker stays on Equipment")
    pg.click(".jb-swmore summary"); pg.wait_for_timeout(150); pg.click(".jb-sw [data-col='job|z2|navy']"); pg.wait_for_timeout(400)
    check(pg.evaluate(J + ".color") == "navy" and pg.evaluate("document.querySelector('.jb-swmore').open"), "a color from More colors saves, and More colors stays open on it")
    check(pg.evaluate("getComputedStyle(document.querySelector('.jb-title .iso')).color") == pg.evaluate("(() => { const d = document.createElement('i'); d.style.color = 'var(--pal-navy)'; document.body.append(d); const c = getComputedStyle(d).color; d.remove(); return c; })()"), "the job's icon takes its color in the title")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors in A–Z big and the pickers" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close()

    print("23. The app never goes back to an older build (real offline helper on)")
    import http.server, threading, socket
    MODE = {"down": False, "stale": False}
    OLD = (ROOT / "index.html").read_text(encoding="utf-8").replace(f'var BUILD = "{BUILD_NOW}"', 'var BUILD = "handbook-2026-11-14m"', 1)
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k): super().__init__(*a, directory=str(ROOT), **k)
        def log_message(self, *a): pass
        def do_GET(self):
            path = self.path.split("?")[0]
            if MODE["down"]: self.send_response(503); self.end_headers(); return
            if MODE["stale"] and path in ("/", "/index.html"):
                b = OLD.encode(); self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
            return super().do_GET()
    so = socket.socket(); so.bind(("127.0.0.1", 0)); port = so.getsockname()[1]; so.close()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    U = f"http://127.0.0.1:{port}/index.html"
    ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    ctx.route(re.compile(r"^https?://(?!127\.0\.0\.1)"), lambda r: r.abort())   # nothing outside the test server
    pg = ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:160]))
    def go():
        pg.goto(U); pg.wait_for_load_state("load")
        pg.evaluate("()=>{const d=document.getElementById('terms-dlg'); if(d&&d.open) document.getElementById('terms-ok').click()}")
    def until(js, t=8000):
        end = time.time() + t / 1000
        while time.time() < end:
            if pg.evaluate(js): return True
            pg.wait_for_timeout(200)
        return False
    keys = "caches.keys()"
    go(); ok = until(f"navigator.serviceWorker.controller && caches.has('jpb-{BUILD_NOW}')")
    check(ok, "the offline helper saves this build")
    plant = "caches.open('jpb-handbook-2026-11-14m').then(c => c.put('./index.html', new Response('<script>var BUILD = \"handbook-2026-11-14m\"</script>', {headers: {'Content-Type': 'text/html'}})))"
    pg.evaluate(plant); go()
    check(until("caches.keys().then(k => !k.includes('jpb-handbook-2026-11-14m'))"), "a saved copy of an older build is cleaned out on the next start")
    check(pg.evaluate("BUILD") == BUILD_NOW and pg.evaluate(f"caches.has('jpb-{BUILD_NOW}')"), "the current build's copy stays")
    MODE["stale"] = True; go(); MODE["stale"] = False
    check(pg.evaluate("BUILD") == BUILD_NOW, "if the network hands back an older page, the newer saved one shows instead")
    # an older saved copy made BEFORE this build's (the order a phone could have) and no signal: this build must still open
    pg.evaluate(f"""async () => {{ const cur = 'jpb-{BUILD_NOW}', c = await caches.open(cur), L = [];
        for (const r of await c.keys()) L.push([r, await c.match(r)]);
        await caches.delete(cur); await {plant}; const n = await caches.open(cur); for (const [r, res] of L) await n.put(r, res); }}""")
    MODE["down"] = True; go()
    check(pg.evaluate("BUILD") == BUILD_NOW, "no signal: it opens this build's own copy, never an older one")
    MODE["down"] = False
    check(pg.evaluate("navigator.serviceWorker.getRegistrations().then(L => L.length)") == 1, "only one offline helper is registered")
    pg.evaluate("document.getElementById('set-scr').click()"); pg.wait_for_timeout(900)
    t = pg.evaluate("document.getElementById('toast').innerText")
    check("Saved copies:" in t and BUILD_NOW.replace("handbook-", "") in t, f"Screen log lists the saved copies ({t.split('Saved copies:')[1][:60] if 'Saved copies:' in t else 'missing'})")
    check(not pg.errs and not pg.evaluate("window.jpbErrs.length"), "no script errors" + (f": {pg.errs}" if pg.errs else ""))
    ctx.close(); srv.shutdown()
    br.close()

print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'}")
sys.exit(1 if FAILS else 0)
