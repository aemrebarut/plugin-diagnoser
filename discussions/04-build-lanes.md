# Plugin tester build lanes

The first customer is Tasting Loops. The creator asks the tester to operate a chat and its real plugin panel. The assistant inside the test chat responds, uses the customer's plugin tools, and receives panel follow-ups. The tester acts as the customer in the browser.

| Owner | Files | Contract and acceptance |
|---|---|---|
| Browser host | host/ | Own the loopback HTTP app, chat page, run registry, ordered event timeline, and sandboxed widget bridge. Create a run with POST /runs and JSON {"scenario":"tasting-loops","request":"…"}; return runId and url. GET /runs/{id} is the browser page. GET /runs/{id}/events returns a JSON array. The owner loads a locally configured scenario file. |
| Mock UI | host/static/mock.css, design/ | Own typography, chat and panel layout, responsive states and visible test feedback. Host owns DOM and bridge behavior. Review narrow and wide renders. |
| Conversation | conversation/ | Expose async respond(history, tools, call_tool, emit) from conversation/agent.py. history is a list of role/content chat messages; tools is a list of MCP descriptor dicts; await call_tool(name, arguments) returns a JSON-compatible MCP result dict; await emit(kind, data) appends a diagnostic event. Return the assistant's final text. The host handles any widget metadata in tool results. |
| Onboarding | onboarding/, skills/, examples/ | Expose onboarding/target.py with Target.from_file(path); async tools(), call(name, arguments), read(uri) returning respectively descriptor dict list, MCP result dict, HTML string. Keep connection.url, connection.bearerEnv, and open.name/arguments in the local scenario JSON. Deliver a runnable isolated Tasting Loops endpoint and a skill. |
| Tester | tester/ | Outer MCP tester plugin accepts a journey, creates a run via the host and returns a watch link, drive instructions and results. Scope the viewer and Playwright evidence to the same run; record which driver acted. |
| Browser control reviewer | acceptance/control/ | Start the 15-minute proof immediately with tester. Actual GPT Computer Use types a nonce in a test page. An independent Playwright observer and viewer agree on run and text. Label every unproven hop, including the outer plugin call. |
| Host contract reviewer | acceptance/host/ | Verify iframe initialization, panel-to-chat routing, tool invocation and visible outcome. Include one failure case that cannot pass on acknowledgment alone. |

Each lane uses its own Git worktree and commits there. Reviewers own acceptance probes and report major issues directly to the responsible lane. The coordinator integrates small verified commits. Keep secrets out of browser payloads, screenshots, reports, and git. Use disposable target sessions. Test setup belongs to onboarding; reviewers may use small isolated fixtures. Existing prototype files are available as read-only source material. The initial integration is local; remote reachability and watch links must be verified from the actual driver context.

**First checkpoint:** distinguish actual computer control from a Playwright-only run, and distinguish a native outer plugin request from an MCP client request. Then integrate one naming journey. Finish by running a healthy journey and a deliberately broken journey against the combined build.
