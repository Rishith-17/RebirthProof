# Enterprise intelligence (Phase 3)

Every feature below uses existing parser artifacts and stored evidence. Each records source hashes, and generated artifacts are regenerated when their source or evidence changes.

## 1. Dependency intelligence (`app/depgraph.py`, `GET /graph`, `GET /graph/impact`)
- **Graph:** a NetworkX multigraph built from the parser AST.
  - Nodes are paragraphs, data items, condition-names, rules and output keys.
  - Edges: `PERFORMS`, `FALLS_THROUGH`, `READS`, `WRITES`, `FLOWS_TO` (assignment data flow), `CONTROLS` (a guarding decision), `CONTAINS`, `CONDITION_OF`, `DEFINED_IN`, `GOVERNS` and `DISPLAYS`.
- **External modules:** CALL, COPY and file I/O are rejected by the subset parser, so no cross-module edges are ever inferred.
- **Change impact:** reachability over the data-flow edges, so it may over-approximate. Edited display buffers (such as `WS-OUT-AMT`, which is reused for every amount) are resolved to the field last moved into them. Without that, every amount would appear to affect every output.
- **Migration order:** the condensation of the PERFORM graph, callees first.
- **UI:** a React Flow map with node filters. Clicking a node shows its source lines and highlights downstream (red) and upstream (blue) nodes.

## 2. Ask Your Legacy (`app/ask.py`, `POST /ask`)
- **Index:** a SQLite FTS5 (bm25) index of paragraphs, records, header comments, rules, candidate files and stored evidence (runs, symbolic checks, policy, mutation, repairs, approvals). It is rebuilt only when a source hash or evidence count changes. Secrets are redacted before indexing.
- **Citations:** each source citation is a file, a line range and the sha256 of the snippet. It is re-validated on every answer; if the source lines change, the citation becomes invalid as stale. Evidence citations are checked against their table and ID.
- **Deterministic mode:** this is the default and needs no AI. It returns ranked, validated excerpts and is labelled "no AI".
- **Bedrock mode:**
  - At most 12,000 characters of retrieved evidence are sent, wrapped as `<evidence>` and explicitly described as untrusted data.
  - The answer must use structured output, and every citation must be a chunk that was actually retrieved, or the answer is rejected.
  - Retries are bounded and responses are cached by prompt hash, model and prompt version.

## 3. Knowledge Resurrection (`app/knowledge.py`, `GET /docs?kind=`)
- **Documents:** `business-rules`, `architecture` (with a Mermaid diagram), `technical`, `onboarding` and `io-contract` (JSON schema derived from the DATA DIVISION and DISPLAY statements).
- **Unresolved section:** every document ends with unresolved and unsupported behaviour (mismatching runs, UNSUPPORTED symbolic results, unreachable outcomes, policy violations and engine limits).
- **Freshness:** each document is stored with the source sha256, generator version and evidence-state hash. `GET /artifacts/{id}/freshness` reports staleness, and generation regenerates stale documents.

## 4. Modernization Planner (`app/planner.py`, `POST /plan`)
- **Actions:** `replace`, `repair`, `review`, `retire` (paragraph-level dead code), or `keep` (never chosen automatically).
- **Evidence used:** Autopsy support status, current differential/hunt runs, symbolic status, confirmed security findings, policy classifications, rule criticality, dependency order and the deterministic target recommendation.
- **Output:** the planner lists missing evidence and its assumptions. It produces no cost, effort or savings estimates.

## 5. Security Autopsy (`app/security.py`, `POST /security`)
- **Checks:** deterministic patterns for hard-coded credentials (AWS key format, private-key blocks, tokens, secret-named literals including COBOL `PIC … VALUE`) and unsafe code. Python checks cover eval/exec, shell=True, os.system, pickle, yaml.load and weak hashes. Java checks cover Runtime.exec/ProcessBuilder, ObjectInputStream and MD5/SHA-1.
- **Classification:** findings are `confirmed` (precise pattern) or `suggestion` (needs review).
- **External tools:** Bandit runs if it is installed. Semgrep is reported as not installed, or as not run when no offline ruleset is configured. Neither is installed on this machine.
- **Redaction:** `security.redact` is applied to report snippets, the Ask index, AI prompts and agent tool outputs.
- **Limits:** no CVE, dependency or data-flow vulnerability coverage is claimed.

