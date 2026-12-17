"""Role-separated acceptance journeys against a real, isolated SQLite file."""
import hashlib
import sqlite3
import sys
from contextlib import ExitStack, closing
from importlib.util import find_spec, module_from_spec

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def service(tmp_path, monkeypatch):
    """Load application state only after selecting the test store."""
    database = tmp_path / "review.sqlite3"
    monkeypatch.setenv("IDEAFORGE_DB", str(database))
    spec = find_spec("app")

    def launch():
        instance = module_from_spec(spec)
        monkeypatch.setitem(sys.modules, spec.name, instance)
        spec.loader.exec_module(instance)
        instance.init_db()
        assert database.is_file()
        return instance

    return launch


@pytest.fixture
def clients(service):
    instance = service()
    with ExitStack() as stack:
        def browser():
            return stack.enter_context(TestClient(instance.app))

        yield instance, browser


def expect(response, *codes):
    assert response.status_code in codes, (response.request.url.path, response.text[:300])
    return response.json()


def read(client, path):
    return expect(client.get("/api" + path), 200)


def post(client, path, **data):
    return expect(client.post("/api" + path, json=data), 200, 201)


def denied(client, path, **data):
    expect(client.post("/api" + path, json=data), 401, 403, 404)


def test_http_boundaries(clients):
    _, browser = clients
    client = browser()
    route = "/api/register"
    expect(client.post(route, headers={"Origin": "https://outside.invalid"}, json={}), 403)
    expect(client.post(route, headers={"Sec-Fetch-Site": "cross-site"}, json={}), 403)
    expect(client.post(route, json={"text": "a" * 66000}), 413)
    expect(client.post(route, data={"name": "Sample"}), 415)
    malformed = client.post(route, headers={"Content-Type": "application/json"}, content=b"{")
    assert expect(malformed, 400, 422)["detail"]
    assert malformed.headers["cache-control"] == "no-store"
    assert malformed.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in malformed.headers["content-security-policy"]
    assert client.get("/api/me", headers={"Host": "invalid.example"}).status_code == 400


PASSWORD = "Only-for-test-493!"
IDEA = {
    "title": "Shared Cooling Atlas",
    "body": (
        "Residents need a fast way to locate open cooling stations. "
        "Build an offline directory of public libraries and community halls. "
        "Can we pilot it with a local grant?"
    ),
    "category": "Climate",
    "visibility": "public",
}
SUPPORT = "Library staff can verify opening hours daily during the pilot."
OPPOSE = "I oppose location tracking because it creates a privacy risk for visitors."
CHANGE = "Cache station hours locally and expire the record after 24 hours to avoid stale listings."
TERMS = {"amount": 4200, "terms": "Research pilot contingent on an independent data review."}


def test_session_lifecycle(clients, tmp_path):
    _, browser = clients
    client = browser()
    credentials = {"name": "TestReader", "password": PASSWORD}
    registration = "/api/register"
    login = "/api/login"
    expect(client.post(registration, json={**credentials, "role": "admin"}), 400, 403, 422)
    expect(client.post(registration, json={**credentials, "role": "member"}), 200, 201)
    expect(client.post(registration, json={**credentials, "role": "member"}), 409)
    post(client, "/logout")
    denied(client, "/ideas", **IDEA)
    bad = client.post(login, json={**credentials, "password": "Incorrect-passphrase"})
    expect(bad, 401)
    assert "Incorrect-passphrase" not in bad.text
    good = client.post(login, json=credentials)
    expect(good, 200)
    assert "httponly" in good.headers["set-cookie"].lower()
    assert "samesite=" in good.headers["set-cookie"].lower()
    assert PASSWORD not in good.text
    with closing(sqlite3.connect(tmp_path / "review.sqlite3")) as db:
        stored, = db.execute("SELECT password FROM users").fetchone()
        token, = db.execute("SELECT token FROM sessions").fetchone()
        assert PASSWORD not in stored
        assert token == hashlib.sha256(client.cookies["if_session"].encode()).hexdigest()
    stale = browser()
    stale.cookies.update(client.cookies)
    post(client, "/logout")
    denied(stale, "/ideas", **IDEA)


