"""IdeaForge local API. Database changes are atomic, including alerts and audit entries."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import time
from collections import Counter
from threading import Lock
import unicodedata
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

import cloud
import engine


ROOT = Path(__file__).resolve().parent
COOKIE = "if_session"
TTL = 86400


def stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                         n=32768, r=8, p=3, maxmem=64 * 1024 * 1024)
    return salt + ":" + key.hex()


def fail(code: int, message: str):
    raise HTTPException(code, message)


class Data(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


@contextmanager
def connect(write=False):
    path = Path(os.environ.get("IDEAFORGE_DB", ROOT / "local" / "ideas.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
    finally:
        db.close()


def one(db, sql, *args):
    row = db.execute(sql, args).fetchone()
    return dict(row) if row is not None else None


def rows(db, sql, *args):
    return [dict(r) for r in db.execute(sql, args)]


def insert(db, table, **fields):
    # Table and column identifiers only come from server code.
    names = ",".join(fields)
    params = ",".join("?" for _ in fields)
    return db.execute(f"INSERT INTO {table}({names}) VALUES({params})", tuple(fields.values())).lastrowid


@asynccontextmanager
async def lifespan(_):
    init_db()
    yield


app = FastAPI(title="IdeaForge", lifespan=lifespan, docs_url=None, redoc_url=None)
_usage_lock = Lock()
_usage = Counter()


@app.middleware("http")
async def count_requests(request: Request, call_next):
    """Count application responses without retaining query strings, IDs or user data."""
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        with _usage_lock:
            _usage["requests"] += 1
            _usage["errors"] += int(response.status_code >= 400)
    return response


@app.middleware("http")
async def security(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and (
        (origin and origin != str(request.base_url).rstrip("/"))
        or request.headers.get("sec-fetch-site") == "cross-site"
    ):
        return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
    length = request.headers.get("content-length", "")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and (
        "transfer-encoding" in request.headers or not re.fullmatch(r"[0-9]{1,12}", length)
    ):
        return JSONResponse({"detail": "Content-Length required"}, status_code=411)
    if length and (not re.fullmatch(r"[0-9]{1,12}", length) or int(length) > 65536):
        return JSONResponse({"detail": "Request too large"}, status_code=413)
    content_type = request.headers.get("content-type", "").lower().split(";")[0].strip()
    if request.method == "POST" and content_type != "application/json":
        return JSONResponse({"detail": "Send JSON"}, status_code=415)
    response = await call_next(request)
    response.headers.update({
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                    "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; "
                                    "form-action 'self'; object-src 'none'"),
    })
    return response


app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]"] + (["testserver"] if "pytest" in sys.modules else []))


@app.exception_handler(RequestValidationError)
async def bad_request(request, exc):
    # Never echo supplied fields (e.g. passwords), even when validation fails.
    err = exc.errors()[0]
    field = ".".join(str(x) for x in err["loc"] if x != "body") if err["type"] != "extra_forbidden" else ""
    return JSONResponse({"detail": f"{field or 'Request'}: {err['msg']}"}, status_code=422)


@app.exception_handler(sqlite3.OperationalError)
async def db_error(request, exc):
    return JSONResponse({"detail": "Database unavailable. Retry shortly."}, status_code=503)


SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL COLLATE NOCASE,
    password TEXT NOT NULL,
    role TEXT NOT NULL,
    disabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions(
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts(
    key TEXT NOT NULL,
    at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS attempts_time ON attempts(at);
CREATE TABLE IF NOT EXISTS settings(
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit(
    id INTEGER PRIMARY KEY,
    actor_id INTEGER REFERENCES users(id),
    action TEXT NOT NULL,
    target INTEGER,
    created_at TEXT NOT NULL
);


CREATE TABLE IF NOT EXISTS ideas(
    id INTEGER PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    category TEXT NOT NULL,
    status TEXT NOT NULL,
    visibility TEXT NOT NULL,
    hidden INTEGER NOT NULL DEFAULT 0,
    parent_id INTEGER REFERENCES ideas(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ideas_owner ON ideas(owner_id);
CREATE TABLE IF NOT EXISTS versions(
    id INTEGER PRIMARY KEY,
    idea_id INTEGER NOT NULL REFERENCES ideas(id),
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    category TEXT NOT NULL,
    status TEXT NOT NULL,
    visibility TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS versions_idea ON versions(idea_id);
CREATE TRIGGER IF NOT EXISTS prevent_revision_edit BEFORE UPDATE ON versions
    BEGIN SELECT RAISE(ABORT,'Revisions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS prevent_revision_delete BEFORE DELETE ON versions
    BEGIN SELECT RAISE(ABORT,'Revisions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS prevent_audit_edit BEFORE UPDATE ON audit
    BEGIN SELECT RAISE(ABORT,'Audit trail is append-only'); END;
CREATE TRIGGER IF NOT EXISTS prevent_audit_delete BEFORE DELETE ON audit
    BEGIN SELECT RAISE(ABORT,'Audit trail is append-only'); END;
CREATE TABLE IF NOT EXISTS favorites(
    idea_id INTEGER NOT NULL REFERENCES ideas(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    PRIMARY KEY(user_id,idea_id)
);
CREATE INDEX IF NOT EXISTS favorite_idea ON favorites(idea_id);
CREATE TABLE IF NOT EXISTS entries(
    id INTEGER PRIMARY KEY,
    idea_id INTEGER NOT NULL REFERENCES ideas(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL,
    body TEXT NOT NULL,
    parent_id INTEGER REFERENCES entries(id),
    status TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    hidden INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    UNIQUE(idea_id, fingerprint)
);
CREATE INDEX IF NOT EXISTS entries_idea ON entries(idea_id);
CREATE TABLE IF NOT EXISTS reports(
    id INTEGER PRIMARY KEY,
    idea_id INTEGER NOT NULL REFERENCES ideas(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    entry_id INTEGER REFERENCES entries(id),
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notices(
    id INTEGER PRIMARY KEY,
    idea_id INTEGER NOT NULL REFERENCES ideas(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    event TEXT NOT NULL,
    seen INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS notices_user ON notices(user_id);
CREATE TABLE IF NOT EXISTS plans(
    id INTEGER PRIMARY KEY,
    idea_id INTEGER NOT NULL REFERENCES ideas(id),
    visibility TEXT NOT NULL,
    payload TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    hidden INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS plans_idea ON plans(idea_id);
CREATE TRIGGER IF NOT EXISTS prevent_snapshot_edit
    BEFORE UPDATE OF idea_id, visibility, fingerprint, payload, created_at ON plans
    BEGIN SELECT RAISE(ABORT,'Proposal and score snapshots are immutable'); END;
CREATE TRIGGER IF NOT EXISTS prevent_snapshot_delete BEFORE DELETE ON plans
    BEGIN SELECT RAISE(ABORT,'Snapshots can only be retracted'); END;
CREATE TABLE IF NOT EXISTS offers(
    id INTEGER PRIMARY KEY,
    idea_id INTEGER NOT NULL REFERENCES ideas(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    amount INTEGER NOT NULL,
    terms TEXT NOT NULL,
    status TEXT NOT NULL,
    counter TEXT,
    original_amount INTEGER,
    original_terms TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS offers_idea ON offers(idea_id);
CREATE TABLE IF NOT EXISTS offer_history(
    id INTEGER PRIMARY KEY,
    offer_id INTEGER NOT NULL REFERENCES offers(id),
    actor_id INTEGER NOT NULL REFERENCES users(id),
    status TEXT NOT NULL CHECK(status IN ('pending','counter','accepted','rejected')),
    amount INTEGER NOT NULL CHECK(amount>0),
    terms TEXT NOT NULL,
    created_at TEXT,
    UNIQUE(offer_id,status)
);
CREATE TRIGGER IF NOT EXISTS protect_offer_history BEFORE UPDATE ON offer_history
    BEGIN SELECT RAISE(ABORT,'Negotiation history is immutable'); END;
CREATE TRIGGER IF NOT EXISTS retain_offer_history BEFORE DELETE ON offer_history
    BEGIN SELECT RAISE(ABORT,'Negotiation history is immutable'); END;

CREATE TABLE IF NOT EXISTS appeals(
    id INTEGER PRIMARY KEY,
    idea_id INTEGER NOT NULL REFERENCES ideas(id),
    plan_id INTEGER NOT NULL REFERENCES plans(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    resolution TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews(
    id INTEGER PRIMARY KEY,
    idea_id INTEGER NOT NULL REFERENCES ideas(id),
    plan_id INTEGER NOT NULL REFERENCES plans(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    score REAL NOT NULL CHECK(score BETWEEN 0 AND 100),
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS reviews_plan ON reviews(plan_id,user_id);
CREATE INDEX IF NOT EXISTS appeals_plan ON appeals(plan_id,user_id);
CREATE INDEX IF NOT EXISTS audit_action_target ON audit(action,target);
CREATE TRIGGER IF NOT EXISTS prevent_review_edit BEFORE UPDATE ON reviews
    BEGIN SELECT RAISE(ABORT,'Create a new review to supersede a decision'); END;
CREATE TRIGGER IF NOT EXISTS prevent_review_delete BEFORE DELETE ON reviews
    BEGIN SELECT RAISE(ABORT,'Review history is immutable'); END;
"""


