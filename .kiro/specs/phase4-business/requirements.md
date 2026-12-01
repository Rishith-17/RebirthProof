# Phase 4: business intelligence and migration management

1. CSV and SQLite migration SHALL inspect, map and convert data, validate primary keys, reject invalid records with reasons, write transactionally with rollback, preserve originals, and reconcile record by record with exact money totals. Uploaded SQLite SHALL be treated as untrusted.
2. The inventory COBOL program SHALL stay within the subset. Python and Java SHALL be verified against GnuCOBOL. State SHALL be supplied by a documented external adapter, and the faulty reorder rule SHALL be detected.
3. The Time Machine SHALL replay datasets in chronological order, persist hashes and evidence, report transaction-level and cumulative differences and trends, have no external side effects, and reuse results only while they are fresh.
4. The impact simulator SHALL report observed Decimal totals, label projections as hypothetical, require explicit rate assumptions, and SHALL NOT use test-case failure rates as customer rates.
5. The policy manager SHALL version policies, allow only business owners to approve, keep earlier evidence, and never label approved changes as migration defects.
6. Release gates SHALL block on missing, stale, failed or unresolved evidence. Waivers SHALL be documented and allowed only for configured waivable gates. Approvals SHALL be labelled as local demo mode.
7. History SHALL be immutable and audited. Rollback SHALL restore the artifact and its configuration and revalidate evidence.
8. The passport SHALL include the Phase 4 evidence and never present waived checks as verified.
