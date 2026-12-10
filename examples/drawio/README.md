# draw.io refund approval demo

Ask for a refund workflow, then ask to insert an approval step. Both targets return an editable four-node diagram on the second turn. The upstream widget displays the new step. A deliberately modified widget keeps showing the original three nodes. The modification lives only in the broken checkout. [Upstream Apache-2.0 license](https://github.com/jgraph/drawio-mcp/blob/a180a6306781f224fd7108e0c634b9a9d698202b/LICENSE) · [Exact widget patch](stale-diagram.patch)

| Scenario | Chat host on this Mac | Target |
| --- | --- | --- |
| `drawio` | `http://127.0.0.1:54128` | `http://127.0.0.1:54130/mcp` |
| `drawio-broken` | `http://127.0.0.1:54129` | `http://127.0.0.1:54131/mcp` |

## Run a fresh pair

From the integrated repository root, use Git, npm and Node (tested on 26.7.0), and the project's [Python host environment](../../host/README.md). The local draw.io tool needs no service account, bearer, or API key. Use a previously signed-in Codex CLI for responding chat. Only public sample data is used. The default viewer downloads draw.io assets. On a machine already serving this pair, use the existing origins above.

Prepare two checkouts of `jgraph/drawio-mcp@a180a6306781f224fd7108e0c634b9a9d698202b` under a new directory. The script installs each checkout's locked dependencies and patches only the browser widget in the broken copy.

```sh
examples/drawio/prepare.sh ./drawio-demo-work
```

Run each of the following in its own terminal, starting from the repository root.

```sh
(cd drawio-demo-work/healthy/mcp-app-server && LISTEN=127.0.0.1 PORT=54130 node src/index.js)
(cd drawio-demo-work/broken/mcp-app-server && LISTEN=127.0.0.1 PORT=54131 node src/index.js)
.venv/bin/python -m host --port 54128 --scenario examples/drawio/drawio.scenario.json
.venv/bin/python -m host --port 54129 --scenario examples/drawio/drawio-broken.scenario.json
```

Create a fresh chat and open its returned `url`. For the broken case substitute port 54129 and scenario `drawio-broken`.

```sh
curl -fsS --json '{"scenario":"drawio","request":"Review our refund workflow"}' http://127.0.0.1:54128/runs
```

1. Send **“Show our refund process as an inline draw.io flowchart: Request → Review → Refund. Use create_diagram with Mermaid flowchart LR. Open the actual interactive diagram.”** Wait until all three labels are visible in the widget.
2. In the same browser tab send **“Revise that same refund flowchart. Insert a step labeled Approve between Review and Refund, keeping the other three labels. Show the revised diagram inline.”** Keep the widget mounted. A reload can create a different playback sequence.
3. In the run's `/events`, identify the *second* assistant `create_diagram` call and its matching successful `tool.result` by `callSeq`. Parse `data.result.content[0].text` as JSON and read `xml`. After widget delivery, inspect the drawn labels inside `iframe[data-testid="widget"]` → `#diagram-container`. A chat response or tool receipt alone cannot establish the visible result.

## What was verified

The two live targets received identical recorded Mermaid tool inputs, replayed through disposable browser hosts without another model call. Both returned the same revised XML, including Approve, SHA-256 `3cc440a009f0896f552693ae10595ecb962fae31a34b2e6f798acf75a47a331d`. The process-specific build timestamps differed. Chrome saw four nodes in the healthy panel and three in the broken panel after its second widget notification. The patch ignores subsequent tool inputs and results after the first successful result in that iframe. Model-generated arguments in independent runs may vary. [Returned diagram XML](evidence/revised.drawio) · [Healthy Chrome capture](evidence/revised.png) · [Broken Chrome capture](evidence/stale.png) · [Two-turn Codex run and source research](../../discussions/13-real-plugin-demo.md)