def migrate_offers(db):
    """Recover pre-event-log negotiations using stored terms, actors and audit times."""
    legacy = rows(db, """SELECT o.*, i.owner_id, a.created_at decided_at
        FROM offers o JOIN ideas i ON i.id=o.idea_id
        LEFT JOIN audit a ON a.target=o.id AND a.action='offer.'||o.status
        WHERE NOT EXISTS(SELECT 1 FROM offer_history h WHERE h.offer_id=o.id)
        ORDER BY o.id""")
    for offer in legacy:
        def record(actor, status, amount, terms, when):
            insert(db, "offer_history", offer_id=offer["id"], actor_id=actor,
                   status=status, amount=amount, terms=terms, created_at=when)

        record(offer["user_id"], "pending", offer["original_amount"] or offer["amount"],
               offer["original_terms"] or offer["terms"], offer["created_at"])
        if offer["counter"]:
            record(offer["owner_id"], "counter", offer["amount"], offer["terms"], offer["counter"])
        if offer["status"] in {"accepted", "rejected"}:
            actor = offer["user_id"] if offer["counter"] else offer["owner_id"]
            record(actor, offer["status"], offer["amount"], offer["terms"], offer["decided_at"])


def init_db():
    with connect() as db:
        db.commit()
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        migrate_offers(db)
        cloud.init_db(db)


def audit(db, actor_id, action, target=None):
    insert(db, "audit", actor_id=actor_id, action=action, target=target, created_at=stamp())


