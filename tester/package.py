"""Build the local plugin ZIP from committed HEAD. Run with Python 3.11+."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = "plugin-diagnoser-plugin"
PACKAGE = f"tester/{PLUGIN}"
OUTPUT = ROOT / "runs" / "packages" / f"{PLUGIN}.zip"
URL = "http://127.0.0.1:8879/mcp"
REQUIRED = {
    "plugin.json", "mcp.json", ".codex-plugin/plugin.json", ".mcp.json", "server.py",
    "README.md", "skills/creator-onboarding/SKILL.md", "skills/test-with-computer-use/SKILL.md",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def committed_files(commit):
    # Read only named Git blobs. Dotenv files, other untracked files and working-tree
    # changes cannot become release inputs by being present in the source directory.
    files = {}
    for entry in git("ls-tree", "-rz", f"{commit}:{PACKAGE}").split(b"\0"):
        if not entry:
            continue
        meta, path = entry.decode().split("\t", 1)
        if path not in REQUIRED | {"live-view.html"}:
            continue
        mode, kind, blob = meta.split()
        if mode not in {"100644", "100755"} or kind != "blob":
            raise ValueError(f"{path} must be an ordinary file in the commit")
        files[path] = git("cat-file", "blob", blob)
    missing = REQUIRED - files.keys()
    if missing:
        raise ValueError(f"missing required files: {', '.join(sorted(missing))}")
    if b"live-view.html" in files["server.py"] and "live-view.html" not in files:
        raise ValueError("server references live-view.html; merge the registered resource before packing")
    return files


def validate(files):
    portable = json.loads(files["plugin.json"])
    compat = json.loads(files[".codex-plugin/plugin.json"])
    for field in ("name", "version", "description"):
        if portable[field] != compat[field]:
            raise ValueError(f"manifests disagree on {field}")
    if portable["name"] != PLUGIN or portable["extensions"]["com.openai"]["interface"] != compat["interface"]:
        raise ValueError("check the package name and presentation in both manifests")
    if compat["skills"] != "./skills/" or compat["mcpServers"] != "./.mcp.json":
        raise ValueError("compatibility manifest must point to the bundled skills and MCP connection")
    mcp = json.loads(files["mcp.json"])["mcpServers"]
    local = json.loads(files[".mcp.json"])["mcpServers"]
    if mcp != {PLUGIN: {"type": "streamable-http", "url": URL}} or local != {PLUGIN: {"url": URL}}:
        raise ValueError("the local release requires a credential-free loopback MCP connection")


def main():
    commit = git("rev-parse", "HEAD").decode().strip()
    files = committed_files(commit)
    validate(files)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=OUTPUT.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        # Stored entries, sorted names and constant metadata give identical bytes
        # across checkout paths, local clocks, platforms and zlib versions.
        with ZipFile(temp, "w") as archive:
            for name, data in sorted(files.items()):
                entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = (stat.S_IFREG | 0o644) << 16
                archive.writestr(entry, data)
        with ZipFile(temp) as archive:
            if archive.testzip() or sorted(archive.namelist()) != sorted(files):
                raise ValueError("archive membership or checksum mismatch")
        os.replace(temp, OUTPUT)
    finally:
        temp.unlink(missing_ok=True)
    print(f"{OUTPUT}\ncommit {commit}\nsha256 {hashlib.sha256(OUTPUT.read_bytes()).hexdigest()}\n"
          f"{len(files)} regular files; outer viewer HTML {'included' if 'live-view.html' in files else 'absent in this commit'}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Packaging failed: {exc}") from None
