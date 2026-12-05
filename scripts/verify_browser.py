"""Browser test using isolated API/worker/database/Git and Vite processes.

Install once: npm --prefix frontend ci && (cd frontend && npx playwright install chromium)
Run: .venv/bin/python scripts/verify_browser.py
No user demo state is reset or approved by this test.
"""

import os
import argparse
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import httpx
import yaml
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.demo_setup import setup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dropdowns", action="store_true", help="Also check dropdown keyboard, search and layout behavior")
    parser.add_argument("--artifacts", help="Write browser results to a separate evidence directory")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    python = str(root / ".venv/bin/python")
    children = []
    with tempfile.TemporaryDirectory(prefix="sentinal-browser-") as temp:
        base = Path(temp)
        (base / "config").symlink_to(root / "config", target_is_directory=True)
        (base / "problem").symlink_to(root / "problem", target_is_directory=True)
        policy = setup(base, "G")
        settings = yaml.safe_load(policy.read_text())
        settings["reasoning"]["adapter"] = "rules"
        policy.write_text(yaml.safe_dump(settings))
        database = base / "ui.db"
        env = {
            **os.environ,
            "OTEL_TRACES_EXPORTER": "none",
            "SENTINAL_API_URL": "http://127.0.0.1:18090",
        }
        env.pop("OTEL_EXPORTER_OTLP_ENDPOINT", None)
        if args.artifacts:
            env["SENTINAL_BROWSER_ARTIFACTS"] = str(Path(args.artifacts).resolve())
        if args.dropdowns:
            env["SENTINAL_BROWSER_SCREENSHOTS"] = "0"

        def start(args, name):
            handle = (base / name).open("w")
            process = subprocess.Popen(
                args, cwd=root, env=env, stdout=handle, stderr=subprocess.STDOUT
            )
            children.append((process, handle))
            return process

        def ready(url):
            for _ in range(100):
                try:
                    if httpx.get(url, timeout=1).status_code == 200:
                        return
                except httpx.HTTPError:
                    pass
                time.sleep(0.1)
            raise RuntimeError("Test server did not become ready: " + url)

        try:
            for port in (18090, 5174):
                with socket.socket() as sock:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    sock.bind(("127.0.0.1", port))
            start(
                [
                    python,
                    "-c",
                    f"import uvicorn; from backend.api.main import create_app; uvicorn.run(create_app(database_path={str(database)!r},recovery_path={str(policy)!r}),host='127.0.0.1',port=18090)",
                ],
                "api.log",
            )
            start(
                [
                    python,
                    "-m",
                    "backend.worker",
                    "--database-path",
                    str(database),
                    "--recovery-config",
                    str(policy),
                ],
                "worker.log",
            )
            start(
                [
                    "node",
                    "frontend/node_modules/vite/bin/vite.js",
                    "frontend",
                    "--config",
                    "frontend/vite.config.js",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "5174",
                    "--strictPort",
                    "--bypass-lock",
                ],
                "vite.log",
            )
            ready("http://127.0.0.1:18090/ready")
            ready("http://127.0.0.1:5174/")
            if args.dropdowns:
                subprocess.run(
                    ["node", "scripts/dropdown_smoke.cjs"], cwd=root, env=env, check=True
                )
            subprocess.run(
                ["node", "scripts/browser_smoke.cjs"], cwd=root, env=env, check=True
            )
        except BaseException:
            for process, handle in children:
                handle.flush()
            for file in base.glob("*.log"):
                print(file.name, file.read_text()[-2500:])
            raise
        finally:
            for process, handle in reversed(children):
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(15)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                handle.close()


if __name__ == "__main__":
    main()