def current(db, request: Request, *, optional=False, admin=False):
    token = digest(request.cookies.get(COOKIE, ""))
    user = one(db, """SELECT u.id,u.name,u.role FROM users u
        JOIN sessions s ON u.id=s.user_id
        WHERE s.token=? AND s.expires>? AND u.disabled=0""", token, int(time.time()))
    if not user and not optional:
        fail(401, "Please sign in")
    if admin and user["role"] != "admin":
        fail(403, "Admin access required")
    return user


def start_session(db, request, response, user):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("DELETE FROM sessions WHERE token=? OR expires<=?",
               (digest(request.cookies.get(COOKIE, "")), now))
    insert(db, "sessions", token=digest(token), user_id=user["id"], expires=now + TTL)
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=TTL,
                        secure=request.url.scheme == "https")



ID = Annotated[int, Field(gt=0, le=2**63 - 1)]
Category = Literal["Climate", "Health", "Education", "Technology", "Community", "Other"]
Status = Literal["open", "building", "closed"]
Reason = Annotated[str, Field(min_length=3, max_length=1000)]
Amount = Annotated[int, Field(strict=True, gt=0, le=1_000_000_000)]


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=32, pattern=r"^[\p{L}\p{N}_-][\p{L}\p{N} _-]*[\p{L}\p{N}_-]$")
    password: str = Field(min_length=10, max_length=128, pattern=r"\S")


class Registration(Login):
    role: Literal["member", "creator", "collaborator", "investor"]


def add_user(db, name, password, role):
    name = unicodedata.normalize("NFKC", name)
    if len(name) > 32 or not re.fullmatch(r"[\w -]+", name):
        fail(422, "Choose a shorter display name with letters and numbers")
    if any(row[0].casefold() == name.casefold() for row in db.execute("SELECT name FROM users")):
        fail(409, "Display name already in use")
    uid = insert(db, "users", name=name, password=hash_password(password),
                 role=role, created_at=stamp())
    audit(db, uid, "register", uid)
    return {"id": uid, "name": name, "role": role}


def create_admin(name: str, password: str):
    login = Login(name=name, password=password)
    with connect(True) as db:
        return add_user(db, login.name, login.password, "admin")


def throttle(db, key, limit, seconds):
    now = int(time.time())
    db.execute("DELETE FROM attempts WHERE at<=?", (now - 3600,))
    if one(db, "SELECT count(*) n FROM attempts WHERE key=? AND at>?",
           key, now - seconds)["n"] >= limit:
        fail(429, "Too many attempts. Please wait before retrying.")
    insert(db, "attempts", key=key, at=now)


@app.post("/api/register")
def register(data: Registration, request: Request, response: Response):
    with connect(True) as db:
        throttle(db, "register", 50, 60)
        user = add_user(db, data.name, data.password, data.role)
        start_session(db, request, response, user)
        return {"ok": True, "user": user, "id": user["id"]}


@app.post("/api/login")
def login(data: Login, request: Request, response: Response):
    name = unicodedata.normalize("NFKC", data.name)
    key = "login:" + digest(name.casefold())
    with connect(True) as db:
        throttle(db, key, 8, 60)
        throttle(db, "all-logins", 60, 60)
        user = one(db, "SELECT id,name,role,password FROM users WHERE name=? AND disabled=0", name)
        stored = user.pop("password") if user else "00" * 16 + ":" + "00" * 64
        candidate = hash_password(data.password, stored.split(":")[0])
        if hmac.compare_digest(stored, candidate) and user:
            db.execute("DELETE FROM attempts WHERE key=?", (key,))
            start_session(db, request, response, user)
            audit(db, user["id"], "login")
            return {"ok": True, "user": user}
    fail(401, "Invalid credentials or unavailable account")


@app.post("/api/logout")
def logout(request: Request, response: Response):
    with connect(True) as db:
        db.execute("DELETE FROM sessions WHERE token=?", (digest(request.cookies.get(COOKIE, "")),))
        response.delete_cookie(COOKIE)
        return {"ok": True}


@app.get("/api/me")
def me(request: Request):
    with connect() as db:
        user = current(db, request, optional=True)
        notifications = rows(db, """
            SELECT n.id,n.idea_id,n.event text,n.seen read,n.created_at FROM notices n
            JOIN ideas i ON i.id=n.idea_id
            WHERE n.user_id=? AND i.hidden=0 AND (i.visibility='public' OR i.owner_id=n.user_id)
            ORDER BY n.id DESC LIMIT 100""", user["id"]) if user else []
        return {"user": user, "notifications": notifications}


@app.post("/api/read")
def read_notices(request: Request):
    with connect(True) as db:
        user = current(db, request)
        db.execute("UPDATE notices SET seen=1 WHERE user_id=?", (user["id"],))
        return {"ok": True}


def notify(db, idea, actor, event, recipients=None):
    if recipients is None:
        recipients = {idea["owner_id"]}
        recipients.update(r["user_id"] for r in rows(db, """
            SELECT DISTINCT user_id FROM entries WHERE idea_id=? AND hidden=0
            UNION SELECT user_id FROM favorites WHERE idea_id=?""", idea["id"], idea["id"]))
    if idea["visibility"] == "private":
        recipients = {idea["owner_id"]} & set(recipients)
    for uid in set(recipients) - {actor}:
        insert(db, "notices", user_id=uid, idea_id=idea["id"],
               event=event + " · " + idea["title"], created_at=stamp())