def account(browser, name, role):
    client = browser()
    post(client, "/register", name=name, password=PASSWORD, role=role)
    user = read(client, "/me")["user"]
    assert (user["name"], user["role"]) == (name, role)
    return client


def admin_browser(clients):
    instance, browser = clients
    instance.create_admin("TestModerator", PASSWORD)
    client = browser()
    post(client, "/login", name="TestModerator", password=PASSWORD)
    return client


def identity(client):
    return read(client, "/me")["user"]["id"]


def new_idea(owner, **fields):
    return "/ideas/" + str(post(owner, "/ideas", **{**IDEA, **fields})["id"])


def comment(client, url, kind, body, **kwargs):
    return post(client, url + "/comments", kind=kind, body=body, **kwargs)["id"]


def alerts(client):
    return read(client, "/me")["notifications"]


def test_visibility_discovery_and_recovery(clients):
    _, browser = clients
    owner = account(browser, "TestCreator", "creator")
    guest = browser()
    reader = account(browser, "TestReader", "member")
    denied(reader, "/ideas", **IDEA)
    private = new_idea(owner, visibility="private")
    idea_id = read(owner, private)["idea"]["id"]
    for client in (guest, reader):
        expect(client.get("/api" + private), 403, 404)
        assert not read(client, "/ideas?q=Cooling")["ideas"]
    denied(reader, private + "/save")
    denied(reader, private + "/comments", kind="neutral", body=SUPPORT)
    other = account(browser, "TestPeer", "creator")
    denied(other, "/ideas", **{**IDEA, "title": "Workshop fork", "parent_id": idea_id})
    edit = {**IDEA, "status": "building"}
    invalid = owner.post("/api" + private + "/edit", json={**edit, "status": "unknown"})
    assert expect(invalid, 400, 422)["detail"]
    assert read(owner, private)["idea"]["visibility"] == "private"
    post(owner, private + "/edit", **edit)
    assert read(guest, private)["idea"]["body"] == IDEA["body"]
    for query in ("category=Health", "status=closed", "q=unrelated", "mine=1", "saved=1"):
        assert not read(reader, "/ideas?" + query)["ideas"]
    post(reader, private + "/save")
    result = read(reader, "/ideas?q=atlas&category=Climate&status=building&sort=hot&saved=1")
    assert [x["id"] for x in result["ideas"]] == [idea_id]
    fork = new_idea(other, title="Workshop fork", parent_id=idea_id)
    assert read(guest, fork)["idea"]["parent_id"] == idea_id
    denied(other, private + "/edit", **edit)
    post(owner, private + "/edit", **{**edit, "visibility": "private"})
    assert not read(reader, "/ideas?saved=1")["ideas"]


