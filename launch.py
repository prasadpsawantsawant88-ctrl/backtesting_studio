"""Start Backtesting Studio. Called by start.bat and start.sh from inside .venv. Standard library only.

Installs Python packages and rebuilds the web app only when their inputs have changed, keeps a daily copy of the
database, reuses a copy that is already running, and opens the browser once the server answers.
"""
import hashlib
import os
from backend import local_store
import json
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "frontend"
DB = ROOT / "backtesting_studio.db"
BACKUPS = ROOT / "backups"
PORTS = range(8000, 8011)
# Pages removed from the app. Unzipping a new download over an old folder leaves them behind and breaks the build.
RETIRED = ("app/universe/run/page.tsx",)
KEEP_BACKUPS = 14
REBUILD_ENV = 3    # exit code that asks start.bat to recreate .venv


def digest(paths):
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(p.relative_to(ROOT).as_posix().encode())
        h.update(p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def install_packages():
    stamp, want = ROOT / ".venv" / ".requirements-hash", digest([ROOT / "requirements.txt"])
    if read(stamp) == want:
        return
    if subprocess.call([sys.executable, "-m", "pip", "install", "--help"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL):
        print("The installer inside .venv is damaged.")
        sys.exit(REBUILD_ENV)
    print("Installing Python packages (first run, or the list changed)...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")])
    stamp.parent.mkdir(exist_ok=True)
    stamp.write_text(want)


def web_sources():
    files = [p for d in ("app", "components", "lib", "public") for p in (WEB / d).rglob("*") if p.is_file()]
    names = ("package.json", "package-lock.json", "next.config.mjs", "tailwind.config.ts", "tsconfig.json", "postcss.config.js")
    return files + [WEB / n for n in names if (WEB / n).exists()]


def set_aside_retired():
    for name in RETIRED:
        old = WEB / name
        if old.is_file():
            old.replace(old.with_name(old.name + ".old"))
            print(f"Set aside a file left over from an older version: frontend/{name}")


def build_web():
    set_aside_retired()
    index, stamp, want = WEB / "out" / "index.html", WEB / "out" / ".build-hash", digest(web_sources())
    if index.exists() and read(stamp) == want:
        return
    npm = shutil.which("npm")
    if not npm:
        if index.exists():
            print("WARNING: the web app is out of date, but Node.js was not found. Starting the previous build.")
            return
        sys.exit("The web app is not built and Node.js was not found. Install Node.js LTS from https://nodejs.org/ and run this again.")
    print("Building the web app (first run, or the code changed). This takes a few minutes.")
    lock_stamp, lock = WEB / "node_modules" / ".lock-hash", digest([WEB / "package-lock.json"])
    if read(lock_stamp) != lock:
        subprocess.check_call([npm, "ci"], cwd=WEB)
        lock_stamp.write_text(lock)
    subprocess.check_call([npm, "run", "build"], cwd=WEB)
    stamp.write_text(want)


def backup_database(db=DB, folder=BACKUPS, today=None):
    """One consistent copy per day, taken before the app touches the database. Keeps the newest KEEP_BACKUPS."""
    if not db.exists():
        return None
    folder.mkdir(exist_ok=True)
    target = folder / f"{db.stem}-{today or date.today():%Y%m%d}.db"
    if not target.exists():
        part = target.with_suffix(".part")
        src, dst = sqlite3.connect(db), sqlite3.connect(part)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        part.replace(target)
    for old in sorted(folder.glob(f"{db.stem}-*.db"))[:-KEEP_BACKUPS]:
        old.unlink()
    return target


def is_studio(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1) as r:
            return json.load(r).get("app") == "backtesting-studio"
    except (OSError, ValueError, AttributeError):
        return False


def is_free(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def open_when_ready(port):
    for _ in range(120):
        if is_studio(port):
            webbrowser.open(f"http://127.0.0.1:{port}")
            return
        time.sleep(0.5)


def main():
    for port in PORTS:
        if is_studio(port):
            print(f"Backtesting Studio is already running. Opening http://127.0.0.1:{port}")
            webbrowser.open(f"http://127.0.0.1:{port}")
            return
    port = next((p for p in PORTS if is_free(p)), None)
    if port is None:
        sys.exit("Ports 8000 to 8010 are all in use. Close the program using them and try again.")
    try:
        install_packages()
        build_web()
    except subprocess.CalledProcessError as exc:
        sys.exit(f"Setup failed ({exc}). Read the error above. If it is about a download or connection, check your internet and run this again.")
    try:
        db = local_store.prepare(local_store.profile(), DB)
        os.environ["STUDIO_DATA_DIR"] = str(db.parent)
        saved = backup_database(db, db.parent / "backups")
    except (OSError, ValueError, sqlite3.Error) as exc:
        sys.exit(f"Could not back up the database, so the app was not started: {exc}")
    if saved:
        print(f"Database backup: {saved}")
    threading.Thread(target=open_when_ready, args=(port,), daemon=True).start()
    print(f"\nBacktesting Studio is running at http://127.0.0.1:{port}\nKeep this window open while you use it. Close it to stop the app.\n")
    try:
        sys.exit(subprocess.call([sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(port)], cwd=ROOT))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
