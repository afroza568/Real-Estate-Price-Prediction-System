#!/usr/bin/env python3
"""One-click launcher - works on Windows, macOS and Linux, in VS Code, a terminal or GitHub Codespaces.

    python run.py              # first time: set up everything, then open http://localhost:5000
    python run.py --lan        # also reachable from phones/laptops on the same Wi-Fi
    python run.py --train      # full re-training (grid search, about 2 minutes)
    python run.py --test       # all tests (API + browser) and exit
    python run.py --sample     # sample-response mode (no model)
    python run.py --no-venv    # use the current Python as-is (Codespaces / Docker)

Double-click alternatives: run.bat (Windows), run.sh (macOS / Linux).

What happens on the first run:
  1. a virtual environment .venv is created. If your Python is very new (3.14+), uv is used to
     download Python 3.12, because some libraries have no wheels for brand-new Python versions yet
  2. requirements.txt is installed (again only when the file changes)
  3. the model is checked: if it is missing, or was saved by another scikit-learn version,
     it is retrained with the saved best settings (about 10 seconds)
  4. the Flask server starts and your browser opens
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import venv
import webbrowser
from pathlib import Path

os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
IS_WIN = os.name == "nt"
VENV_PY = VENV / ("Scripts/python.exe" if IS_WIN else "bin/python")
STAMP = VENV / ".installed"
IN_CLOUD_IDE = bool(os.getenv("CODESPACES") or os.getenv("GITPOD_WORKSPACE_ID"))


def sh(*cmd) -> int:
    print("  $", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.call([str(c) for c in cmd], cwd=ROOT)


def in_project_venv() -> bool:
    try:
        return Path(sys.prefix).resolve() == VENV.resolve()
    except OSError:
        return False


def find_uv():
    found = shutil.which("uv")
    if found:
        return found
    for p in (Path.home() / ".local" / "bin" / ("uv.exe" if IS_WIN else "uv"),
              Path.home() / ".cargo" / "bin" / ("uv.exe" if IS_WIN else "uv")):
        if p.exists():
            return str(p)
    return None


def ensure_venv(no_venv: bool):
    if no_venv or in_project_venv():
        return
    if not VENV_PY.exists():
        print("• Creating virtual environment .venv …")
        uv = find_uv()
        if not uv and sys.version_info >= (3, 14):
            print("• Your Python is very new - installing uv to get Python 3.12 …")
            sh(sys.executable, "-m", "pip", "install", "--user", "--quiet", "uv")
            uv = find_uv() or shutil.which("uv")
        if uv:
            if sh(uv, "venv", "--seed", "--python", "3.12", VENV) != 0:
                sys.exit("Could not create .venv with uv - install Python 3.12 from python.org and try again.")
        else:
            venv.EnvBuilder(with_pip=True).create(VENV)
    # restart this script with the project's Python
    sys.exit(subprocess.call([str(VENV_PY), str(Path(__file__).resolve()), *sys.argv[1:]], cwd=ROOT))


def ensure_packages(dev: bool):
    req = ROOT / ("requirements-dev.txt" if dev else "requirements.txt")
    marker = f"{req.name}:{int(req.stat().st_mtime)}"
    stamp = STAMP if in_project_venv() else ROOT / ".installed"
    if stamp.exists() and marker in stamp.read_text():
        return
    print(f"• Installing {req.name} (first run: a few minutes) …")
    sh(sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", "pip")
    if sh(sys.executable, "-m", "pip", "install", "-r", req) != 0:
        sys.exit("pip install failed - check your internet connection and try again.")
    if dev:
        sh(sys.executable, "-m", "playwright", "install", "chromium")
    stamp.write_text((stamp.read_text() if stamp.exists() else "") + marker + "\n")


def lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def free_port(preferred: int) -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return preferred


def main():
    ap = argparse.ArgumentParser(description="Real Estate Price Prediction System launcher")
    ap.add_argument("--train", action="store_true", help="full re-training with grid search")
    ap.add_argument("--test", action="store_true", help="run all tests and exit")
    ap.add_argument("--sample", action="store_true", help="sample-response mode (no model)")
    ap.add_argument("--lan", action="store_true", help="allow other devices on the same network")
    ap.add_argument("--port", type=int, default=int(os.getenv("PORT", 5000)))
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--no-venv", action="store_true", help="use the current Python (Codespaces/Docker)")
    a = ap.parse_args()
    os.chdir(ROOT)
    print("\n⌂ Real Estate Price Prediction System\n")
    if sys.version_info < (3, 10):
        sys.exit(f"Python 3.10 or newer is needed (you have {sys.version.split()[0]}). Get it from python.org.")

    ensure_venv(a.no_venv or IN_CLOUD_IDE)
    ensure_packages(dev=a.test)

    if a.train:
        print("• Cleaning data and training (full grid search) …")
        if sh(sys.executable, "-m", "ml.cleaning") or sh(sys.executable, "-m", "ml.train"):
            sys.exit("Training failed - see the error above.")
    elif not a.sample:
        sh(sys.executable, "-m", "ml.train", "--fast", "--if-needed")
    if a.test:
        sys.exit(sh(sys.executable, "-m", "tests.run_all"))

    if a.sample:
        os.environ["SAMPLE_MODE"] = "1"
    os.environ["AUTO_TRAIN"] = "0"  # already checked above
    host = "0.0.0.0" if (a.lan or IN_CLOUD_IDE) else "127.0.0.1"
    port = free_port(a.port)
    url = f"http://localhost:{port}"
    print("\n" + "=" * 60)
    print(f"  Website:  {url}")
    if a.lan:
        print(f"  Phone / other laptop on the same Wi-Fi:  http://{lan_ip()}:{port}")
    if IN_CLOUD_IDE:
        print("  Codespaces: open the 'Ports' tab and click the globe icon next to port", port)
    print("  Stop: Ctrl+C")
    print("=" * 60 + "\n", flush=True)
    if not a.no_browser and not IN_CLOUD_IDE:
        threading.Thread(target=lambda: (time.sleep(2), webbrowser.open(url)), daemon=True).start()
    sys.path.insert(0, str(ROOT))
    from backend.app import app

    app.run(host=host, port=port, threaded=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
