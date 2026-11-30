# RebirthProof COBOL subset (translator v1.0.0)

Anything not listed here is rejected with `UnsupportedSyntax(line, col, message)`. Nothing is silently skipped.

## Source format
Fixed format only: columns 1-6 sequence, column 7 indicator (`*` or `/` comment), code in columns 8-72.
Rejected: tabs, continuation lines (`-`), debugging lines (`D`), compiler directives (`>>`), `COPY`, `REPLACE`.

## Divisions
- IDENTIFICATION: `PROGRAM-ID` required; other paragraphs ignored.
- ENVIRONMENT: allowed but `INPUT-OUTPUT`, `FILE-CONTROL`, `SELECT`, `SPECIAL-NAMES` rejected.
- DATA: `WORKING-STORAGE SECTION` only.
- PROCEDURE: named paragraphs only (no SECTIONs, no `USING`).

## Data items
| Supported | Notes |
|---|---|
| Levels 01, 77, 02-49 groups, 88 condition-names (`VALUE a b ...`) | groups laid out contiguously, offsets tracked |
| `PIC X(n)` / `A(n)` | alphanumeric |
| `PIC [S]9(i)[V9(s)]`, max 31 digits, `USAGE DISPLAY` | held as `Decimal`, never float |
| Numeric-edited `Z`, `9`, `,`, `.` (e.g. `Z(10)9.99`) | leading-zero suppression |
| `VALUE` literal / `SPACES` / `ZERO` on elementary items | |

Rejected: `REDEFINES`, `OCCURS`, `COMP*`/`BINARY`/`PACKED-DECIMAL`, `FILLER`, 66 levels, 88 `THRU`, `P` scaling,
`CR`/`DB`/`+`/`-`/`$`/`*`/`B` editing, group `VALUE`, `JUSTIFIED`, `SIGN`, `BLANK WHEN ZERO`.

## Statements
`MOVE`, `COMPUTE [ROUNDED]`, `ADD/SUBTRACT/MULTIPLY/DIVIDE` (in-place and `GIVING`, `ROUNDED`),
`IF/ELSE/END-IF`, `EVALUATE TRUE | identifier` with `WHEN`, stacked `WHEN`, `WHEN OTHER`,
`PERFORM para [n TIMES | UNTIL cond]`, inline `PERFORM [n TIMES | UNTIL cond] ... END-PERFORM`,
`DISPLAY ... [WITH NO ADVANCING]`, `ACCEPT group-or-PIC-X` (one stdin line), `STOP RUN`, `GOBACK`, `EXIT`, `CONTINUE`.

Conditions: relations (`= > < >= <=`, `NOT`, `EQUAL TO`, `GREATER THAN OR EQUAL TO`...), `AND`/`OR`/`NOT`,
parentheses, condition-names, class tests `NUMERIC`, `ALPHABETIC`, `POSITIVE`, `NEGATIVE`, `ZERO`.

Rejected: `GO TO`, `ALTER`, `CALL`, `STRING`, `INSPECT`, file I/O, `SET`, `INITIALIZE`, `SEARCH`, `ON SIZE ERROR`,
`PERFORM THRU/VARYING`, `DIVIDE REMAINDER`, intrinsic `FUNCTION`s, subscripts, reference modification,
qualification (`OF`/`IN`), abbreviated combined conditions (`A = 1 OR 2`), `ACCEPT FROM`, `ACCEPT` into numeric items,
alphanumeric-to-numeric `MOVE`, `DISPLAY`/alphanumeric use of signed or non-integer numeric fields.

## Semantics (Python `Decimal` and Java `BigDecimal` runtimes)
- `+`, `-` and `*` are exact. Python uses a 1000-digit context and Java uses plain `BigDecimal` arithmetic. GnuCOBOL's GMP intermediates are also exact.
- Division follows GnuCOBOL `cob_decimal_div`: the quotient is truncated at `max(sa - sb, 0) + 38` decimal places, where `sa` and `sb` are the operand scales. This was verified against cobc 3.1.2 on 258 cases in `test_semantics_gnucobol.py`. Phase 1's 40-significant-digit rule mismatched 170 of 206 experiment cases.
- An uninitialised numeric-edited item displays as `MOVE ZERO` (for example `Z(10)9.99` shows `          0.00`, and `ZZZ.ZZ` shows blanks). This was verified against GnuCOBOL.
- Stores truncate toward zero to the receiving scale, or round half-up with `ROUNDED`.
- High-order digits beyond the PICTURE are truncated (no `ON SIZE ERROR` in subset); unsigned fields store magnitude.
- Division by zero leaves receiving fields unchanged.
- Numeric fields that receive non-digit text (via group `ACCEPT`) fail `NUMERIC` tests; using them arithmetically
  raises a runtime data error (exit 1). The Digital Twin reports any divergence this causes versus GnuCOBOL.
- Alphanumeric comparisons pad the shorter operand with spaces (native ASCII collation).
- Paragraphs fall through in source order; `PERFORM` calls one paragraph.