class IdeaData(Data):
    title: str = Field(min_length=3, max_length=120)
    body: str = Field(min_length=10, max_length=5000)
    category: Category
    visibility: Literal["public", "private"]


class NewIdea(IdeaData):
    parent_id: ID | None = None


class EditIdea(IdeaData):
    status: Status
    version_id: ID | None = None


# Parameter order is always viewer for the bookmark, then viewer for visibility.
IDEAS = """
    SELECT i.*, u.name owner,
        EXISTS(SELECT 1 FROM favorites f WHERE f.idea_id=i.id AND f.user_id=?) saved,
        (SELECT COUNT(DISTINCT user_id) FROM entries e WHERE e.idea_id=i.id
            AND e.hidden=0 AND kind='support') support,
        (SELECT COUNT(DISTINCT user_id) FROM entries e WHERE e.idea_id=i.id
            AND e.hidden=0 AND kind='oppose') oppose,
        (SELECT COUNT(*) FROM entries e WHERE e.idea_id=i.id AND e.hidden=0) count,
        (SELECT COUNT(DISTINCT user_id) FROM entries e WHERE e.idea_id=i.id AND e.hidden=0) people
    FROM ideas i JOIN users u ON i.owner_id=u.id
    WHERE i.hidden=0 AND (i.visibility='public' OR i.owner_id=?)
"""


def find_idea(db, iid, user, owner=False):
    uid = user["id"] if user else None
    item = one(db, IDEAS + " AND i.id=?", uid, uid, iid)
    if not item:
        fail(404, "Idea unavailable")
    if owner and uid != item["owner_id"]:
        fail(403, "Only the original creator can do this")
    return item


@app.get("/api/ideas")
def browse(request: Request, q: str = "", category: str = "", status: str = "",
           sort: Literal["new", "hot"] = "hot", saved: bool = False, mine: bool = False):
    with connect() as db:
        user = current(db, request, optional=not (saved or mine))
        uid = user["id"] if user else None
        filters = """
            AND (instr(lower(i.title||' '||i.body||' '||u.name),lower(?))>0 OR ?='')
            AND (?='' OR i.category=?) AND (?='' OR i.status=?)
            AND (?=0 OR i.owner_id=?) AND (?=0 OR saved=1)
        """
        order = "ORDER BY people DESC, i.updated_at DESC, i.id DESC" if sort == "hot" else "ORDER BY i.id DESC"
        ideas = rows(db, IDEAS + filters + order, uid, uid, q.strip(), q.strip(),
                     category, category, status, status, mine, uid, saved)
        return {"ideas": ideas}


def version(db, iid, data, status, now):
    insert(db, "versions", idea_id=iid, title=data.title, body=data.body, category=data.category,
           status=status, visibility=data.visibility, created_at=now)


def publish(db, user, data):
    if user["role"] not in {"creator", "admin"}:
        fail(403, "Creator role required")
    if data.parent_id:
        parent = find_idea(db, data.parent_id, user)
        if parent["visibility"] != "public":
            fail(403, "Only public projects may be forked")
    now = stamp()
    iid = insert(db, "ideas", owner_id=user["id"], **data.model_dump(),
                 status="open", created_at=now, updated_at=now)
    version(db, iid, data, "open", now)
    audit(db, user["id"], "publish", iid)
    return iid


@app.post("/api/ideas")
def new_idea(data: NewIdea, request: Request):
    with connect(True) as db:
        user = current(db, request)
        throttle(db, f"publish:{user['id']}", 20, 60)
        return {"ok": True, "id": publish(db, user, data)}


@app.post("/api/ideas/{iid}/edit")
def edit(iid: ID, data: EditIdea, request: Request):
    with connect(True) as db:
        user = current(db, request)
        idea = find_idea(db, iid, user, owner=True)
        if data.version_id is not None:
            head = one(db, "SELECT MAX(id) id FROM versions WHERE idea_id=?", iid)
            if data.version_id != head["id"]:
                fail(409, "A newer revision exists. Reload and review before saving.")
        now = stamp()
        db.execute("""UPDATE ideas SET title=?,body=?,status=?,visibility=?,category=?,updated_at=?
                   WHERE id=?""", (data.title, data.body, data.status, data.visibility, data.category, now, iid))
        version(db, iid, data, data.status, now)
        if data.visibility == "public":
            notify(db, {**idea, "title": data.title}, user["id"], "New version")
        audit(db, user["id"], "edit", iid)
        return {"ok": True}


@app.post("/api/ideas/{iid}/save")
def save(iid: ID, request: Request):
    with connect(True) as db:
        user = current(db, request)
        idea = find_idea(db, iid, user)
        if idea["saved"]:
            db.execute("DELETE FROM favorites WHERE idea_id=? AND user_id=?", (iid, user["id"]))
        else:
            insert(db, "favorites", idea_id=iid, user_id=user["id"])
        return {"ok": True, "saved": not idea["saved"]}



def sources(db, idea, include_private=False):
    versions = rows(db, """SELECT * FROM versions
        WHERE idea_id=? AND (? OR visibility='public') ORDER BY id""", idea["id"], include_private)
    comments = rows(db, """SELECT e.id,e.user_id,u.name,e.kind,e.body,e.parent_id,e.status,e.created_at
        FROM entries e JOIN users u ON u.id=e.user_id
        WHERE e.idea_id=? AND e.hidden=0 ORDER BY e.id""", idea["id"])
    return versions, comments