def test_collaboration_sources_appeals_and_revisions(clients):
    _, browser = clients
    admin = admin_browser(clients)
    owner = account(browser, "TestCreator", "creator")
    scout = account(browser, "TestScout", "collaborator")
    reviewer = account(browser, "TestVerifier", "collaborator")
    url = new_idea(owner)
    first = comment(scout, url, "support", SUPPORT)
    second = comment(reviewer, url, "oppose", OPPOSE)
    reply = "Could we publish a downloadable list instead of a live map?"
    comment(scout, url, "neutral", reply, parent_id=second)
    assert alerts(reviewer)
    proposal = comment(scout, url, "improvement", CHANGE)
    duplicate = reviewer.post("/api" + url + "/comments", json={"kind": "improvement", "body": CHANGE})
    expect(duplicate, 400, 409, 422)
    decision = f"/comments/{proposal}/decide"
    denied(scout, decision, status="accepted")
    post(owner, decision, status="accepted")
    alternate = comment(reviewer, url, "branch", "A possible alternative is to host a hotline for travelers.")
    post(owner, f"/comments/{alternate}/decide", status="rejected")
    assert alerts(scout)
    assert alerts(owner)
    detail = read(reviewer, url)
    assert detail["idea"]["support"] == detail["idea"]["oppose"] == 1
    assert {identity(scout), identity(reviewer)} <= {u["id"] for u in detail["collaborators"]}
    comments = {c["id"]: c for c in detail["comments"]}
    assert comments[proposal]["status"] == "accepted"
    assert comments[alternate]["status"] == "rejected"
    assert any(c["parent_id"] == second and c["body"] == reply for c in comments.values())
    assert comments[first]["body"] == SUPPORT

    post(scout, "/read")
    assert not any(not n["read"] for n in alerts(scout))
    denied(reviewer, url + "/generate", lang="en")
    post(owner, url + "/generate", lang="en")
    assert any(not n["read"] for n in alerts(scout))
    fresh = read(scout, url)
    assert fresh["versions"] == detail["versions"]
    assert fresh["idea"]["body"] == IDEA["body"]
    plan, = fresh["plans"]
    assert "offline" in plan["model"].lower()
    assert len(plan["sections"]) == 9
    cited = set()
    originals = {f"V{v['id']}": v["body"] for v in fresh["versions"]}
    originals.update({f"C{c['id']}": c["body"] for c in comments.values()})
    for section in plan["sections"]:
        assert section["label"] and section["text"] and section["sources"]
        for source in section["sources"]:
            assert source["ref"] and source["quote"]
            body = originals[source["ref"]]
            assert source["quote"] in body
            assert source["sha256"] == hashlib.sha256(body.encode()).hexdigest()
            cited.add(source["quote"])
    assert any(quote in OPPOSE for quote in cited)
    assert any(quote in CHANGE for quote in cited)
    scores = fresh["scores"]
    assert scores["model"]
    weights = {"originality": 30, "improvement": 30, "feasibility": 20, "verification": 15, "continuity": 5}
    assert scores["weights"] == weights
    for row in scores["rows"]:
        expected = {key: value * row["dimensions"][key] / 100 for key, value in weights.items()}
        assert row["calculation"] == expected
        assert row["score"] == pytest.approx(sum(expected.values()))
    rows = scores["rows"]
    assert sum(row["share"] for row in rows) == pytest.approx(100, abs=0.1)
    participant = next(row for row in rows if row["user_id"] == identity(scout))
    assert 0 < participant["score"] <= 100
    assert participant["evidence"] and len(participant["dimensions"]) == 5

    reason = "My accepted change had a measured cache expiry test."
    appeal = post(scout, url + "/appeals", reason=reason)["id"]
    review = {"user_id": identity(scout), "score": 73, "reason": "Verified pilot logs for cache expiry."}
    denied(scout, url + "/review", **review)
    post(owner, url + "/review", **review)
    resolution = "Accepted the pilot evidence and recorded human review."
    denied(owner, f"/appeals/{appeal}/resolve", response=resolution)
    assert any(a["reason"] == reason for a in read(admin, "/admin")["appeals"])
    post(scout, "/read")
    post(admin, f"/appeals/{appeal}/resolve", response=resolution)
    assert any(not n["read"] for n in alerts(scout))
    after = read(scout, url)
    assert after["appeals"][-1]["response"] == resolution
    assert reason not in str(read(reviewer, url)["appeals"])
    assert resolution not in str(read(reviewer, url)["appeals"])
    assert after["reviews"][-1]["score"] == review["score"]
    assert after["reviews"][-1]["reason"] == review["reason"]
    assert after["scores"] == scores

    post(scout, "/read")
    revision = {**IDEA, "body": IDEA["body"] + " Include printed guides.", "status": "building"}
    post(owner, url + "/edit", **revision)
    assert any(not n["read"] for n in alerts(scout))
    post(owner, url + "/generate", lang="zh")
    final = read(owner, url)
    assert [v["body"] for v in final["versions"]] == [IDEA["body"], revision["body"]]
    assert final["plans"][0] == plan and len(final["plans"]) == 2
    assert final["plans"][-1]["sections"][0]["title"] != plan["sections"][0]["title"]


