# Concrete B contract material

These files are generated from the current B code. A's pipeline and C's integrated worker now use the typed analysis boundary and `b-canonical-json-v1` identity; C implements the task/coverage ports. Technical use does not establish formal team acceptance of every proposed contract choice. The fixtures below remain synthetic; real approved-history answering is not connected.

Implementation baseline `8cde777`, reviewed 2026-10-29: payload contract `0.1`, B database schema `2`, C runtime schema `1`. The integrated entry point is `python -m task_runtime web`; standalone B creates no task/answer integrations. See [runtime operation](../runbooks/C_RUNTIME.md) for actual startup and retry/configuration limits.

| File | Use |
| --- | --- |
| `b-api.openapi.json` | Implemented HTTP operations/request fields; generic response envelopes are described in the integration guide |
| `b-adapters.schema.json` | `$defs` includes the full typed analysis, answer, task, attempts, coverage and mutation payloads; the outer wrapper groups schemas and is not a single HTTP payload |
| `analysis.synthetic.json` | Complete explicitly synthetic `AnalysisInput` using the proposed canonical keys; do not relabel as a real result |
| `analysis-key-vectors.synthetic.json` | Fixed input/configuration/key expectations: baseline, actual-model audit drift, prompt change and source change |

Regenerate from the repository root with `.venv/Scripts/python.exe -B -X utf8 scripts/export_b_contracts.py`. It does not start a server, use AI or access a source repository. The acceptance suite checks committed artifacts against code and recomputes every vector.

See [integration examples](../runbooks/B_INTEGRATION.md) and [A/C handoff](../planning/B_TO_AC_HANDOFF.md). No passwords, private source exports or provider credentials belong here. Runtime outputs, answers and handoff/generated contract summaries are not historical decision evidence and must remain outside fresh evidence ingestion by default.
