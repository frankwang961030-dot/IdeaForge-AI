"""Optional fictional demo data. Never seeded at application startup."""
import json
import os
import secrets
from pathlib import Path

import app
import engine

ACCOUNTS = {
    "Mira": "creator", "Sol": "collaborator", "Noa": "collaborator",
    "Vale": "investor", "Admin": "admin", "Sky": "member",
    "Kian": "creator", "Lena": "creator",
}

PROJECTS = [
    ("Mira", "Climate", "ShadeRoute",
     "Help students walk home in extreme heat. Build a map that connects shaded streets, drinking fountains and cool public spaces. A two-school pilot could test walking time and shade coverage using offline map tiles and a small city grant.",
     [
         ("Sol", "support", "A school walking group could compare two routes each week using a handheld thermometer."),
         ("Noa", "oppose", "I disagree with live tracking. Storing children's daily routes creates a privacy risk even without names."),
         ("Sol", "improvement", "Store routes only on the device. An offline tile cache refreshed each morning would keep family locations off the server."),
         ("Sky", "neutral", "Who checks whether a listed water fountain is still working?"),
         ("Lena", "branch", "Create a separate accessible route layer with curb cuts, ramp slopes and seating intervals for wheelchair users."),
     ]),
    ("Kian", "Health", "Clinic Relay",
     "Small clinics lose appointments when patients cannot make a call during work hours. Offer a multilingual callback queue with no medical details. Test the service across two neighborhood clinics.",
     [
         ("Noa", "support", "Set aside a daily call window so families know when to expect the clinic to ring."),
         ("Sky", "oppose", "Shared phones can expose appointment details. What happens if someone else picks up?"),
         ("Sol", "improvement", "Use a one-time code on the booking slip to verify a caller before discussing appointment times."),
     ]),
    ("Lena", "Education", "LabShare",
     "Schools often lack equipment for practical science. Share microscope kits through a campus lending library with QR checkout, teacher guides and a repair budget.",
     [
         ("Sky", "neutral", "Would weekend loans let student clubs join the pilot as well?"),
         ("Noa", "improvement", "Photograph each kit at checkout and return. Test missing-part rates over eight classes before scaling."),
         ("Mira", "support", "One science teacher could act as steward for the first month of the trial."),
     ]),
    ("Mira", "Technology", "Signal Bridge",
     "Community field teams need a way to exchange checklists when mobile coverage fails. Build a local-first app that syncs over a shared Wi-Fi network once teams reconnect.",
     [
         ("Noa", "oppose", "Conflict resolution can silently drop edits when volunteers work in separate groups."),
         ("Sol", "improvement", "Use an append-only event log with unique device identifiers. Replay two conflicting edits in an offline test before field deployment."),
     ]),
    ("Kian", "Community", "Tool Circle",
     "Make home repairs cheaper by helping residents borrow tools nearby. Community centers host pickup lockers and volunteers lead short safety workshops.",
     [
         ("Sky", "support", "The first pilot could accept only basic hand tools and provide simple illustrated guides."),
         ("Lena", "branch", "Offer a monthly repair workshop where neighbors can practice before borrowing equipment."),
     ]),
    ("Lena", "Climate", "Rain Ledger",
     "Help school gardens spend less on water. Collect rain barrel readings with low-cost sensors and compare local rainfall against manual watering schedules.",
     [
         ("Sol", "improvement", "Calibrate each sensor against a marked bucket once a week, then compare readings with the last rainfall report."),
     ]),
    ("Kian", "Other", "Quiet Hours",
     "Create a searchable map of quiet times in libraries, museums and public buildings. Visitors can plan a lower-sensory trip without sharing their personal access needs.",
     []),
]


def seed():
    app.init_db()
    path = Path(os.environ.get("IDEAFORGE_DB", app.ROOT / "local" / "ideas.sqlite3"))
    credentials = path.parent / "demo.json"
    with app.connect(True) as db:
        if app.one(db, "SELECT id FROM users LIMIT 1"):
            return False
        passwords = {name: secrets.token_urlsafe(18) for name in ACCOUNTS}
        users = {name: app.add_user(db, name, passwords[name], role) for name, role in ACCOUNTS.items()}
        for account, category, title, body, entries in PROJECTS:
            owner = users[account]
            iid = app.publish(db, owner, app.NewIdea(title=title, body=body, category=category, visibility="public"))
            idea = app.find_idea(db, iid, owner)
            for person, kind, text in entries:
                cid = app.add_comment(db, idea, users[person], app.Comment(kind=kind, body=text))
                if kind == "improvement" and title in {"ShadeRoute", "LabShare"}:
                    db.execute("UPDATE entries SET status='accepted' WHERE id=?", (cid,))
                    app.audit(db, owner["id"], "demo.comment.accepted", cid)
            if title in {"LabShare", "Signal Bridge"}:
                data = app.EditIdea(title=title, body=body, category=category, visibility="public", status="building")
                db.execute("UPDATE ideas SET status='building' WHERE id=?", (iid,))
                app.version(db, iid, data, "building", app.stamp())
            if title == "ShadeRoute":
                versions, comments = app.sources(db, idea)
                snapshot = dict(plan=engine.generate(idea, versions, comments),
                                scores=engine.evaluate(idea, versions, comments))
                pid = app.insert(db, "plans", idea_id=iid, visibility="public",
                                 payload=json.dumps(snapshot), created_at=app.stamp(),
                                 fingerprint=app.input_signature(idea, versions, comments, "offline"))
                app.audit(db, owner["id"], "demo.generate.offline", pid)
        # Exclusive creation prevents replacement of existing owner credentials.
        fd = os.open(credentials, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(passwords, out, indent=2)
        return True


if __name__ == "__main__":
    print("Demo ready. Read demo.json beside your database." if seed()
          else "Existing accounts detected. Demo skipped.")

