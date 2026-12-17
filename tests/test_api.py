"""Local acceptance tests for storage, seeding, races and least privilege."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

import app
import seed


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("IDEAFORGE_DB", str(tmp_path / "db.sqlite"))
    app.init_db()
    return tmp_path


def success(response):
    assert response.status_code == 200, response.text[:200]
    return response.json()


IDEA = {"title": "校園地圖", "body": "提供學生與老師共同維護教室無障礙動線。",
        "category": "Education", "visibility": "public"}


def account(client, name, role):
    return success(client.post("/api/register", json={
        "name": name, "password": "Synthetic-account-only", "role": role
    }))["id"]


def test_seed_private_credentials_and_idempotency(db):
    assert seed.seed()
    credentials = (db / "demo.json").read_text()
    assert not seed.seed()
    assert credentials == (db / "demo.json").read_text()
    with TestClient(app.app) as client:
        ideas = success(client.get("/api/ideas"))["ideas"]
        assert len(ideas) == len(seed.PROJECTS) >= 6
        routed = success(client.get("/api/ideas/1"))
        assert routed["scores"]["rows"] and routed["plans"][0]["mode"] == "offline"
        keys = json.loads(credentials)
        assert len(set(keys.values())) == len(seed.ACCOUNTS)
        assert all(password not in str(routed) for password in keys.values())
        success(client.post("/api/login", json={"name": "Admin", "password": keys["Admin"]}))
        admin = success(client.get("/api/admin"))
        assert all(password not in str(admin) for password in keys.values())
        assert len(admin["users"]) == len(seed.ACCOUNTS)
        assert client.get("/local/demo.json").status_code == 404
        assert client.get("/api/ideas/1").json()["offers"] == []


def test_racing_edits_one_winner_immutable_history(db):
    with TestClient(app.app) as creator:
        account(creator, "創新團隊", "creator")
        success(creator.post("/api/ideas", json=IDEA))
        initial = success(creator.get("/api/ideas/1"))["versions"][0]
        gate = Barrier(2)

        def update(title):
            with TestClient(app.app) as tab:
                tab.cookies.update(creator.cookies)
                gate.wait(timeout=5)
                return tab.post("/api/ideas/1/edit", json={
                    **IDEA, "title": title, "version_id": initial["id"], "status": "building"
                }).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(update, ["社區路線", "校園導覽"]))
        assert sorted(codes) == [200, 409]
        detail = success(creator.get("/api/ideas/1"))
        assert len(detail["versions"]) == 2
        assert detail["versions"][0] == initial
        assert detail["idea"]["title"] == detail["versions"][1]["title"]
    for mutation in ("UPDATE versions SET title='bad'", "DELETE FROM versions",
                     "UPDATE audit SET action='bad'", "DELETE FROM audit"):
        with pytest.raises(sqlite3.IntegrityError), app.connect(True) as store:
            store.execute(mutation)


def test_audit_failure_rolls_back_publish_and_alerts(db, monkeypatch):
    with TestClient(app.app) as client:
        account(client, "Studio", "creator")

        def break_audit(*_):
            raise sqlite3.OperationalError("internal storage fault")

        with monkeypatch.context() as patch:
            patch.setattr(app, "audit", break_audit)
            result = client.post("/api/ideas", json=IDEA)
            assert result.status_code == 503 and "internal storage fault" not in result.text
        with app.connect() as store:
            for table in ("ideas", "versions", "notices"):
                assert not list(store.execute(f"SELECT id FROM {table}"))
        success(client.post("/api/ideas", json=IDEA))
        assert len(success(client.get("/api/ideas"))["ideas"]) == 1


def test_session_hash_expiration_and_request_formats(db):
    with TestClient(app.app) as client:
        account(client, "Reader", "member")
        cookie = client.cookies[app.COOKIE]
        with app.connect(True) as store:
            token, = store.execute("SELECT token FROM sessions").fetchone()
            assert token != cookie and token == app.digest(cookie)
            store.execute("UPDATE sessions SET expires=0")
        assert success(client.get("/api/me"))["user"] is None
        assert client.post("/api/read", json={}).status_code == 401
        assert client.post("/api/logout", content=b"{}").status_code == 415
        assert client.post("/api/logout", json={}, headers={"Content-Length": "?"}).status_code == 411
        assert client.get("/api/ideas/99999999999999999999").status_code == 422


def test_comment_and_login_limits(db):
    with TestClient(app.app) as owner, TestClient(app.app) as collaborator:
        account(owner, "Pilot", "creator")
        account(collaborator, "Reader", "collaborator")
        success(owner.post("/api/ideas", json=IDEA))
        with app.connect(True) as store:
            for _ in range(11):
                app.throttle(store, "reply:2", 12, 60)
            for _ in range(7):
                app.throttle(store, "login:" + app.digest("pilot"), 8, 60)
        success(collaborator.post("/api/ideas/1/comments", json={
            "body": "Map the north entrance.", "kind": "neutral"
        }))
        denied = collaborator.post("/api/ideas/1/comments", json={
            "body": "Include lift opening times.", "kind": "neutral"
        })
        assert denied.status_code == 429
        wrong = {"name": "PILOT", "password": "Wrong-password"}
        assert collaborator.post("/api/login", json=wrong).status_code == 401
        assert collaborator.post("/api/login", json=wrong).status_code == 429
        assert success(collaborator.get("/api/me"))["user"]["name"] == "Reader"

