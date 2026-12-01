# Supported target languages

| Target | Status | Generator | Numeric model | Execution worker |
|---|---|---|---|---|
| Python 3 | implemented | `app/cobol/translator.py` v1.1.0 (Phase 1 translator) | `decimal.Decimal` | `rebirthproof-worker:1` (one process per case) |
| Java 17 (standalone) | implemented | `app/targets/java_translator.py` v1.0.0 | `java.math.BigDecimal` | `rebirthproof-java-worker:1` (javac once, one warm JVM + trusted harness) |
| C#, TypeScript, Go, Rust | planned, not implemented | none | none | none |

Both implemented targets accept the full COBOL subset in [COBOL_SUBSET.md](COBOL_SUBSET.md), with one exception. Java rejects `**` unless the exponent is a non-negative integer literal, because `BigDecimal` has no general power function.

## Adapter interface (`app/targets/__init__.py`)
`TargetAdapter` has these members: `generate(prog, source)` returns code, a mapping `{cobol, target}`, a filename and an entry point. The others are `entry_for(code)`, `available()`, `compile(code)`, `execute(code, cases)` (always through `sandbox.run_batch`), `normalize_output(stdout)` and `capabilities()`. To add a target, implement the adapter, add a worker kind and image, and register the adapter in `REGISTRY`.

## Java output
- `public class <ProgramId>` in the default package, with one method per paragraph and one field per data item. Each statement keeps a `// COBOL Lnn` comment, and the embedded runtime sits at the end of the class.
- `public int run(BufferedReader, PrintStream, PrintStream)` is the extension point for later framework packaging (for example a service wrapper). `main` calls `run`.
- Uploaded Java candidates can expose `run(...)` or only `main`. The harness handles both. `System.exit` and timeouts end only that case: the driver restarts the JVM at the next case.

## Isolation
Every worker image runs with the same `docker run` flags (enforced by `test_java_worker_uses_same_isolation_contract`). Without Docker, Java never runs.

**JVM modes (Phase 3):**
- **Shared JVM:** generated candidates and approved repairs run in one warm JVM, with a fresh class loader per case.
- **Per-case JVM:** uploaded Java, and unapproved code derived from it, starts a new JVM process for every case. Runs are split across at most `RP_SHARD_CONTAINERS` (4) concurrent containers, each with identical flags.
- **Measured cost:** on this machine a per-case JVM costs about 380 ms with `-Xint` and the built-in class-data-sharing archive.

| Limit | Python and COBOL workers | Java worker |
|---|---|---|
| Per-case wall time | 2 s | 2 s |
| Per-case CPU time | 2 s | none (a JVM-wide CPU budget applies instead) |
| Per-case address space | 128 MB | none |
| Memory bound | per-process rlimit | `-Xmx256m` plus the container limit |
| Output cap | 64 KB | 64 KB |

## Recommendation
`POST /api/targets/recommend` adds up fixed rule scores. Team language: +3. Matching files already in the project: +2. Required platform: +3. Priority weights come from `app/targets/recommend.py`. Only targets whose worker is available can be recommended, and ties go to the earlier target in `REGISTRY`.