def latest(db, idea):
    return one(db, """SELECT * FROM plans WHERE idea_id=? AND hidden=0 AND visibility=?
               ORDER BY id DESC LIMIT 1""", idea["id"], idea["visibility"])


APPEALS = """SELECT a.id,a.idea_id,a.plan_id,a.user_id,u.name,a.reason,a.status,
    a.resolution response,a.created_at,act.created_at resolved_at,admin.name resolved_by
    FROM appeals a JOIN users u ON u.id=a.user_id
    LEFT JOIN audit act ON act.target=a.id AND act.action='resolve'
    LEFT JOIN users admin ON admin.id=act.actor_id """


def private_negotiations(db, iid, owner, uid):
    """The owner and each investor see only their own conversation."""
    visible = rows(db, """SELECT o.*,o.user_id investor_id,u.name FROM offers o
        JOIN users u ON u.id=o.user_id WHERE o.idea_id=? AND (? OR o.user_id=?)
        ORDER BY o.id""", iid, owner, uid)
    history = {offer["id"]: [] for offer in visible}
    if visible:
        events = rows(db, """SELECT h.*,u.name FROM offer_history h
            JOIN users u ON u.id=h.actor_id JOIN offers o ON h.offer_id=o.id
            WHERE o.idea_id=? AND (? OR o.user_id=?) ORDER BY h.id""", iid, owner, uid)
        for event in events:
            history[event["offer_id"]].append(event)
    for offer in visible:
        offer["history"] = history[offer["id"]]
    return visible


@app.get("/api/ideas/{iid}")
def detail(iid: ID, request: Request):
    with connect() as db:
        user = current(db, request, optional=True)
        uid = user["id"] if user else None
        idea = find_idea(db, iid, user)
        owner = uid == idea["owner_id"]
        versions, comments = sources(db, idea, include_private=owner)
        people = rows(db, """SELECT DISTINCT u.id,u.name,u.role FROM users u
            JOIN entries e ON e.user_id=u.id
            WHERE e.idea_id=? AND e.hidden=0 AND u.id!=? ORDER BY u.id""", iid, idea["owner_id"])
        offers = private_negotiations(db, iid, owner, uid)
        items = rows(db, """SELECT id,payload,created_at FROM plans WHERE idea_id=? AND hidden=0
            AND visibility=? ORDER BY id""", iid, idea["visibility"])
        plans, scorecards = [], []
        for item in items:
            snapshot = json.loads(item.pop("payload"))
            plans.append({**snapshot["plan"], **item})
            scorecards.append({**snapshot["scores"], "plan_id": item["id"], "created_at": item["created_at"]})
        scores = scorecards[-1] if scorecards else None
        review_history = rows(db, """SELECT r.*,u.name FROM reviews r
            JOIN users u ON r.user_id=u.id JOIN plans p ON p.id=r.plan_id
            WHERE r.idea_id=? AND p.hidden=0 AND p.visibility=? ORDER BY r.id""",
            iid, idea["visibility"])
        current_reviews = {r["user_id"]: r for r in review_history
                           if scores and r["plan_id"] == scores["plan_id"]}
        reviews = sorted(current_reviews.values(), key=lambda r: r["id"])
        appeals = rows(db, APPEALS + """JOIN plans p ON p.id=a.plan_id
            WHERE a.idea_id=? AND p.hidden=0 AND p.visibility=? ORDER BY a.id""",
            iid, idea["visibility"])
        # Show dispute state publicly, while keeping appeal correspondence with its parties.
        for a in appeals:
            if not owner and uid != a["user_id"] and (not user or user["role"] != "admin"):
                a["reason"], a["response"], a["resolved_by"] = "Private appeal", None, None
        return dict(idea=idea, versions=versions, comments=comments, collaborators=people,
                    provider=model_setting(db), scorecards=scorecards, review_history=review_history,
                    plans=plans, scores=scores, reviews=reviews, appeals=appeals, offers=offers)


class Comment(Data):
    body: str = Field(min_length=3, max_length=2000)
    kind: Literal["support", "oppose", "neutral", "improvement", "branch"]
    parent_id: ID | None = None


def add_comment(db, idea, user, data):
    iid = idea["id"]
    if idea["visibility"] != "public" or idea["status"] == "closed":
        fail(409, "This idea is not accepting contributions")
    if data.parent_id and not one(db, """SELECT id FROM entries
            WHERE idea_id=? AND id=? AND hidden=0""", iid, data.parent_id):
        fail(404, "Reply target unavailable")
    if data.kind in {"support", "oppose"} and one(db, """SELECT id FROM entries
            WHERE idea_id=? AND user_id=? AND kind IN ('support','oppose') AND hidden=0""",
            iid, user["id"]):
        fail(409, "One stance per person. Add a neutral reply instead.")
    normalized = engine.normalize(data.body)
    if not normalized:
        fail(422, "Please add substantive text")
    fingerprint = digest(normalized)
    if one(db, "SELECT id FROM entries WHERE idea_id=? AND fingerprint=?", iid, fingerprint):
        fail(409, "Duplicate contribution")
    if any(engine.duplicate(data.body, item["body"]) for item in rows(db,
            "SELECT body FROM entries WHERE idea_id=? ORDER BY id DESC LIMIT 100", iid)):
        fail(409, "A similar contribution already exists")
    cid = insert(db, "entries", idea_id=iid, user_id=user["id"], **data.model_dump(),
                 status="pending", fingerprint=fingerprint, created_at=stamp())
    notify(db, idea, user["id"], "New reply" if data.parent_id else "New contribution")
    audit(db, user["id"], "comment", cid)
    return cid


