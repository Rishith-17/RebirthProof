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

Demo: click **Load demo**, or upload a ZIP of `samples/wholesale`. Then open **Digital Twin**, pick the candidate `faulty_migration_whlbill.py` and click **Run differential**.

See [PROJECT_STATUS.md](PROJECT_STATUS.md) and [docs/COBOL_SUBSET.md](docs/COBOL_SUBSET.md).
