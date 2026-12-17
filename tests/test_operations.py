"""Local operator checks for the final integration."""
from fastapi.testclient import TestClient
import app
import pytest

@pytest.fixture
def system(tmp_path, monkeypatch):
    monkeypatch.setenv("IDEAFORGE_DB",str(tmp_path/"operations.sqlite3"))
    app.init_db()
    app.create_admin("Ops","Demo-only-control")
    with TestClient(app.app) as ops, TestClient(app.app) as owner, TestClient(app.app) as peer:
        assert ops.post("/api/login",json={"name":"Ops","password":"Demo-only-control"}).is_success
        for c,name,role in [(owner,"Oak","creator"),(peer,"Pine","collaborator")]:
            assert c.post("/api/register",json={"name":name,"password":"Demo-only-person","role":role}).is_success
        yield ops,owner,peer

def test_runtime_usage_excludes_personal_data(system):
    ops,owner,peer=system
    before=ops.get("/api/admin").json()["api_stats"]
    assert peer.get("/api/admin").status_code==403
    assert owner.get("/api/ideas?q=never-retain-this-string").is_success
    after=ops.get("/api/admin").json()["api_stats"]
    assert after==dict(requests=before["requests"]+3,errors=before["errors"]+1)
    assert all(isinstance(v,int) for v in after.values())

def test_complete_event_inbox_and_read_status(system):
    ops,owner,peer=system
    data=dict(title="Solar canopies",body="Build a solar shade canopy at the school bus stop.",category="Climate",visibility="public")
    iid=owner.post("/api/ideas",json=data).json()["id"]
    path=f"/api/ideas/{iid}"
    cid=peer.post(path+"/comments",json=dict(kind="improvement",body="Install a battery to avoid failures. Test uptime for 30 days.")).json()["id"]
    assert owner.post(path+"/comments",json=dict(parent_id=cid,kind="neutral",body="What size would cover the winter peak?")).is_success
    assert owner.post(f"/api/comments/{cid}/decide",json={"status":"accepted"}).is_success
    assert owner.post(path+"/edit",json={**data,"status":"building"}).is_success
    assert owner.post(path+"/generate",json={"lang":"zh"}).is_success
    aid=peer.post(path+"/appeals",json={"reason":"Please consider a longer trial."}).json()["id"]
    assert ops.post(f"/api/appeals/{aid}/resolve",json={"response":"A longer trial will be considered."}).is_success
    notes=peer.get("/api/me").json()["notifications"]
    assert {n["text"].split(" · ")[0] for n in notes} >= {"New reply","Contribution accepted","New version","New proposal and contribution scores","Appeal resolved"}
    assert all(not n["read"] for n in notes)
    assert peer.post("/api/read",json={}).is_success
    assert all(n["read"] for n in peer.get("/api/me").json()["notifications"])

