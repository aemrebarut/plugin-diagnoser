# Plugin Journey Tester

Ask the tester to try a customer journey against an existing plugin. It opens a disposable browser with a responding assistant and the creator's real MCP widget. The result ties the customer's actions, tool receipts, screenshots and first missed check to one run ID.

**Start with the one-message demo.** The private quickstart starts the host, browser service and outer MCP server, walks through the Secure MCP Tunnel and two skill installs, and gives a prompt you can paste into ChatGPT. The handoff takes no target credentials and can run with Playwright. [Demo quickstart](tester/plugin-journey-tester/README.md)

**Build the local ZIP** from the repository root after merging the desired server and viewer commits:

```sh
python3 tester/package.py
unzip -l runs/packages/plugin-journey-tester.zip
```

The command uses committed `HEAD`, writes an ignored local ZIP, and prints its source revision, SHA-256 and viewer inclusion. It performs no install or upload. [Release notes](onboarding/release-notes.md)

**What to show next:** Tasting Loops is the first customer. A successful run displays three names, accepts one ranking and displays a different board in the same session. The saved healthy journey used Playwright; the separate API Computer Use receipt covers a one-message handoff. For a useful failure demonstration, the stale-widget receipt shows the server returned the next board while the old names remained visible. These are local receipts. Verify private ChatGPT invocation and the outer viewer in that conversation during the demo. [Healthy naming receipt](tester/evidence/naming.json) · [Stale-widget receipt](tester/evidence/stale-widget.json) · [API Computer Use receipt](tester/evidence/api-computer-use.json)

The project began while debugging the Tasting Loops ranking widget at the December 2026 Built for ChatGPT hackathon. [Product brief](discussions/03-what-we-need-to-build.md) · [Creator onboarding](tester/plugin-journey-tester/skills/creator-onboarding/SKILL.md) · [Computer Use setup and evidence](onboarding/computer-use.md)
