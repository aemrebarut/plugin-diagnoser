"""Launch a disposable copy of the real Tasting Loops Work service."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import tempfile
import time

TEMPLATE = Path(__file__).resolve().parents[1] / "examples/tasting-loops.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help="local Tasting Loops git checkout (read-only)")
    parser.add_argument("--ref", default="HEAD", help="committed source to export")
    args = parser.parse_args()
    uv = shutil.which("uv")
    if not uv:
        parser.exit(1, "Install uv to run the target's PEP 723 launcher.\n")
    git = ["git", "-C", str(args.checkout)]
    commit = subprocess.check_output([*git, "rev-parse", "--verify", "--end-of-options",
                                      args.ref + "^{commit}"], text=True).strip()
    os.umask(0o077)
    state = Path(tempfile.mkdtemp(prefix="pd-tasting-loops-"))
    source = state / "source"
    source.mkdir()
    with subprocess.Popen([*git, "archive", commit, "platform", "foundation", "lookahead",
                           "inference", "generation", "ui", "yolo"], stdout=subprocess.PIPE) as archive:
        subprocess.run(["tar", "-x", "-C", str(source)], stdin=archive.stdout, check=True)
        if archive.wait():
            parser.exit(1, "Could not export the Tasting Loops source revision.\n")

    scenario = json.loads(TEMPLATE.read_text())
    bearer = secrets.token_hex(32)
    key = scenario["connection"]["bearerEnv"]
    (state / "target.env").write_text(f"export {key}={bearer}\n")
    # The upstream launcher only needs its own credential. Do not inherit model keys.
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG", "UV_CACHE_DIR")
           if k in os.environ}
    env.update(TASTE_MCP_TOKEN=bearer, PYTHONDONTWRITEBYTECODE="1")
    log = state / "server.log"
    print(f"Disposable target directory: {state}", flush=True)
    with log.open("w") as output:
        server = subprocess.Popen([uv, "run", "--script", "platform/run.py", "--mode", "work",
                                   "--port", "0", "--database", str(state / "work.sqlite"),
                                   "--trace-file", str(state / "trace.jsonl")], cwd=source, env=env,
                                  stdout=output, stderr=subprocess.STDOUT, start_new_session=True)

    def stop(signum, frame):
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, stop)
    try:
        deadline = time.monotonic() + 120
        while server.poll() is None and time.monotonic() < deadline:
            match = re.search(r"Uvicorn running on (http://127\.0\.0\.1:\d+)", log.read_text())
            if match:
                break
            time.sleep(0.1)
        else:
            parser.exit(1, f"Target startup failed. Inspect {log} locally.\n")
        scenario["connection"]["url"] = match[1] + "/mcp"
        path = state / "scenario.json"
        path.write_text(json.dumps(scenario, indent=2) + "\n")
        print(f"Source revision: {commit}\nEndpoint: {match[1]}/mcp\nScenario: {path}\n"
              f"Server-side environment: {state / 'target.env'}\nTarget trace: {state / 'trace.jsonl'}\n"
              "Stop with Ctrl-C. The private directory is retained for evidence.", flush=True)
        return server.wait()
    finally:
        if server.poll() is None:
            os.killpg(server.pid, signal.SIGTERM)
            server.wait()


if __name__ == "__main__":
    raise SystemExit(main())
