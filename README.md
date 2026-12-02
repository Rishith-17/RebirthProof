# RebirthProof

RebirthProof is a verification-first COBOL-to-Python modernization tool. It uploads legacy source, analyses it, extracts business rules and translates it deterministically. It then runs the original under GnuCOBOL and the Python candidate in isolated workers on identical inputs and compares the actual outputs.

Requirements: Python 3.12+, Node 20+, Docker (running).

```powershell
python -m pip install -r backend/requirements.txt
powershell -ExecutionPolicy Bypass -File run.ps1   # http://127.0.0.1:8000
python scripts/targeted_tests.py --full   # complete test suite
```

Targets: Python and Java (standalone, BigDecimal). C#, TypeScript, Go and Rust are planned. See [docs/TARGETS.md](docs/TARGETS.md).

Verification (Phase 2): bug hunting, bounded Z3 equivalence checks, self-healing repairs, ghost-rule detection, legacy policy investigation, mutation testing and Proof Passports. See [docs/VERIFICATION.md](docs/VERIFICATION.md). Try the **Verification** tab with the wholesale demo or the **Payroll demo**.

Enterprise intelligence (Phase 3): dependency map, Ask Your Legacy, generated docs, modernization planner, security autopsy, API playground, generated app, adaptive tests and background jobs. See [docs/ENTERPRISE.md](docs/ENTERPRISE.md) and the **Enterprise** tab.

Business intelligence (Phase 4): CSV/SQLite data migration with exact reconciliation, inventory demo, Time Machine replay, financial impact, policy manager, deployment gates, history and rollback. See [docs/BUSINESS.md](docs/BUSINESS.md) and the **Business** tab.

Product experience (Phase 5): a grouped sidebar (Overview, Understand, Modernize, Verify, Business, Release), Ctrl+K command palette, global search, dark and light themes, Command Center, Resurrection Studio, Verification Lab and a Proof Passport viewer. Screenshots are in [docs/screenshots](docs/screenshots).

Demo: click **Demo guide** in the top bar and follow the steps (load wholesale billing, choose Python or Java, execute the faulty migration, review the repair, open the passport). Every step runs for real; recorded evidence shows when it was recorded.

UI end-to-end tests (needs Docker workers; starts its own server on port 8017 with a temporary data directory):

```powershell
cd frontend; npx playwright install chromium; npm run test:e2e
```

See [PROJECT_STATUS.md](PROJECT_STATUS.md) and [docs/COBOL_SUBSET.md](docs/COBOL_SUBSET.md).
