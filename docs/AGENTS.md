# Lazarus Intelligence: agent architecture

```mermaid
flowchart LR
  U["Objective (UI or API)"] --> J["Job (jobs.py: budget, cancel)"] --> C["Chief Investigator<br/>Strands Agent · Bedrock model"]
  C -->|consult_specialist| S["On-demand specialists<br/>scoped tools, same budget"]
  C & S --> T["Tool layer (lazarus.Investigation.tools)<br/>envelope · budgets · events"]
  T --> D["Deterministic services<br/>GnuCOBOL/Python/Java workers · differential · hunt · Z3 · mutation · adaptive · policy · security · repair · gates"]
  C & S -->|report_finding| E["Evidence Court (lazarus.court)<br/>deterministic classification"]
  E -->|deep mode| A["Independent Auditor challenge<br/>+ re-validation and re-execution"]
  T & E --> M[("SQLite memory<br/>lz_investigations · lz_events · lz_hypotheses · lz_findings")]
```

## Model

- **In use:** `deepseek.v3.2` (on-demand, `ap-south-1`, through the account's `default` profile).
- **Not available:** `global.zai.glm-5.3` was requested, and both its profile and its foundation model are ACTIVE. But `ConverseStream` returned `AccessDeniedException: zai.glm-5.3 is not available for this account`. See `docs/live/p0-global.zai.glm-5.3.json`.
- **Configuration:** set `RP_LAZARUS_MODEL_ID` and `RP_LAZARUS_REGION`; credentials come from the standard AWS chain.
- **Disabled when** no model is configured, and always in the public demo.

## Agents

| Agent | Scope (tools) | When it runs |
|---|---|---|
| Chief Investigator | all tools, including delegation, hypotheses, findings and clarification | every investigation |
| Legacy Detective | overview, source, rules, impact, layout | when the chief delegates |
| Business Intelligence | source, rules, policy, evidence, run_both | when the chief delegates |
| Modernization Architect | overview, rules, code generation, layout | when the chief delegates |
| Adversarial Verifier | layout, rules, source, run_both, differential, hunt, Z3, mutation, adaptive | when the chief delegates |
| Self-Healing Engineer | source, evidence, propose_repair, run_both | when the chief delegates |
| Security Investigator | security scan, source | when the chief delegates |
| Independent Auditor | evidence, source, rules, run_both, policy, layout | deep mode, for each consequential finding |

No sequence is hard-coded. Prompts describe how to investigate and the rules to follow. The model chooses every call; the recorded tool sequences are in `docs/live/`.

## Evidence Court classifications

| Classification | Requires |
|---|---|
| `execution-confirmed` | A cited, fresh run of the same program and candidate that shows a difference. Every stated observation must literally appear in it. Policy findings need a non-compliant policy-engine result; Z3 SAT needs an execution-confirmed counterexample. |
| `formally-established` | Z3 UNSAT for this exact candidate hash, reported with its scope and assumptions. |
| `source-supported` | Valid citations (rule id, lines inside the rule's span) but no execution. |
| `unsupported` | The parser actually rejected the program. |
| `stale` / `inconclusive` / `rejected` / `suspected` | Otherwise. |

Monetary differences are Decimal subtractions computed by the court, not by the model.

## Budgets

| | model calls | tool calls | tokens | expensive runs | repairs | specialists | seconds |
|---|---|---|---|---|---|---|---|
| quick | 50 | 60 | 450k | 4 | 1 | 2 | 1200 |
| deep | 90 | 140 | 2M | 10 | 2 | 6 | 2700 |
| challenge | 15 | 12 | 150k | 1 | 0 | 0 | 600 |

- A model call over budget is cancelled through Strands' `BeforeModelCallEvent.cancel`. Tools over budget return a BUDGET error.
- The main phase may use 75% of model calls, tool calls, tokens and time. The remaining 25% (`RESERVE`) is kept for the completion check and the blind-spot reviewer.
- After a budget is exhausted, up to 3 `report_finding` calls (`GRACE_FINDINGS`) still reach the Evidence Court, so evidence already obtained is not lost. Experiments stay refused.
- Context is bounded with a sliding window. The facts the model needs stay available through persisted memory and the `evidence` tool.

## Safety

- No shell, filesystem, Docker or credential tools. Tools validate that ids belong to the project.
- Secrets are redacted (`security.redact`) before source reaches the model.
- Source code, comments, policies and tool outputs are declared untrusted data.
- Agents can propose repairs but cannot accept them, change policies, waive gates, release or roll back. Those remain human actions in the existing workspaces, with their confirmations.

## API

| Method and path | Purpose |
|---|---|
| `GET /api/lazarus/status` | configuration and prices |
| `POST /api/projects/{id}/lazarus {objective, mode}` | start; creates a job |
| `GET /api/projects/{id}/lazarus[/{iid}]` | list, or one investigation's state and events |
| `POST …/{iid}/answer {answer}` | resume after a clarification |
| `POST …/{iid}/cancel` | cancel |
| `GET …/{iid}/dossier` | Markdown dossier |
