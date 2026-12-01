# Phase 4 tasks

- [x] 1. Synthetic dataset generator (billing, payroll, inventory, accounts, corrupted migrated copy)
- [x] 2. `datamig.py`: register, inspect, preview, execute, reconcile, export; untrusted SQLite guard _Req 1_
- [x] 3. INVCTL.cbl, faulty fixture, external state adapter _Req 2_
- [x] 4. `timemachine.py` and the replay job _Req 3_
- [x] 5. `impact.py` _Req 4_
- [x] 6. `policymgr.py`; `policy.run` uses the active approved version _Req 5_
- [x] 7. `guardian.py` (gates, waivers, approvals, releases, rollback), `history.py` (versions, audit chain), release candidates _Req 6, 7_
- [x] 8. Passport Phase 4 sections; Business UI tab with 7 panels; Inventory demo button _Req 8_

## Correctness properties (tests in `backend/tests/test_phase4.py`)
- **Exactness:** reconciled money totals equal an independent Decimal sum, a +0.01 corruption is found at its record, and decimals are never rounded silently.
- **Integrity:** a failed migration leaves no output, a modified original is refused, untrusted SQLite cannot run views, triggers, functions or writes, and versions and audit events are immutable (triggers), with edits detectable through the hash chain.
- **Replay:** replay discrepancies are exactly the qty=100 transactions, the net equals the sum of per-transaction deltas, results are cached only while fresh, and a replay goes stale on configuration change.
- **Impact honesty:** projections are absent without a volume, test-case rates are refused, user rates need an assumption, and exposure equals volume × rate × mean.
- **Policy:** only business owners approve, the previous version is superseded, an approved correction is classified as an approved intentional change, and earlier runs are preserved.
- **Gates:** missing or stale evidence blocks a release, mandatory gates can't be disabled or waived, a waiver needs a business owner and a reason and is never shown as verified, and rollback re-checks gates, revalidates stale evidence and restores the exact artifact.
