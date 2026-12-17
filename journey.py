"""Real browser acceptance and optional footage. Uses a fresh local store per run."""
from pathlib import Path
import os,sys,json,tempfile,time,threading,socket,contextlib
ROOT=Path(__file__).resolve().parent
os.environ["PLAYWRIGHT_BROWSERS_PATH"]=str(ROOT/".work/browsers")
os.environ.pop("IDEAFORGE_LOCAL_MODEL",None)
from playwright.sync_api import sync_playwright,expect
import uvicorn, seed, app
record="--record" in sys.argv
proof=ROOT/"evidence"/"phase2"
proof.mkdir(exist_ok=True)
out=ROOT/".work/raw"
out.mkdir(parents=True,exist_ok=True)
size=dict(width=1920,height=1080)
errors=[]
results=[]
title="Loop Library"
body="Students need laptops for short assignments. Build a campus lending desk for refurbished devices. A library grant would fund a pilot with 12 laptops. Track return rates for six weeks."
support="I support a small pilot. Our campus library already has a staffed loan desk."
oppose="I oppose keeping borrower histories. A lost device could expose student identities."
change="Use a local database with expiring loan codes to prevent identity leaks. Test 20 returns offline and verify that no personal records survive."
def note(msg):
    results.append("PASS · "+msg)
    print(results[-1],flush=True)