def test_simulated_funding_confidentiality_and_replay(clients):
    _, browser = clients
    owner = account(browser, "TestCreator", "creator")
    investor = account(browser, "TestPatron", "investor")
    outsider = account(browser, "TestObserver", "investor")
    member = account(browser, "TestReader", "member")
    url = new_idea(owner)
    comment(member, url, "support", SUPPORT)
    post(owner, url + "/generate", lang="en")
    before = read(owner, url)
    offer_url = url + "/offers"
    denied(member, offer_url, **TERMS)
    denied(owner, offer_url, **TERMS)
    for invalid in [0, -200, 0.5]:
        r = investor.post("/api" + offer_url, json={**TERMS, "amount": invalid})
        expect(r, 400, 422)
    post(owner, "/read")
    offer = post(investor, offer_url, **TERMS)["id"]
    assert any(not n["read"] for n in alerts(owner))
    assert read(owner, url)["offers"][0]["terms"] == TERMS["terms"]
    for client in (browser(), outsider, member):
        assert read(client, url)["offers"] == []
        assert TERMS["terms"] not in client.get("/api" + url).text
    decide = f"/offers/{offer}/decide"
    denied(investor, decide, status="accepted")
    denied(outsider, decide, status="accepted")
    post(owner, decide, status="counter", amount=4000, terms="Limit phase one to three sites.")
    counter = read(investor, url)["offers"][-1]
    assert counter["status"] == "counter" and counter["amount"] == 4000
    denied(outsider, decide, status="accepted")
    post(investor, decide, status="rejected")
    assert read(owner, url)["offers"][-1]["status"] == "rejected"
    offer = post(investor, offer_url, **{**TERMS, "amount": 4050})["id"]
    decide = f"/offers/{offer}/decide"
    post(owner, decide, status="accepted")
    replay = owner.post("/api" + decide, json={"status": "rejected"})
    expect(replay, 400, 403, 409)
    assert read(investor, url)["offers"][-1]["status"] == "accepted"
    after = read(owner, url)
    for key in ("scores", "collaborators", "reviews", "versions"):
        assert after[key] == before[key]


def test_admin_moderation_and_revocation(clients):
    _, browser = clients
    admin = admin_browser(clients)
    owner = account(browser, "TestCreator", "creator")
    member = account(browser, "TestReader", "member")
    url = new_idea(owner)
    member_id = identity(member)
    entry = comment(member, url, "neutral", "A community library at the demo site has closed for renovation.")
    reason = "Review the accuracy of the closure date."
    post(owner, url + "/report", comment_id=entry, reason=reason)
    expect(owner.get("/api/admin"), 403)
    denied(owner, "/admin/model", model="offline")
    dashboard = read(admin, "/admin")
    report = next(r for r in dashboard["reports"] if r["comment_id"] == entry)
    assert report["reason"] == reason and report["status"] == "open"
    assert dashboard["system"] and dashboard["model"] == "offline"
    assert dashboard["audit"] and isinstance(dashboard["usage"], int)
    assert PASSWORD not in str(dashboard)
    assert not any("password" in u for u in dashboard["users"])
    target = "/admin/reports/" + str(report["id"])
    denied(owner, target, action="hide")
    post(admin, target, action="hide")
    assert not any(c["id"] == entry for c in read(browser(), url)["comments"])
    change = f"/admin/users/{member_id}"
    denied(owner, change, disabled=True)
    post(admin, change, disabled=True)
    denied(member, url + "/comments", kind="neutral", body=SUPPORT)
    assert read(member, "/me")["user"] is None
    post(admin, change, disabled=False)
    assert read(member, "/me")["user"] is None
    post(member, "/login", name="TestReader", password=PASSWORD)
    assert identity(member) == member_id
    post(admin, "/admin/model", model="offline")
    final = read(admin, "/admin")
    assert len(final["audit"]) > len(dashboard["audit"])
    assert final["reports"][0]["status"] != "open"


