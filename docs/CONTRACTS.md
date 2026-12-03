# Business regression contracts

A contract turns business rules that a **human approved** in Business DNA into an executable regression suite.
- **Inputs:** source-derived inputs exercising those rules: boundary values of each numeric comparison, combinations of the flags the rule depends on, and numeric extremes.
- **Expected outputs:** the actual GnuCOBOL outputs recorded at export time.
- **Recorded with it:** the exact COBOL source hash, the approved rules with source lines and review notes, the assumptions, and an integrity hash.

What the generator will not do:
- Export unreviewed or rejected rules. Extracted rules are not approved policies.
- Export programs outside the supported COBOL subset (they are rejected with the parser error).
- Serve a stale contract: if the legacy source changed after export, the download returns 409 and `verify_contract.py --cobol` fails.

## Export

In the UI, open **Business DNA**, approve the rules that represent intended behaviour, then click **Export contract**. Optionally choose a candidate to check at export time.

From the API:

```
POST /api/projects/{id}/contracts {file_id, candidate?}
GET  /api/projects/{id}/contracts
GET  /api/projects/{id}/contracts/{artifact_id}/download
```

## Verify, independently of the server

| Command | Checks |
|---|---|
| `python scripts/verify_contract.py contract.json` | integrity |
| `python scripts/verify_contract.py contract.json --cobol WHLBILL.cbl` | stale check against the legacy source |
| `python scripts/verify_contract.py contract.json --legacy WHLBILL.cbl` | GnuCOBOL reproduces every expected output |
| `python scripts/verify_contract.py contract.json --candidate billing.py` | a Python or Java candidate, any origin, passes every case |

Candidates run only in the isolated Docker workers. Exit code 0 means every requested check passed. Passing means the candidate matches on the listed inputs only; it is not a correctness proof.

## Example CI (GitHub Actions)

```yaml
name: business-contracts
on: [push, pull_request]
jobs:
  contracts:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/checkout@v4
        with: { repository: <org>/rebirthproof, path: rebirthproof }
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -r rebirthproof/backend/requirements.txt
      - run: docker build -t rebirthproof-worker:1 rebirthproof/worker
      - run: python rebirthproof/scripts/verify_contract.py contracts/whlbill-contract-v1.json --cobol legacy/WHLBILL.cbl --candidate src/billing.py
```

## Measured (test suite, `backend/tests/test_contracts.py`)

The test approves rule BR-012 and exports the wholesale contract. Then:
- Generated Python passes every case, and GnuCOBOL reproduces every expected output.
- The seeded faulty migration fails, and the output reports the qty 100 inputs and the expected vs actual differences.
- A one-character change to the COBOL source is rejected as stale.
- Editing an expected output fails the integrity check.
