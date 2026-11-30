# Phase 1 design

```
frontend (React/Vite/Tailwind) --HTTP--> backend/app/main.py (FastAPI)
  service.py  -> uploads.py (validation) -> data/projects/<id>/src
              -> autopsy.py -> cobol/lexer.py + cobol/parser.py (AST, locations)
              -> rules.py (Business DNA)          -> sqlite (rules, reviews)
              -> cobol/translator.py + runtime.py (deterministic Python + mapping) -> artifacts
              -> twin.py (layout, cases, compare, headline)
              -> sandbox.py --docker run (locked down)--> worker/driver.py (cobc | python3) per case
              -> ai.py (optional Bedrock via Strands/boto3, cache table)
```

- AST nodes are plain dicts with `loc: [start, end]`; data items carry offsets/lengths for record layouts.
- Generated Python embeds the runtime (`Alnum`, `Num`, `Edited`, `Group`) so downloads are self-contained.
- Test-case generation: per input field from ACCEPT layouts. Numeric: 0, 1 unit, max, each literal L in conditions
  as L-1u, L, L+1u, plus 1/10/100/1000. Categorical: 88-level/literal values plus one invalid value.
  Cases = one-factor invalid inputs + full boundary product (seeded sample if over budget) + seeded random.
  Case set hash is recorded for reproducibility.
- Counterexample ranking: fewest non-zero outputs, fewest optional calculation switches (condition-names gating
  calculation rules) enabled, sits on a boundary, closest magnitude to that boundary, first-declared category value.
- Worker batch: one container per program per run; driver compiles once and runs every case with rlimits.
