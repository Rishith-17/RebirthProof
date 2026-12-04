# Demo script: Lazarus Intelligence (target 2:50)

Story: one objective, a hidden defect, independent confirmation, the Evidence Court, a verified repair, the Proof Passport.

- Live parts: entering the objective, the first plan and tool events (about 1–2 min), and the court badges as they appear.
- Recorded parts, labelled with their age in the UI: the completed investigation, and the deep run's auditor challenge (`docs/live/live-wholesale-deep-1`).

| Time | Screen | Narration |
|---|---|---|
| 0:00 | Entry, then load the **Shipping charges (synthetic challenge)** project (upload `bench/challenge/c1`) | "A COBOL shipping program and a migration written by someone else. We don't know if anything is wrong." |
| 0:12 | **Lazarus Intelligence**: default objective, **Investigate** | "One objective: find hidden risks, modernize, propose repairs, decide on release." |
| 0:25 | Activity: project_overview, risk_overview, read_source, a hypothesis, run_both | "A live model plans the work. It writes a hypothesis, then picks a real experiment: GnuCOBOL and the migration on the same input." |
| 0:55 | First mismatch, then a refined hypothesis and more targeted runs | "It found a difference at exactly 250 kg, and narrows it down with boundary probes. Nobody told it where to look." |
| 1:20 | Finding F2 `execution-confirmed`, with the court checks and the difference table | "The model proposes; a deterministic Evidence Court decides. Rule id, line numbers and observed values are checked against the stored executions, and the court computes the money difference itself." |
| 1:40 | Rejected finding F1 | "A finding with a bad citation was rejected. Model confidence is not proof." |
| 1:50 | Recorded deep billing run: Independent Auditor challenge (qty 99/100/101), then re-confirmed | "In deep mode an adversarial auditor tries to disprove each critical finding, and the court re-executes it." |
| 2:10 | Clarification card: the agent asked whether the discount applies at exactly 250 kg; resumed with the answer | "When the answer is a business decision, it stops and asks." |
| 2:20 | Proposed repair, then Verification Lab repair review | "It proposes a minimal repair, verified by execution and Z3. A human approves it." |
| 2:35 | Proof Passport | "The evidence is sealed and independently reproducible." |
| 2:45 | RebirthBench table (Phase 7.1) | "On 9 synthetic cases Lazarus made zero false defect claims, against 33 for reading source with the same model. It found 3 of 4 development defects and 1 of 3 held-out ones, where brute-force differential testing found 2. Small sample, measured, misses included." |