@app.post("/api/ideas/{iid}/comments")
def comment(iid: ID, data: Comment, request: Request):
    with connect(True) as db:
        user = current(db, request)
        idea = find_idea(db, iid, user)
        throttle(db, f"reply:{user['id']}", 12, 60)
        return {"ok": True, "id": add_comment(db, idea, user, data)}


class Decision(Data):
    status: Literal["accepted", "rejected"]


@app.post("/api/comments/{cid}/decide")
def decision(cid: ID, data: Decision, request: Request):
    with connect(True) as db:
        user = current(db, request)
        item = one(db, "SELECT * FROM entries WHERE id=? AND hidden=0", cid)
        if not item:
            fail(404, "Contribution unavailable")
        idea = find_idea(db, item["idea_id"], user, owner=True)
        if item["user_id"] == user["id"]:
            fail(403, "Self-approval is not permitted")
        if item["status"] != "pending":
            fail(409, "Already decided")
        db.execute("UPDATE entries SET status=? WHERE id=?", (data.status, cid))
        notify(db, idea, user["id"], "Contribution " + data.status, {item["user_id"]})
        audit(db, user["id"], "comment." + data.status, cid)
        return {"ok": True}


class Generate(Data):
    lang: Literal["en", "zh"] = "en"
    cloud_consent: bool = False


def model_setting(db):
    setting = one(db, "SELECT value FROM settings WHERE key='model'")
    return setting["value"] if setting else "offline"


def score_weights(db):
    setting = one(db, "SELECT value FROM settings WHERE key='weights'")
    return json.loads(setting["value"]) if setting else engine.WEIGHTS.copy()


def reciprocal_credit(db, idea):
    """Mutual adoption is a review signal, never proof that two accounts colluded.

    Inspect only visible public content. Do not attach another idea's title, text or
    identifier to this project's snapshots.
    """
    if idea["visibility"] != "public":
        return set()
    pairs = rows(db, """SELECT DISTINCT given.user_id FROM entries given
        JOIN ideas other ON other.owner_id=given.user_id
        JOIN entries received ON received.idea_id=other.id
        WHERE given.idea_id=? AND given.user_id!=? AND received.user_id=?
          AND other.hidden=0 AND other.visibility='public'
          AND given.hidden=0 AND received.hidden=0
          AND given.status='accepted' AND received.status='accepted'
          AND given.kind!='support' AND received.kind!='support'""",
        idea["id"], idea["owner_id"], idea["owner_id"])
    return {row["user_id"] for row in pairs}


def input_signature(idea, versions, comments, model, weights=None, suspicious_user_ids=()):
    # Exclude user-specific flags such as saved.
    return digest(json.dumps([idea["visibility"], versions, comments, model,
                              weights or engine.WEIGHTS, sorted(suspicious_user_ids)], sort_keys=True))


def validate_generation(db, request, iid, signature):
    user = current(db, request)
    idea = find_idea(db, iid, user, owner=True)
    versions, comments = sources(db, idea, idea["visibility"] == "private")
    if signature != input_signature(idea, versions, comments, model_setting(db),
                                    score_weights(db), reciprocal_credit(db, idea)):
        fail(409, "Sources or settings changed. Please regenerate.")
    return user, idea


@app.post("/api/ideas/{iid}/generate")
def generate(iid: ID, data: Generate, request: Request):
    with connect(True) as db:
        user = current(db, request)
        idea = find_idea(db, iid, user, owner=True)
        throttle(db, f"plan:{user['id']}", 10, 60)
        versions, comments = sources(db, idea, idea["visibility"] == "private")
        model = model_setting(db)
        weights, flagged = score_weights(db), reciprocal_credit(db, idea)
        signature = input_signature(idea, versions, comments, model, weights, flagged)
    # Keep the writer lock free during optional local inference. Reject stale results.
    plan = engine.generate(idea, versions, comments, lang=data.lang,
                           model="offline" if model == "deepseek" else model)
    scores = engine.evaluate(idea, versions, comments, weights=weights, suspicious_user_ids=flagged)
    if model == "deepseek":
        if idea["visibility"] == "public" and data.cloud_consent:
            # Stop before constructing any cloud payload if local drafting went stale.
            with connect() as db:
                user, idea = validate_generation(db, request, iid, signature)
            # Guard both initial transfer and retries inside each quota reservation.
            plan, scores = cloud.enrich(
                plan, scores, connect, user["id"], idea["visibility"],
                check_current=lambda db: validate_generation(db, request, iid, signature),
            )
        else:
            plan.update(fallback=True, fallback_reason=(
                "private" if idea["visibility"] == "private" else "consent_required"))
    with connect(True) as db:
        user, idea = validate_generation(db, request, iid, signature)
        pid = insert(db, "plans", idea_id=iid, visibility=idea["visibility"],
                     payload=json.dumps({"plan": plan, "scores": scores}),
                     fingerprint=signature, created_at=stamp())
        if idea["visibility"] == "public":
            notify(db, idea, user["id"], "New proposal and contribution scores")
        audit(db, user["id"], "generate." + plan["model"], pid)
        return {"ok": True, "id": pid}


