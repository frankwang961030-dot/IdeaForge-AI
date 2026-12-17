"""Loopback-only owner demo. Use python -m uvicorn app:app for a blank database."""
import os
from pathlib import Path
import sys
import socket
import threading
import time
import webbrowser
from urllib.request import ProxyHandler, build_opener

import uvicorn
import seed

URL = "http://127.0.0.1:8765/"
ROOT = Path(__file__).resolve().parent
os.environ["IDEAFORGE_DB"] = str(ROOT / "local" / "demo.sqlite3")
os.environ.setdefault("IDEAFORGE_ALLOW_VAULT","1")
opener = build_opener(ProxyHandler({}))

def ready():
    try:
        with opener.open(URL+"openapi.json", timeout=1) as response:
            return response.status == 200 and b"/api/admin/weights" in response.read()
    except OSError:
        return False

def show():
    for _ in range(60):
        if ready():
            if "--no-browser" not in sys.argv:
                webbrowser.open(URL)
            return
        time.sleep(0.2)

if __name__ == "__main__":
    print(f"IdeaForge AI    {URL}\nDemo passwords are in local/demo.json. Keep this file private.",flush=True)
    if ready():
        show()
    else:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 8765))
            fresh=seed.seed()
            if fresh:
                import app
                import credentials
                if credentials.read_key():
                    with app.connect(True) as db:
                        db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('model','deepseek')")
            threading.Thread(target=show,daemon=True).start()
            config=uvicorn.Config("app:app",proxy_headers=False,access_log=False)
            uvicorn.Server(config).run(sockets=[sock])
