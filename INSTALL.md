# Run IdeaForge AI locally

Use a fresh source directory on a trusted computer. Run commands from the directory containing `app.py` and `requirements.txt`. The tested setup was Windows, Python 3.12 and Chrome. Only package installation requires internet access for the offline walkthrough. There is no frontend build or external database to configure.

## Windows

For a new installation without provider credentials, double-click **Start.cmd**. It creates the virtual environment if needed, installs missing runtime packages, seeds a new demo and opens [the local site](http://127.0.0.1:8765/). Leave the console open. An existing instance on the same port may be reused.

For explicit offline testing, start in a fresh copy with port 8765 free. Use a new PowerShell session so the settings below last only for that session.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:IDEAFORGE_ALLOW_VAULT = '0'
$env:IDEAFORGE_DAILY_CALLS = '0'
Remove-Item Env:DEEPSEEK_API_KEY, Env:IDEAFORGE_LOCAL_MODEL -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe launch.py
```

The environment changes affect this process and its children. They leave stored credentials untouched. On a fresh database the launcher may select DeepSeek when it finds a configured key. Existing databases retain their administrator settings. Select **Offline** in Admin if needed.

## macOS or Linux

These equivalent commands are provided for portability. They have not been verified on those hosts.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
env -u DEEPSEEK_API_KEY -u IDEAFORGE_LOCAL_MODEL IDEAFORGE_ALLOW_VAULT=0 IDEAFORGE_DAILY_CALLS=0 .venv/bin/python launch.py
```

## Check that setup worked

1. Open [the local site](http://127.0.0.1:8765/) if the browser did not open. Look for **ShadeRoute** among the seven seeded projects.
2. Read the generated password for Mira from `local/demo.json` privately. Sign in and open ShadeRoute’s proposal. It should show a saved offline draft with nine sections. Follow a citation to a version or comment.
3. Use the [reviewer walkthrough](README.md) for the remaining roles. Stop the server with **Ctrl+C** in the console that started it. Restarting reuses `local/demo.sqlite3`.

**Keep the entire local directory private.** The application launcher always uses `local/demo.sqlite3`. If the database and generated account file no longer match, preserve both for recovery and use a new copy in a separate directory. Stop the old instance first. Avoid deleting a working database to fix a login.

## Reproduce the checks

Use a disposable source copy with Google Chrome installed. Start a new PowerShell session, repeat the Windows environment setup above without starting the server, then run the following commands. The browser scripts start isolated servers on temporary ports. They write screenshots and logs under `evidence/phase2` and can replace existing test artifacts.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -X utf8 -m pytest -q tests
New-Item -ItemType Directory -Path evidence -Force | Out-Null
.\.venv\Scripts\python.exe -X utf8 journey.py
.\.venv\Scripts\python.exe -X utf8 journey2.py
```

The reference run passed 91 pytest cases, 16 original Chrome journeys and 7 additional journeys. A Starlette warning concerns the HTTP test client. The checks include provider simulations and offline recovery. No paid verification is required. A failing live connection and a failing local regression are separate issues.

## Optional inference and recovery

- **DeepSeek Flash.** Use only on a separately approved, budgeted installation with permission to transfer the selected text. Configure a dedicated server credential privately, choose DeepSeek in Admin and approve the individual generation on a public project. Do not enter credentials in the app or include them in a repository. A retry may incur a charge. Set account spending limits independently of the local estimates.
- **Ollama.** An operator can configure an existing local model with `IDEAFORGE_LOCAL_MODEL` before starting the server, then select Ollama in Admin. Check that the service stays local and that its model license permits the use. No weights are bundled.
- **Unexpected offline label.** Inspect consent, provider settings, credentials and quota. Read the saved provider label before describing an output as model-generated. Offline proposals remain usable.
- **Source changed.** Refresh and inspect the latest version or scorecard before retrying. A new cloud generation can send new excerpts and cost money.
- **No page appears.** Check Python 3.12, the package installation output and port 8765. Shut down only your own prior demo. If another service owns the port, choose a different workstation or an isolated environment.
