"""Serve both real upstream targets and their matching Codex-backed mock hosts."""
import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def serve(state):
    processes = []
    try:
        for n, scenario in enumerate(("openai-dice", "openai-dice-broken")):
            server = state / scenario / "mcp_app_basics_node"
            target_env = {k: os.environ[k] for k in ("HOME", "PATH", "TMPDIR", "LANG") if k in os.environ}
            target_env["PORT"] = str(9462 + n)
            processes.append(subprocess.Popen(
                ["node", "--import", str(HERE / "loopback.mjs"), "--import", "tsx", "src/server.ts"],
                cwd=server, env=target_env,
            ))
            processes.append(subprocess.Popen(
                [sys.executable, "-m", "host", "--port", str(9460 + n),
                 "--scenario", str(HERE / f"{scenario}.scenario.json")], cwd=REPO,
            ))
        while all(p.poll() is None for p in processes):
            time.sleep(0.3)
        raise RuntimeError("A demo process exited. See its output above.")
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    args = parser.parse_args()
    if not (args.state / "build.json").is_file():
        parser.error("run prepare.py first")
    def stop(signum, frame):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, stop)
    try:
        serve(args.state.resolve())
    except KeyboardInterrupt:
        pass