def test_durable_snapshot_after_reopening_store(service):
    with TestClient(service().app) as first:
        post(first, "/register", name="TestAuthor", password=PASSWORD, role="creator")
        url = new_idea(first, visibility="private")
        post(first, url + "/generate", lang="en")
        created = read(first, url)
        post(first, "/logout")
    with TestClient(service().app) as second:
        expect(second.get("/api" + url), 403, 404)
        post(second, "/login", name="TestAuthor", password=PASSWORD)
        recovered = read(second, url)
        assert recovered["idea"]["body"] == IDEA["body"]
        assert recovered["versions"] and recovered["plans"] and recovered["scores"]
        assert recovered == created


def test_private_revisions_do_not_become_public_evidence(clients):
    _, browser = clients
    owner = account(browser, "TestCreator", "creator")
    guest = browser()
    marker = "RestrictedWorkspaceDraft"
    url = new_idea(owner, visibility="private", body=f"{marker} covers potential site locations.")
    post(owner, url + "/generate", lang="en")
    assert marker in owner.get("/api" + url).text
    post(owner, url + "/edit", **IDEA, status="open")
    public = read(guest, url)
    assert marker not in str(public)
    assert not public["plans"] and not public["scores"]
    post(owner, url + "/generate", lang="en")
    assert marker not in guest.get("/api" + url).text
    assert marker not in str(read(guest, "/ideas"))
    assert len(read(guest, url)["plans"]) == 1
    assert marker in owner.get("/api" + url).text


def test_moderation_retracts_dependent_snapshots(clients):
    _, browser = clients
    admin = admin_browser(clients)
    owner = account(browser, "TestCreator", "creator")
    member = account(browser, "TestReader", "member")
    guest = browser()
    url = new_idea(owner)
    entry = comment(member, url, "improvement", CHANGE)
    post(owner, f"/comments/{entry}/decide", status="accepted")
    post(owner, url + "/generate", lang="en")
    assert CHANGE in str(read(guest, url)["plans"])
    post(owner, url + "/review", user_id=identity(member), score=60, reason="Verified local expiry.")
    post(owner, url + "/report", comment_id=entry, reason="Contains incorrect operational instructions.")
    report = read(admin, "/admin")["reports"][0]
    post(admin, f"/admin/reports/{report['id']}", action="hide")
    for client in (guest, member):
        remaining = read(client, url)
        assert CHANGE not in str(remaining)
        assert not remaining["reviews"]
    post(owner, url + "/generate", lang="en")
    assert CHANGE not in str(read(guest, url))


def test_hot_sort_cross_project_references_and_duplicate_votes(clients):
    _, browser = clients
    owner = account(browser, "TestCreator", "creator")
    voter = account(browser, "TestReader", "member")
    older = new_idea(owner)
    recent = new_idea(owner, title="New station directory")
    entry = comment(voter, older, "support", SUPPORT)
    assert read(voter, "/ideas?sort=hot")["ideas"][0]["title"] == IDEA["title"]
    assert read(voter, "/ideas?sort=new")["ideas"][0]["title"] == "New station directory"
    repeated = voter.post("/api" + older + "/comments", json={
        "kind": "support", "body": "I also like providing offline opening hours in our district."
    })
    expect(repeated, 409)
    assert read(voter, older)["idea"]["support"] == 1
    mismatch = voter.post("/api" + recent + "/comments", json={
        "kind": "neutral", "body": "Who is organizing the host sites?", "parent_id": entry
    })
    expect(mismatch, 400, 403, 404, 409, 422)
    assert read(voter, recent)["comments"] == []


def test_adopted_credit_survives_incorporation_into_later_version(clients):
    _, browser = clients
    owner = account(browser, "TestCreator", "creator")
    author = account(browser, "TestReader", "collaborator")
    url = new_idea(owner)
    proposal = comment(author, url, "improvement", CHANGE)
    post(owner, f"/comments/{proposal}/decide", status="accepted")
    post(owner, url + "/generate", lang="en")

    def credit():
        rows = read(author, url)["scores"]["rows"]
        return next(row for row in rows if row["user_id"] == identity(author))

    before = credit()
    assert before["score"] > 0
    post(owner, url + "/edit", **{**IDEA, "body": CHANGE}, status="building")
    post(owner, url + "/generate", lang="en")
    after = credit()
    assert after["score"] == before["score"]
    assert after["sources"] == before["sources"]


