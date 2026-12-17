"""Additional browser checks against an isolated store. No real provider or video."""
import os
import socket
import json
import threading
import tempfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright, expect

import app
import seed

ROOT=Path(__file__).resolve().parent
proof=ROOT/"evidence/phase2"
proof.mkdir(parents=True,exist_ok=True)

def exercise(browser,url,tmp):
    results=[]
    errors=[]
    keys=json.loads((tmp/"demo.json").read_text())
    def note(msg):
        results.append("PASS · "+msg)
        print(results[-1],flush=True)
    def page(user,hash,width=1440):
        mobile=width<700
        ctx=browser.new_context(viewport=dict(width=width,height=844 if mobile else 960),is_mobile=mobile,has_touch=mobile)
        assert ctx.request.post(url+"api/login",data={"name":user,"password":keys[user]}).ok
        p=ctx.new_page()
        p.set_default_timeout(6000)
        p.on("pageerror",lambda error:errors.append(str(error)))
        p.goto(url+"#"+hash)
        expect(p.locator("h1")).to_be_visible()
        return p
    def button(p,key):
        p.locator('[data-action="'+key+'"]').first.click()
    def confirm(p):
        p.locator("dialog .primary").click()
        expect(p.locator("dialog")).not_to_be_visible()
        expect(p.locator("main")).not_to_have_attribute("aria-busy","true")
    def shot(p,name):
        assert not errors,errors
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"),name
        p.screenshot(path=proof/(name+".png"),animations="disabled")
    def reload(p):
        p.reload()
        expect(p.locator("main h1")).to_be_visible()
    def plan_count(p,n):
        expect(p.locator(".snapshot")).to_have_count(n)

    a=page("Admin","admin")
    button(a,"weights")
    a.fill("[name=originality]","25")
    a.locator("dialog .primary").click()
    expect(a.locator("[role=alert]")).to_contain_text("100%")
    a.fill("[name=improvement]","35")
    confirm(a)
    expect(a.locator(".line").filter(has_text="Actual impact")).to_contain_text("35%")
    reload(a)
    expect(a.locator("section.panel ~ div.panel .line").filter(has_text="Originality")).to_contain_text("25%")
    shot(a,"weights")
    note("17 · Admin weights reject an invalid total, persist valid changes")
    button(a,"model:offline")
    a.select_option("dialog select","deepseek")
    confirm(a)
    expect(a.locator(".measure")).to_contain_text("0 / 8")
    p=page("Mira","idea/1/plan")
    button(p,"generate")
    expect(p.locator("dialog")).to_contain_text("API use may incur charges")
    shot(p,"consent")
    button(p,"localonly")
    plan_count(p,2)
    expect(p.locator(".snapshot").first).to_contain_text("No external processing")
    button(p,"generate")
    confirm(p)
    plan_count(p,3)
    expect(p.locator(".snapshot").first).to_contain_text("configure DeepSeek")
    shot(p,"fallback")
    assert a.request.get(url+"api/admin").json()["cloud"]["requests"]==0
    note("18 · Consent decline and missing credential create labelled offline proposals with zero requests")

    button(p,"edit")
    p.fill("dialog textarea","Build a walking map for students. Compare shaded crossings during a 10-day pilot. Budget USD 900 for temperature sensors. Show <b>literal</b> markup.")
    confirm(p)
    button(p,"generate")
    button(p,"localonly")
    plan_count(p,4)
    button(p,"compare")
    expect(p.locator("#differences details[open]").first).to_be_visible()
    expect(p.locator("#differences")).to_contain_text("900")
    p.select_option('dialog select[name="from"]',"1")
    expect(p.locator("#differences")).to_contain_text("#1")
    shot(p,"comparison")
    button(p,"close")
    note("19 · Non-destructive regeneration and side-by-side version selection")
    for action,fmt in [("export","html"),("json","json")]:
        with p.expect_download() as pending:
            button(p,action+":4")
        path=tmp/("download."+fmt)
        pending.value.save_as(path)
        raw=path.read_text(encoding="utf8")
        assert "900" in raw and "Offline demo" in raw
        if fmt=="json":
            data=json.loads(raw)["proposal"]
            assert data["id"]==4 and len(data["sections"])==9 and len(data["analysis"])==2
            assert all(x["sources"] for x in data["sections"])
        else:
            assert "<b>literal</b>" not in raw
            sheet=p.context.new_page()
            sheet.goto(path.as_uri())
            expect(sheet.locator("section")).to_have_count(11)
            expect(sheet.locator("blockquote").first).to_contain_text("SHA-256")
            shot(sheet,"export")
            sheet.close()
    note("20 · HTML and JSON downloads verified for source links, section count and escaped text")
    p.locator('a[href$="/analysis"]').first.click()
    expect(p.locator(".insight:visible")).to_have_count(2)
    shot(p,"analysis")
    p.locator('a[href$="/scores"]').click()
    expect(p.locator(".stack details.panel")).to_have_count(4)
    p.locator(".stack details.panel").first.locator("summary").click()
    expect(p.locator(".stack details.panel").first).to_contain_text("35%")
    expect(p.locator(".stack details.panel").last).to_contain_text("30%")
    note("21 · Disagreement, open questions, retained weight snapshots")
    m=page("Mira","idea/1/plan",390)
    button(m,"lang")
    expect(m.locator("html")).to_have_attribute("lang","zh-Hant")
    expect(m.locator(".snapshot")).to_have_count(4)
    button(m,"compare")
    expect(m.locator("#differences")).to_contain_text("段落")
    shot(m,"mobile-comparison")
    button(m,"close")
    m.locator('.tabs a[href$="/analysis"]').tap()
    expect(m.locator(".insight:visible")).to_have_count(2)
    shot(m,"mobile-analysis")
    note("22 · Mobile Traditional Chinese comparison and analysis tabs")
    v=page("Vale","idea/1/funding",390)
    button(v,"offer")
    v.fill("[name=amount]","800")
    v.fill("[name=terms]","Six-week test. Anonymous reporting.")
    confirm(v)
    p.locator('.tabs a[href$="/funding"]').click()
    button(p,"counter:1")
    p.fill("[name=amount]","900")
    p.fill("[name=terms]","Require accessible crossings in both districts.")
    confirm(p)
    reload(v)
    button(v,"rejected:1")
    confirm(v)
    v.locator(".timeline summary").tap()
    expect(v.locator(".timeline blockquote")).to_have_count(3)
    v.locator(".timeline").scroll_into_view_if_needed()
    shot(v,"negotiation")
    outsider=page("Noa","idea/1/funding")
    expect(outsider.locator(".timeline")).to_have_count(0)
    assert "accessible crossings" not in outsider.locator("body").inner_text()
    note("23 · Mobile simulation, counter and decline preserve three private turns")
    assert not errors,errors
    (proof/"browser2.txt").write_text("Chrome "+browser.version+" · 1440x960 / 390x844 · live provider disabled\n"+"\n".join(results)+"\n",encoding="utf8")

if __name__=="__main__":
    os.environ.update(DEEPSEEK_API_KEY="",IDEAFORGE_ALLOW_VAULT="0",IDEAFORGE_DAILY_CALLS="8")
    with tempfile.TemporaryDirectory() as d, socket.socket() as sock:
        os.environ["IDEAFORGE_DB"]=str(Path(d)/"browser.sqlite3")
        seed.seed()
        sock.bind(("127.0.0.1",0))
        server=uvicorn.Server(uvicorn.Config(app.app,log_level="warning",proxy_headers=False))
        th=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        th.start()
        try:
            with sync_playwright() as pw:
                b=pw.chromium.launch(channel="chrome")
                try:exercise(b,f"http://127.0.0.1:{sock.getsockname()[1]}/",Path(d))
                finally:b.close()
        finally:
            server.should_exit=True
            th.join(10)

