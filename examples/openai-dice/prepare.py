"""Prepare two disposable builds from one pinned OpenAI checkout and dependency install."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
UPSTREAM = "https://github.com/openai/openai-apps-sdk-examples.git"
REVISION = "18cc38e78a968712c357bacdc3c79fead5bfc6b4"
WIDGET = "call-server-tool"
SERVER = "mcp_app_basics_node"


def run(cwd, *args):
    subprocess.run(args, cwd=cwd, check=True)


def bundle_html(assets, name):
    # The upstream server does not advertise asset origins. Package its own
    # generated JS and CSS into the HTML without widening the host's iframe CSP.
    html = (assets / f"{name}.html").read_text()

    def asset(url, suffix):
        filename = Path(urlsplit(url).path).name
        if not re.fullmatch(re.escape(name) + r"-[0-9a-f]+\." + suffix, filename):
            raise ValueError(f"Unexpected {name} bundle reference: {filename}")
        return (assets / filename).read_text()

    def script(match):
        js = re.sub(r"</script", lambda _: r"<\/script", asset(match[1], "js"), flags=re.I)
        return '<script type="module">' + js + '</script>'

    def style(match):
        return '<style>' + asset(match[1], "css") + '</style>'

    html, scripts = re.subn(r'<script type="module" src="([^"]+)"></script>', script, html)
    html, styles = re.subn(r'<link rel="stylesheet" href="([^"]+)">', style, html)
    if (scripts, styles) != (1, 1):
        raise ValueError(f"Unexpected upstream HTML layout for {name}")
    return html


def prepare(state):
    checkout = state / "upstream"
    run(state, "git", "init", "--quiet", str(checkout))
    run(checkout, "git", "fetch", "--quiet", "--depth=1", UPSTREAM, REVISION)
    run(checkout, "git", "checkout", "--quiet", "--detach", REVISION)
    run(checkout, "pnpm", "install", "--frozen-lockfile")
    run(checkout, "pnpm", "run", "build")

    # The real server eagerly reads all eleven of its widget HTML resources.
    server_src = checkout / SERVER
    names = re.findall(r'= readWidgetHtml\("([a-z-]+)"\);', (server_src / "src/server.ts").read_text())
    assert WIDGET in names
    for variant in ("openai-dice", "openai-dice-broken"):
        target = state / variant
        shutil.copytree(server_src, target / SERVER, ignore=shutil.ignore_patterns("node_modules"))
        (target / SERVER / "node_modules").symlink_to(server_src / "node_modules", target_is_directory=True)
        (target / "assets").mkdir()
        for name in names:
            (target / "assets" / f"{name}.html").write_text(bundle_html(checkout / "assets", name))

    # Separate source tree; share pinned dependencies. Only rebuild the changed widget.
    broken = state / "patched-source"
    run(checkout, "git", "worktree", "add", "--quiet", "--detach", str(broken), REVISION)
    (broken / "node_modules").symlink_to(checkout / "node_modules", target_is_directory=True)
    run(broken, "git", "apply", str(HERE / "wrong-die-label.patch"))
    run(broken, "pnpm", "exec", "tsx", "build-all.mts", "--target", WIDGET)
    (state / "openai-dice-broken/assets/call-server-tool.html").write_text(bundle_html(broken / "assets", WIDGET))
    (state / "build.json").write_text(json.dumps({"upstream": UPSTREAM, "revision": REVISION}) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path, help="new or empty directory outside the repository")
    state = parser.parse_args().state.resolve()
    state.mkdir(exist_ok=True, parents=True)
    if any(state.iterdir()):
        parser.error("choose an empty directory")
    prepare(state)
