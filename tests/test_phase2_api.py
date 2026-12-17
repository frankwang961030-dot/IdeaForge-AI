"""Storage upgrades and data-boundary regressions with isolated, synthetic accounts."""
import sqlite3
from contextlib import ExitStack

import pytest
from fastapi.testclient import TestClient

import app


PUBLIC = dict(title="A lending shelf", body="Help neighbors lend gardening tools for one week.",
              category="Community", visibility="public")
TEST_PASSWORD = "Local-fiction-only"
ENRICH = app.cloud.enrich


def post(client, path, **data):
    result = client.post("/api/" + path, json=data)
    assert result.status_code == 200, result.text
    return result.json()


@pytest.fixture
def workspace(monkeypatch, tmp_path):
    monkeypatch.setenv("IDEAFORGE_DB", str(tmp_path / "local.sqlite"))
    monkeypatch.setattr(app.cloud, "enrich", lambda *args: pytest.fail("Unexpected cloud call"))
    app.init_db()
    app.create_admin("Operations", TEST_PASSWORD)
    with ExitStack() as stack:
        def client(name, role):
            browser = stack.enter_context(TestClient(app.app))
            if role == "admin":
                post(browser, "login", name=name, password=TEST_PASSWORD)
            else:
                post(browser, "register", name=name, role=role, password=TEST_PASSWORD)
            return browser

        owner = client("Studio", "creator")
        post(owner, "ideas", **PUBLIC)
        yield owner, client("Operations", "admin"), client


def test_legacy_offer_backfill_idempotent_and_private(workspace):
    owner, admin, client = workspace
    investor = client("Fund", "investor")
    outsider = client("Other", "investor")
    uid = investor.get("/api/me").json()["user"]["id"]
    # Simulate rows written before event history was introduced.
    with app.connect(True) as db:
        for status in ("accepted", "rejected", "counter", "pending"):
            values = dict(idea_id=1, user_id=uid, status=status, amount=5000,
                          terms="Confidential pilot", created_at="2026-12-15T01:00:00Z")
            if status in ("accepted", "counter"):
                values.update(original_amount=7500, original_terms="Original proposal",
                              counter="2026-12-15T02:00:00Z")
            oid = app.insert(db, "offers", **values)
            if status in ("accepted", "rejected"):
                app.audit(db, uid if status == "accepted" else 2, "offer." + status, oid)
    for _ in range(2):
        app.init_db()
    expected = [["pending", "counter", "accepted"], ["pending", "rejected"],
                ["pending", "counter"], ["pending"]]
    for viewer in (owner, investor):
        offers = viewer.get("/api/ideas/1").json()["offers"]
        assert [[event["status"] for event in o["history"]] for o in offers] == expected
        trail = offers[0]["history"]
        assert [event["amount"] for event in trail] == [7500, 5000, 5000]
        assert [event["name"] for event in trail] == ["Fund", "Studio", "Fund"]
        assert all(event["created_at"] for event in trail)
    for denied in (admin, outsider):
        response = denied.get("/api/ideas/1")
        assert response.json()["offers"] == []
        assert "Confidential pilot" not in response.text
    with pytest.raises(sqlite3.IntegrityError), app.connect(True) as db:
        db.execute("DELETE FROM offer_history")


def test_private_switch_during_local_draft_blocks_transfer(workspace, monkeypatch):
    owner, admin, _ = workspace
    post(admin, "admin/model", model="deepseek")
    generate = app.engine.generate

    def switch_before_cloud(*args, **kwargs):
        plan = generate(*args, **kwargs)
        post(owner, "ideas/1/edit", **{**PUBLIC, "status": "open", "visibility": "private"})
        return plan

    monkeypatch.setattr(app.engine, "generate", switch_before_cloud)
    result = owner.post("/api/ideas/1/generate", json={"lang": "en", "cloud_consent": True})
    assert result.status_code == 409
    doc = owner.get("/api/ideas/1").json()
    assert doc["idea"]["visibility"] == "private"
    assert doc["plans"] == doc["scorecards"] == []


