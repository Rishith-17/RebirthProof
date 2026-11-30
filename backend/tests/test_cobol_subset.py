"""Parser, translator and runtime behaviour, including explicit rejection of unsupported syntax."""
from decimal import ROUND_DOWN, Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app import sandbox
from app.cobol.lexer import UnsupportedSyntax
from app.cobol.parser import parse_program
from app.cobol.runtime import Edited, Num
from app.cobol.translator import translate
from app.twin import generate_cases
from conftest import COBOL_SRC


def prog(data: str, proc: str) -> str:
    head = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. T.", "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION."]
    body = ["       " + x for x in data.strip("\n").splitlines()]
    procs = ["       PROCEDURE DIVISION.", "       MAIN-PARA."] + ["           " + x for x in proc.strip("\n").splitlines()]
    return "\n".join(head + body + procs) + "\n"


def test_sample_structure_and_locations():
    p = parse_program(COBOL_SRC)
    assert p.program_id == "WHLBILL"
    rec = p.items["WS-ORDER-REC"]
    assert rec.length == 15 and [c.name for c in rec.children][1] == "IN-QTY"
    assert p.items["IN-UNIT-PRICE"].offset == 6 and p.items["IN-UNIT-PRICE"].scale == 2
    price = next(x for x in p.paragraphs if x["name"] == "PRICE-PARA")
    ev = price["body"][1]
    assert ev["k"] == "EVALUATE" and ev["loc"][0] == 85
    assert ev["whens"][2]["cond"] == {"k": "rel", "op": ">=", "l": {"k": "ref", "name": "IN-QTY", "line": 90, "col": 21},
                                      "r": {"k": "num", "v": "100"}}


@pytest.mark.parametrize("data,proc,needle,line", [
    ("01 A PIC 9(3).", "GO TO MAIN-PARA.", "GO statement", 8),
    ("01 A PIC 9(3).\n01 B REDEFINES A PIC X(3).", "STOP RUN.", "REDEFINES", 6),
    ("01 A PIC S9(5) COMP-3.", "STOP RUN.", "COMP-3", 5),
    ("01 T.\n   05 A PIC 9 OCCURS 3.", "STOP RUN.", "OCCURS", 6),
    ("01 A PIC 9(3).", "ADD 1 TO A ON SIZE ERROR DISPLAY \"X\".", "SIZE ERROR", 8),
    ("01 A PIC 9(3).", "ACCEPT A.", "ACCEPT into numeric", 8),
    ("01 A PIC S9(3).", "DISPLAY A.", "signed field", 8),
    ("01 A PIC X(3).", "MOVE A TO B.", "undefined data item B", 8),
    ("01 A PIC 9(3).", "PERFORM X-PARA.", "unknown paragraph", 8),
    ("01 A PIC X(3).", "COMPUTE A = 1.", "cannot receive a numeric", 8),
    ("01 A PIC 9(3).", "IF A = 1 OR 2 DISPLAY \"X\" END-IF.", "relational operator", 8),
    ("01 A PIC 9(3).", "COMPUTE A = FUNCTION MAX(1 2).", "FUNCTION", 8),
])
def test_unsupported_syntax_is_rejected_with_location(data, proc, needle, line):
    src = prog(data, proc)
    with pytest.raises(UnsupportedSyntax) as ei:
        translate(parse_program(src), src)
    assert needle in ei.value.message
    assert ei.value.line == line


def test_copy_is_rejected():
    src = prog("01 A PIC 9.", "STOP RUN.").replace("       01 A PIC 9.", "       COPY ABC.")
    with pytest.raises(UnsupportedSyntax):
        parse_program(src)


@settings(max_examples=200, deadline=None)
@given(st.text(alphabet=st.characters(min_codepoint=9, max_codepoint=126), max_size=400))
def test_parser_only_raises_unsupported_syntax(text):
    try:
        p = parse_program(text)
        translate(p, text)
    except UnsupportedSyntax:
        pass


def test_generated_python_runs_demo_case():
    # bundled trusted sample: worker if available, otherwise the trusted local fallback
    code = translate(parse_program(COBOL_SRC), COBOL_SRC)["code"]
    out = sandbox.run_batch("python", code, [{"id": "1", "stdin": "S001000010000NN\n"}], trusted=True)["cases"][0]["stdout"]
    assert "DISCOUNT-RATE=0.10" in out and "TOTAL=       9000.00" in out


@settings(max_examples=300, deadline=None)
@given(st.integers(1, 9), st.integers(0, 4), st.decimals(min_value=-10**12, max_value=10**12, places=6,
                                                         allow_nan=False, allow_infinity=False), st.booleans())
def test_num_truncation_matches_cobol_rules(ints, scale, v, signed):
    n = Num(ints, scale, signed)
    n.set(v)
    q = v.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_DOWN)
    mag = abs(q) % (Decimal(10) ** ints)
    expected = mag.copy_sign(q) if signed else mag
    assert n.get() == expected
    assert len(n.digits()) == ints + scale


@settings(max_examples=300, deadline=None)
@given(st.decimals(min_value=0, max_value=Decimal("99999999999.99"), places=2, allow_nan=False))
def test_edited_amount_matches_reference(v):
    e = Edited("ZZZZZZZZZZ9.99")
    e.set(v)
    assert e.display() == f"{v:.2f}".rjust(14)


def test_rounded_vs_truncated():
    a, b = Num(3, 2), Num(3, 2)
    a.set(Decimal("1.005"))
    b.set(Decimal("1.005"), rounded=True)
    assert (a.get(), b.get()) == (Decimal("1.00"), Decimal("1.01"))


def test_case_generation_is_reproducible_and_hits_boundaries():
    p = parse_program(COBOL_SRC)
    g1, g2 = generate_cases(p, seed=11, random_cases=30), generate_cases(p, seed=11, random_cases=30)
    assert g1["case_set_sha256"] == g2["case_set_sha256"]
    assert generate_cases(p, seed=12, random_cases=30)["case_set_sha256"] != g1["case_set_sha256"]
    qty = g1["domains"]["IN-QTY"]["values"]
    assert {"99", "100", "101", "499", "500", "501", "999", "1000", "1001", "50000", "50001"} <= set(qty)
    assert "100.00" in g1["domains"]["IN-UNIT-PRICE"]["values"]
    assert any(c["stdin"] == "S001000010000NN\n" for c in g1["cases"])