def test_private_review_announcement_never_discloses_private_title(clients):
    _, browser = clients
    owner = account(browser, "TestCreator", "creator")
    member = account(browser, "TestReader", "member")
    url = new_idea(owner)
    comment(member, url, "support", SUPPORT)
    marker = "Unreleased private draft"
    sensitive = {**IDEA, "title": marker, "visibility": "private", "status": "building"}
    post(owner, url + "/edit", **sensitive)
    post(owner, url + "/generate", lang="en")
    review = owner.post("/api" + url + "/review", json={
        "user_id": identity(member), "score": 35, "reason": "Preliminary estimate."
    })
    assert review.status_code in {200, 201, 403, 409}
    assert marker not in str(alerts(member))
    post(owner, url + "/edit", **IDEA, status="open")
    assert marker not in str(read(member, url))
    assert marker not in str(alerts(member))


def test_stale_draft_is_rejected_when_sources_change_during_generation(clients, monkeypatch):
    """Synchronize a real second HTTP write with an in-flight generation."""
    instance, browser = clients
    owner = account(browser, "TestCreator", "creator")
    member = account(browser, "TestReader", "member")
    url = new_idea(owner)
    original = instance.engine.generate

    def interleave(*args, **kwargs):
        result = original(*args, **kwargs)
        comment(member, url, "oppose", OPPOSE)
        return result

    with monkeypatch.context() as changes:
        changes.setattr(instance.engine, "generate", interleave)
        stale = owner.post("/api" + url + "/generate", json={"lang": "en"})
        expect(stale, 409)
    assert read(member, url)["plans"] == []
    post(owner, url + "/generate", lang="en")
    assert OPPOSE in str(read(member, url)["plans"])


def test_stale_scorecard_cannot_redirect_a_human_review_or_appeal(clients):
    _, browser = clients
    owner = account(browser, "TestCreator", "creator")
    member = account(browser, "TestReader", "member")
    url = new_idea(owner)
    proposal = comment(member, url, "improvement", CHANGE)
    post(owner, url + "/generate", lang="en")
    original = read(member, url)["scores"]["plan_id"]
    post(owner, f"/comments/{proposal}/decide", status="accepted")
    post(owner, url + "/generate", lang="en")
    current = read(member, url)["scores"]["plan_id"]
    assert current != original
    review = {"user_id": identity(member), "score": 45, "reason": "Expiry logic reviewed."}
    appeal = {"reason": "Please review the adopted change."}
    for actor, endpoint, fields in ((owner, "/review", review), (member, "/appeals", appeal)):
        stale = actor.post("/api" + url + endpoint, json={**fields, "plan_id": original})
        expect(stale, 409)
    detail = read(owner, url)
    assert not detail["reviews"] and not detail["appeals"]
    post(owner, url + "/review", **review, plan_id=current)
    post(member, url + "/appeals", **appeal, plan_id=current)
    detail = read(member, url)
    assert detail["reviews"][0]["plan_id"] == detail["appeals"][0]["plan_id"] == current


def test_unavailable_model_is_disclosed_and_metered(clients, monkeypatch):
    _, browser = clients
    monkeypatch.delenv("IDEAFORGE_LOCAL_MODEL", raising=False)
    admin = admin_browser(clients)
    owner = account(browser, "TestCreator", "creator")
    url = new_idea(owner)
    post(admin, "/admin/model", model="ollama")
    before = read(admin, "/admin")
    assert before["model"] == "ollama"
    post(owner, url + "/generate", lang="zh")
    plan, = read(owner, url)["plans"]
    assert plan["mode"] == "offline" and plan["fallback"] is True
    assert all("離線" in s["label"] and "未證實" in s["label"] for s in plan["sections"])
    assert read(admin, "/admin")["usage"] == before["usage"] + 1
    post(admin, "/admin/model", model="offline")
    assert read(admin, "/admin")["model"] == "offline"