def run(browser,url,credentials):
    @contextlib.contextmanager
    def chapter(name,user=None,route="",mobile=False):
        global p
        opts={"viewport":dict(width=390,height=844) if mobile else size}
        if mobile: opts.update(is_mobile=True,has_touch=True)
        if record and not mobile:opts.update(record_video_dir=out,record_video_size=size)
        ctx=browser.new_context(**opts)
        if user:
            r=ctx.request.post(url+"api/login",data={"name":user,"password":credentials[user]})
            assert r.ok,r.text()
        p=ctx.new_page()
        p.set_default_timeout(5500)
        p.on("pageerror",lambda e:errors.append(str(e)))
        try:
            p.goto(url+"#"+route)
            ready()
            pause(550)
            yield
            pause(1100)
            assert not errors,errors
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"),name
        except Exception:
            print(p.locator("body").inner_text()[-1600:])
            p.screenshot(path=out/"error.png")
            raise
        finally:
            ctx.close()
        if record and not mobile:
            p.video.save_as(out/(name+".webm"))
            p.video.delete()
        note(name)
    def ready():
        p.wait_for_selector("main:not([aria-busy]) h1")
    def pause(ms):
        if record:p.wait_for_timeout(ms)
    def shot(name):
        p.screenshot(path=proof/(name+".png"),animations="disabled")
    def button(a):
        p.locator('[data-action="'+a+'"]').first.click()
    def fill(key,v,delay=18):
        f=p.locator('dialog [name="'+key+'"]')
        f.fill("")
        if record and delay: f.press_sequentially(str(v),delay=delay)
        else:f.fill(str(v))
    def submit():
        pause(550)
        p.locator("dialog button.primary").click()
        expect(p.locator("dialog")).not_to_be_visible()
        ready()
    def tab(key):
        p.locator('.tabs a[href$="/'+key+'"]').click()
        expect(p.locator(".tabs a.active")).to_have_attribute("href","#"+route+"/"+key)
        ready()
        pause(400)
    def center(loc):
        loc.evaluate("(e)=>e.scrollIntoView({block:'center',behavior:'smooth'})")
        p.wait_for_timeout(800)
    def contribute(kind,text):
        button("comment")
        p.select_option("dialog select",kind)
        fill("body",text,14)
        submit()
        target=p.get_by_text(text,exact=True)
        expect(target).to_be_visible()
        center(target)
    with chapter("01-publish","Mira","discover"):
        expect(p.locator(".card")).to_have_count(7)
        shot("discover")
        pause(1100)
        button("new")
        fill("title",title,48)
        fill("body",body,14)
        p.select_option('dialog [name="category"]',"Education")
        submit()
        expect(p.locator("h1")).to_have_text(title)
        route=p.url.split("#")[-1]
        shot("published")
    with chapter("02-support","Sol",route):
        contribute("support",support)
    with chapter("03-opposition","Noa",route):
        contribute("oppose",oppose)
        shot("opposition")
    with chapter("04-change","Sol",route):
        contribute("improvement",change)
        shot("change")
    with chapter("05-adopt","Mira",route):
        panel=p.locator(".panel").filter(has_text=change)
        center(panel)
        pause(800)
        panel.get_by_text("Adopt",exact=True).click()
        expect(panel.locator(".accepted")).to_be_visible()
        assert p.locator(".studio .body").inner_text()==body
        shot("adopted")
        pause(800)
        button("edit")
        fill("body",body+" Pilot condition: expire each loan code at return.",7)
        submit()
        tab("versions")
        expect(p.locator(".panel")).to_have_count(2)
        shot("history")
    with chapter("06-plan","Mira",route):
        tab("plan")
        button("generate")
        expect(p.locator(".section")).to_have_count(9)
        assert all(v for v in p.locator(".section blockquote").all_text_contents())
        assert "offline" in p.locator(".section").first.inner_text().lower()
        shot("proposal")
        for idx in (2,3,6):
            center(p.locator(".section").nth(idx))
            pause(750)
        shot("citations")
        p.locator('.section').nth(6).locator("blockquote button").first.click()
        expect(p.locator(".panel").filter(has_text=oppose)).to_be_visible()
        shot("trace")
    with chapter("07-score","Sol",route):
        tab("scores")
        row=p.locator("article").filter(has_text="Sol").first
        row.locator("summary").click()
        center(row)
        expect(row).to_contain_text("30%")
        expect(row).to_contain_text(change)
        shot("score")
        pause(1350)
        button("appeal")
        fill("reason","Please verify the offline return test before confirming my score.",22)
        submit()
        center(p.locator("article").last)
        expect(p.locator("article").last).to_contain_text("Please verify")
        shot("appeal")
    with chapter("08-review","Mira",route+"/scores"):
        row=p.locator("article").filter(has_text="Sol").first
        center(row)
        row.get_by_text("Review score").click()
        fill("score",48,100)
        fill("reason","I credit the design. The campus trial still needs evidence.",23)
        submit()
        expect(row).to_contain_text("Human review")
        center(row)
        shot("review")
    with chapter("09-admin","Admin","admin"):
        shot("admin")
        button("resolve:1")
        fill("response","The creator recorded the adjustment. Reopen after the pilot if needed.",19)
        submit()
        expect(p.locator(".resolved")).to_be_visible()
        shot("resolved")
        center(p.locator("summary").last)
        p.locator("summary").last.click()
        center(p.locator("summary").last)
        shot("audit")
    with chapter("10-offer","Vale","market"):
        p.locator("input[type=search]").press_sequentially("Loop",delay=95 if record else 1)
        p.locator("input[type=search]").press("Enter")
        expect(p.locator(".card")).to_have_count(1)
        p.get_by_text(title,exact=True).click()
        button("offer")
        fill("amount","2400",125)
        fill("terms","Six-week pilot. Publish aggregate return rates only. No equity.",25)
        submit()
        expect(p.locator("article")).to_contain_text("2,400")
        shot("offer")
    with chapter("11-decision","Mira",route):
        tab("funding")
        pause(900)
        button("accepted:1")
        pause(1300)
        submit()
        expect(p.locator(".accepted")).to_be_visible()
        shot("accepted")
        pause(850)
        button("alerts")
        expect(p.locator("dialog")).to_contain_text("simulated offer")
        shot("alerts")
    with chapter("12-mobile",None,"discover",True):
        button("login")
        fill("name","Noa",0)
        fill("password","intentionally-wrong",0)
        p.locator("dialog button.primary").click()
        expect(p.locator("dialog [role=alert]")).to_contain_text("401")
        shot("recovery")
        fill("password",credentials["Noa"],0)
        submit()
        expect(p.locator(".account")).to_be_visible()
        button("lang")
        expect(p.locator("h1")).to_have_text("探索創意")
        button("theme")
        expect(p.locator("html")).to_have_attribute("data-theme","dark")
        shot("mobile")
        p.get_by_text(title,exact=True).tap()
        ready()
        p.locator('[data-action="comment"]').tap()
        fill("body","請保留離線測試的匿名彙整結果。",0)
        submit()
        expect(p.get_by_text("請保留離線測試的匿名彙整結果。")).to_be_visible()
        button("save:"+route.split("/")[1])
        expect(p.locator(".bookmark")).to_have_class("square bookmark filled")
        shot("mobile-studio")
        p.reload()
        ready()
        expect(p.locator(".bookmark")).to_have_class("square bookmark filled")
        expect(p.locator(".tabs")).to_contain_text("貢獻分配")
        button("account")
        button("logout")
        expect(p.locator('[data-action="login"]')).to_be_visible()
        note("390x844 touch, failed login recovery, zh-Hant dark, persisted comment and bookmark, logout")
    with chapter("13-access",None,"discover",True):
        button("register")
        fill("name","River",0)
        fill("password","only-for-this-isolated-test",0)
        p.select_option("dialog select","member")
        submit()
        expect(p.locator(".account")).to_be_visible()
        p.goto(url+"#admin")
        expect(p.locator(".empty")).to_contain_text("403")
        p.locator(".empty a").click()
        ready()
        p.locator('input[type=search]').fill("missingXYZ")
        p.locator("input[type=search]").press("Enter")
        expect(p.locator(".empty")).to_be_visible()
        button("clear")
        expect(p.locator(".card")).to_have_count(8)
        note("UI registration, denied admin, empty search and retry")
    with chapter("14-navigation","Mira","",True):
        p.goto(url)
        ready()
        p.locator('input[type=search]').fill("Loop")
        p.locator('input[type=search]').press("Enter")
        expect(p.locator(".card")).to_have_count(1)
        p.get_by_text(title,exact=True).tap()
        expect(p.locator('h1')).to_have_text(title)
        p.locator('.skip').focus()
        p.keyboard.press("Enter")
        expect(p.locator('main')).to_be_focused()
        expect(p.locator('h1')).to_have_text(title)
        other=p.context.new_page()
        other.goto(url)
        other.locator(".account").click()
        other.locator('[data-action="logout"]').click()
        expect(p.locator('[data-action="login"]')).to_be_visible()
        expect(p.locator('[data-action="edit"]')).to_have_count(0)
        other.close()
        note("Root URL search, keyboard skip and cross-tab logout")
    with chapter("15-private","Mira","mine",True):
        button("new")
        fill("title","Private <strong>draft</strong>",0)
        fill("body","A private note with sample markup for an escaping test.",0)
        p.select_option('dialog [name=visibility]',"private")
        submit()
        expect(p.locator("h1")).to_have_text("Private <strong>draft</strong>")
        expect(p.locator("h1 strong")).to_have_count(0)
        p.locator('a[href="#market"]').click()
        expect(p.locator(".card")).to_have_count(8)
        expect(p.locator(".card").filter(has_text="Private <strong>")).to_have_count(0)
        p.route("**/api/ideas?*",lambda r:r.abort(),times=1)
        p.locator('#filters button').tap()
        expect(p.locator(".empty")).to_contain_text("Connection lost")
        button("retry")
        expect(p.locator(".card")).to_have_count(8)
        note("Private draft absent from market, escaped literal markup, network abort and retry")
    with chapter("16-admin-controls","Admin","admin",True):
        expect(p.locator("main")).to_contain_text("API requests since startup")
        button("model:offline")
        p.select_option("dialog select","ollama")
        submit()
        button("model:ollama")
        p.select_option("dialog select","offline")
        submit()
        expect(p.locator('[data-action="model:offline"]')).to_be_visible()
        shot("admin-mobile")
    note("No uncaught browser errors or document overflow at checked endpoints")
    (proof/"browser.txt").write_text("Playwright · Chrome "+browser.version+" · 1920x1080 / 390x844\n"+"\n".join(results)+"\n",encoding="utf8")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir=out) as tmp, socket.socket() as sock:
        os.environ["IDEAFORGE_DB"]=str(Path(tmp)/"journey.sqlite3")
        seed.seed()
        credentials=json.loads((Path(tmp)/"demo.json").read_text())
        sock.bind(("127.0.0.1",0))
        url=f"http://127.0.0.1:{sock.getsockname()[1]}/"
        server=uvicorn.Server(uvicorn.Config(app.app,log_level="warning",proxy_headers=False))
        thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            with sync_playwright() as pw:
                b=pw.chromium.launch(channel="chrome")
                try:run(b,url,credentials)
                finally:b.close()
        finally:
            server.should_exit=True
            thread.join(10)