class Appeal(Data):
    reason: Reason


class ScoreAction(Appeal):
    plan_id: ID | None = None


class Review(ScoreAction):
    user_id: ID
    score: float = Field(ge=0, le=100, allow_inf_nan=False, strict=True)


def scored(db, idea, user_id, plan_id):
    item = latest(db, idea)
    if not item:
        fail(409, "Generate a proposal first")
    if plan_id is not None and plan_id != item["id"]:
        fail(409, "Scorecard updated. Reload before submitting.")
    if not any(s["user_id"] == user_id for s in json.loads(item["payload"])["scores"]["rows"]):
        fail(403, "Participant is not on this scorecard")
    return item["id"]


@app.post("/api/ideas/{iid}/appeals")
def appeal(iid: ID, data: ScoreAction, request: Request):
    with connect(True) as db:
        user = current(db, request)
        idea = find_idea(db, iid, user)
        pid = scored(db, idea, user["id"], data.plan_id)
        if one(db, """SELECT id FROM appeals WHERE plan_id=? AND user_id=?
                AND status='open'""", pid, user["id"]):
            fail(409, "An appeal is already open")
        aid = insert(db, "appeals", idea_id=iid, plan_id=pid, user_id=user["id"],
                     reason=data.reason, created_at=stamp())
        admins = rows(db, "SELECT id FROM users WHERE role='admin'")
        notify(db, idea, user["id"], "Score appealed", {u["id"] for u in admins} | {idea["owner_id"]})
        audit(db, user["id"], "appeal", aid)
        return {"ok": True, "id": aid}


@app.post("/api/ideas/{iid}/review")
def review(iid: ID, data: Review, request: Request):
    with connect(True) as db:
        user = current(db, request)
        idea = find_idea(db, iid, user, owner=True)
        pid = scored(db, idea, data.user_id, data.plan_id)
        rid = insert(db, "reviews", idea_id=iid, plan_id=pid,
                     **data.model_dump(exclude={"plan_id"}), created_at=stamp())
        notify(db, idea, user["id"], "Score reviewed", {data.user_id})
        audit(db, user["id"], "review", rid)
        return {"ok": True, "id": rid}


class Resolve(Data):
    response: Reason


@app.post("/api/appeals/{aid}/resolve")
def resolve(aid: ID, data: Resolve, request: Request):
    with connect(True) as db:
        user = current(db, request, admin=True)
        a = one(db, "SELECT * FROM appeals WHERE id=?", aid)
        if not a:
            fail(404, "Appeal unavailable")
        if a["status"] != "open":
            fail(409, "Already resolved")
        if a["user_id"] == user["id"]:
            fail(403, "A different administrator must resolve this appeal")
        db.execute("UPDATE appeals SET resolution=?,status='resolved' WHERE id=?", (data.response, aid))
        idea = one(db, "SELECT * FROM ideas WHERE id=?", a["idea_id"])
        notify(db, idea, user["id"], "Appeal resolved", {a["user_id"], idea["owner_id"]})
        audit(db, user["id"], "resolve", aid)
        return {"ok": True}


class Offer(Data):
    amount: Amount
    terms: Reason


class OfferAction(Data):
    status: Literal["accepted", "rejected", "counter"]
    amount: Amount | None = None
    terms: Reason | None = None


@app.post("/api/ideas/{iid}/offers")
def offer(iid: ID, data: Offer, request: Request):
    with connect(True) as db:
        user = current(db, request)
        if user["role"] != "investor":
            fail(403, "Investor role required")
        idea = find_idea(db, iid, user)
        if idea["status"] == "closed" or idea["visibility"] != "public":
            fail(409, "Not accepting offers")
        throttle(db, f"offer:{user['id']}", 15, 60)
        oid = insert(db, "offers", user_id=user["id"], idea_id=iid, **data.model_dump(),
                     status="pending", created_at=stamp())
        db.execute("""INSERT INTO offer_history(offer_id,actor_id,status,amount,terms,created_at)
            SELECT id,user_id,status,amount,terms,created_at FROM offers WHERE id=?""", (oid,))
        notify(db, idea, user["id"], "New simulated offer", {idea["owner_id"]})
        audit(db, user["id"], "offer", oid)
        return {"ok": True, "id": oid}


@app.post("/api/offers/{oid}/decide")
def respond_offer(oid: ID, data: OfferAction, request: Request):
    """Only the receiving party may act. No ownership or payment state exists."""
    with connect(True) as db:
        user = current(db, request)
        item = one(db, "SELECT * FROM offers WHERE id=?", oid)
        if not item:
            fail(404, "Offer unavailable")
        idea = find_idea(db, item["idea_id"], user)
        parties = {idea["owner_id"], item["user_id"]}
        if user["id"] not in parties:
            fail(404, "Offer unavailable")
        if item["status"] not in {"pending", "counter"}:
            fail(409, "Already decided")
        counter = item["status"] == "counter"
        if user["id"] != (item["user_id"] if counter else idea["owner_id"]):
            fail(403, "Awaiting the other party")
        if idea["visibility"] != "public":
            fail(409, "Reopen public access to respond")
        if data.status == "counter":
            if counter:
                fail(403, "Investors may accept or reject a counteroffer")
            if data.amount is None or data.terms is None:
                fail(422, "Enter both amount and terms")
            db.execute("""UPDATE offers SET status='counter', original_amount=amount,
                original_terms=terms,amount=?,terms=?,counter=? WHERE id=?""",
                (data.amount, data.terms, stamp(), oid))
        else:
            if data.amount is not None or data.terms is not None:
                fail(422, "Changing terms requires a counteroffer")
            db.execute("UPDATE offers SET status=? WHERE id=?", (data.status, oid))
        db.execute("""INSERT INTO offer_history(offer_id,actor_id,status,amount,terms,created_at)
            SELECT id,?,status,amount,terms,? FROM offers WHERE id=?""", (user["id"], stamp(), oid))
        notify(db, idea, user["id"], "Simulated offer " + data.status, parties)
        audit(db, user["id"], "offer." + data.status, oid)
        return {"ok": True}