def test_session_revocation_during_provider_error_blocks_retry(workspace, monkeypatch):
    owner, admin, _ = workspace
    post(admin, "admin/model", model="deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy-for-stub")
    monkeypatch.setenv("IDEAFORGE_DAILY_CALLS", "4")
    monkeypatch.setenv("IDEAFORGE_DAILY_USD", "0.10")
    monkeypatch.setattr(app.cloud, "enrich", ENRICH)
    calls = []
    uid = owner.get("/api/me").json()["user"]["id"]

    def transient_failure(*_):
        calls.append(1)
        if len(calls) == 1:
            post(admin, f"admin/users/{uid}", disabled=True)
        return 503, {}

    monkeypatch.setattr(app.cloud, "_request", transient_failure)
    result = owner.post("/api/ideas/1/generate", json={"cloud_consent": True})
    assert result.status_code == 401
    assert len(calls) == 1
    assert admin.get("/api/admin").json()["cloud"]["requests"] == 1
    assert owner.get("/api/ideas/1").json()["plans"] == []


def test_visibility_moderation_and_append_only_decisions(workspace):
    owner, admin, client = workspace
    guest = client("Guest", "member")
    uid = owner.get("/api/me").json()["user"]["id"]
    cid = post(guest, "ideas/1/comments", kind="neutral", body="Include a return deadline.")["id"]
    post(admin, "admin/model", model="deepseek")
    post(owner, "ideas/1/edit", **{**PUBLIC, "status": "open", "visibility": "private"})
    private_id = post(owner, "ideas/1/generate", lang="en", cloud_consent=True)["id"]
    post(owner, "ideas/1/review", user_id=uid, score=80, reason="Private benchmark", plan_id=private_id)
    post(owner, "ideas/1/edit", **PUBLIC, status="building")
    for _ in range(2):
        pid = post(owner, "ideas/1/generate", lang="en")["id"]
        post(owner, "ideas/1/review", user_id=uid, score=70, reason="Public test", plan_id=pid)
    visible = guest.get("/api/ideas/1")
    assert "Private benchmark" not in visible.text
    assert all(card["plan_id"] != private_id for card in visible.json()["scorecards"])
    assert len(visible.json()["review_history"]) == 2
    assert admin.get("/api/admin").json()["model_usage"] == [{"provider": "offline", "count": 3}]
    for query in ("UPDATE plans SET payload='{}'", "DELETE FROM plans",
                  "UPDATE reviews SET score=100", "DELETE FROM reviews"):
        with pytest.raises(sqlite3.IntegrityError), app.connect(True) as db:
            db.execute(query)
    rid = post(owner, "ideas/1/report", comment_id=cid, reason="Please check this text.")["id"]
    post(admin, f"admin/reports/{rid}", action="hide")
    doc = guest.get("/api/ideas/1").json()
    assert doc["plans"] == doc["scorecards"] == doc["review_history"] == []


def test_reciprocity_change_between_synthesis_and_commit(workspace, monkeypatch):
    owner, _, client = workspace
    peer = client("Partner", "creator")
    post(peer, "ideas", **{**PUBLIC, "title": "Garden pilots"})
    cid = post(peer, "ideas/1/comments", kind="improvement",
               body="Measure late returns in a 4 week pilot before building the lending app.")["id"]
    post(owner, f"comments/{cid}/decide", status="accepted")
    reciprocal = post(owner, "ideas/2/comments", kind="improvement",
                      body="Add an offline database and test sync speed on a tablet.")["id"]
    evaluate = app.engine.evaluate

    def interleaved(*args, **kwargs):
        assert kwargs["suspicious_user_ids"] == set()
        result = evaluate(*args, **kwargs)
        post(peer, f"comments/{reciprocal}/decide", status="accepted")
        return result

    monkeypatch.setattr(app.engine, "evaluate", interleaved)
    assert owner.post("/api/ideas/1/generate", json={"lang": "en"}).status_code == 409
    assert not owner.get("/api/ideas/1").json()["plans"]