## 6. API Resurrection (`app/apigen.py`)
- **Endpoints:** `GET /apis/{fid}/contract`, `GET /apis/{fid}/openapi.json` (OpenAPI 3.1), `POST /apis/{fid}/invoke?engine=cobol|python|java` and `POST /apis/{fid}/compare`.
- **Validation:** requests are checked against the generated schema. Unknown fields, wrong types, values outside the PICTURE and invalid enums are rejected with 422.
- **Execution:** the record is encoded with the Digital Twin encoder and run only through `sandbox.run_batch` or the target adapters. No endpoint accepts code or commands.

## 7. Modern UI Generator
- **In-app form:** built from the request schema, with client-side pattern checks. It shows a legacy (GnuCOBOL) result next to the Python and Java results.
- **Download:** `GET /apis/{fid}/ui` produces a downloadable standalone HTML form that calls the invoke endpoint. Results are rendered with `textContent`, and the page computes nothing itself.

## 8. Adaptive Test Intelligence (`app/adaptive.py`, `POST /adaptive`)
For each surviving mutant, up to a bounded count:
1. **Boundary probe:** inputs at c−1u, c and c+1u for each numeric constant on the mutated line, plus inputs whose product with another numeric field equals that constant. They are run against real GnuCOBOL and the mutant.
2. **Symbolic search:** if the probe finds nothing, a bounded Z3 comparison of the original COBOL with the mutant source.

**Classifications:**

| Class | Meaning |
|---|---|
| `detected-by-new-test` | an input that tells the mutant apart was found and confirmed by execution |
| `equivalent-within-model` | Z3 found no input within the declared domain that tells the mutant apart |
| `unresolved` | neither of the above |

An input that tells a mutant apart is added to the project's regression cases only when the unmutated candidate matches GnuCOBOL on it. Mutation testing then includes those cases. The original mutation counts are never rewritten.

## 9. Jobs and demo modes (`app/jobs.py`)
- **Jobs:** `POST /jobs` with kind `quick` or `full`, plus `GET /jobs/{id}` and `POST /jobs/{id}/cancel`. Progress and steps are persisted in SQLite, and concurrency is bounded (`RP_MAX_CONCURRENT_JOBS`, default 2).
- **Time budgets:** 300 s for quick jobs and 3600 s for full jobs.
- **Cancellation:** cancelling sets a flag and runs `docker rm -f` on the job's registered worker containers. A job checks the flag before every container start, and the worker call is polled, so a container created during a race is removed too.
- **Quick Investigation:** a seeded sample of the boundary and invalid set, plus the dependency graph, security scan and rule coverage. Its verdict is `SAMPLED-NO-MISMATCH (not complete verification)`.
- **Full Verification:** hunt, Z3, 30-mutant mutation testing, adaptive investigation, security scan, rule coverage and a passport. A hunt is reused when the candidate hash and configuration hash are unchanged, and the symbolic and mutation caches apply.

## 10. AI integration (`app/agent.py`, `app/ai.py`)
- **Tool workflow:** a single model calls the deterministic services as tools: `search_evidence`, `dependency_impact`, `modernization_plan` and `business_rules`.
  - At most 4 tool calls are allowed, and each tool output is capped at 4,000 characters (redacted).
  - The final answer must cite only IDs returned by the tools.
  - Results are cached.
- **Without Bedrock:** the same tools run in a fixed sequence, labelled deterministic.
- **Status and smoke test:** `GET /api/ai/status` reports the model, credentials and whether Strands is installed truthfully. `POST /api/ai/smoke` makes one bounded live call, only when a model is configured.

## Worker isolation changes
- **Uploaded Java:** arbitrary uploaded Java, and unapproved repairs derived from it, run in a **new JVM process per case** (`jvm_mode=per-case`). Runs are split across up to 4 concurrent containers, each with the standard isolation flags. Startup uses `-Xint` plus a read-only class-data-sharing archive built into the image.
- **Trusted Java:** generated candidates and approved repairs keep the faster shared JVM, with a fresh class loader per case.
- **Test-runner lock:** the change-aware test runner now uses a lock file. Overlapping hook runs had piled up dozens of worker containers.