class Report(Appeal):
    comment_id: ID | None = None


@app.post("/api/ideas/{iid}/report")
def report(iid: ID, data: Report, request: Request):
    with connect(True) as db:
        user = current(db, request)
        idea = find_idea(db, iid, user)
        if idea["visibility"] != "public":
            fail(403, "Only public content may be reported")
        if data.comment_id and not one(db, """SELECT id FROM entries
            WHERE id=? AND idea_id=? AND hidden=0""", data.comment_id, iid):
            fail(404, "Comment unavailable")
        throttle(db, f"report:{user['id']}", 10, 60)
        rid = insert(db, "reports", user_id=user["id"], idea_id=iid,
                     reason=data.reason, entry_id=data.comment_id, created_at=stamp())
        audit(db, user["id"], "report", rid)
        return {"ok": True, "id": rid}


@app.get("/api/admin")
def admin(request: Request):
    with connect() as db:
        current(db, request, admin=True)
        with _usage_lock:
            api_stats = {"requests": _usage["requests"], "errors": _usage["errors"]}
        return dict(
            api_stats=api_stats,
            users=rows(db, "SELECT id,name,role,disabled FROM users ORDER BY id"),
            reports=rows(db, """SELECT id,idea_id,entry_id comment_id,reason,status
                FROM reports ORDER BY id DESC"""),
            audit=rows(db, """SELECT a.id,a.action,u.name,a.target,a.created_at FROM audit a
                LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 200"""),
            usage=one(db, "SELECT COUNT(*) n FROM plans")["n"],
            model=model_setting(db),
            weights=score_weights(db),
            cloud=cloud.stats(db),
            model_usage=rows(db, """SELECT json_extract(payload,'$.plan.mode') AS provider,
                COUNT(*) AS count FROM plans GROUP BY provider ORDER BY provider"""),
            system=f"SQLite {sqlite3.sqlite_version} · connected",
            appeals=rows(db, APPEALS + " ORDER BY a.id DESC"),
        )


class Disable(Data):
    disabled: bool = Field(strict=True)


@app.post("/api/admin/users/{uid}")
def disable_user(uid: ID, data: Disable, request: Request):
    with connect(True) as db:
        user = current(db, request, admin=True)
        account = one(db, "SELECT id,role FROM users WHERE id=?", uid)
        if not account:
            fail(404, "Account unavailable")
        if account["role"] == "admin":
            fail(403, "Administrator access cannot be changed here")
        db.execute("UPDATE users SET disabled=? WHERE id=?", (data.disabled, uid))
        if data.disabled:
            db.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        audit(db, user["id"], "disable" if data.disabled else "enable", uid)
        return {"ok": True}


class Moderation(Data):
    action: Literal["hide", "dismiss"]


@app.post("/api/admin/reports/{rid}")
def moderate(rid: ID, data: Moderation, request: Request):
    with connect(True) as db:
        user = current(db, request, admin=True)
        item = one(db, "SELECT * FROM reports WHERE id=?", rid)
        if not item:
            fail(404, "Report unavailable")
        if item["status"] != "open":
            fail(409, "Report already closed")
        if data.action == "hide":
            if item["entry_id"]:
                db.execute("UPDATE entries SET hidden=1 WHERE id=?", (item["entry_id"],))
                # Retract derived quotes, including private snapshots, on moderation.
                db.execute("UPDATE plans SET hidden=1 WHERE idea_id=?", (item["idea_id"],))
            else:
                db.execute("UPDATE ideas SET hidden=1 WHERE id=?", (item["idea_id"],))
        db.execute("UPDATE reports SET status=? WHERE id=?", (data.action, rid))
        audit(db, user["id"], "report." + data.action, rid)
        return {"ok": True}


class Model(Data):
    model: Literal["offline", "ollama", "deepseek"]


class Weights(Data):
    weights: dict[str, Annotated[int, Field(ge=0, le=100)]]


@app.post("/api/admin/weights")
def set_weights(data: Weights, request: Request):
    with connect(True) as db:
        user = current(db, request, admin=True)
        try:
            weights = engine.validate_weights(data.weights)
        except ValueError:
            fail(422, "Send all five integer weights with a total of 100.")
        encoded = json.dumps(weights, separators=(",", ":"))
        db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('weights',?)", (encoded,))
        audit(db, user["id"], "weights." + encoded)
        return {"ok": True, "weights": weights}


@app.post("/api/admin/model")
def change_model(data: Model, request: Request):
    with connect(True) as db:
        user = current(db, request, admin=True)
        db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('model',?)", (data.model,))
        audit(db, user["id"], "model." + data.model)
        return {"ok": True}


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


app.mount("/static", StaticFiles(directory=ROOT / "static", check_dir=False), name="static")
