"""Phase 1.5 semantic investigation: actual GnuCOBOL vs generated Python and Java.

1. Uninitialised numeric-edited fields (no VALUE, never moved): GnuCOBOL shows MOVE ZERO formatting.
2. Division with repeating decimals: GnuCOBOL truncates the quotient at max(sa - sb, 0) + 38 decimal places
   (cob_decimal_div). Phase 1's 40-significant-digit rule diverged; both runtimes now emulate GnuCOBOL.
"""
import random
from decimal import ROUND_DOWN, Decimal, localcontext

from app import targets
from app.cobol.parser import parse_program
from app import sandbox
from conftest import needs_docker, needs_java

INIT = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. INITE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 E1 PIC Z(10)9.99.
       01 E2 PIC ZZZ.ZZ.
       01 E3 PIC 9.99.
       01 E4 PIC ZZ,ZZ9.
       01 G.
          05 GE PIC ZZ9.99.
          05 GX PIC X(2).
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "[" E1 "][" E2 "][" E3 "][" E4 "][" G "]"
           STOP RUN.
"""
DIV = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. DIVT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 REC.
          05 A PIC 9(5)V99.
          05 B PIC 9(18).
          05 C PIC 9(3)V9.
       01 BIG PIC 9(31) VALUE 1000000000000000000000000000000.
       01 R1 PIC 9(11).9(18).
       01 R2 PIC 9(11).9(18).
       01 R3 PIC 9(5).9(4).
       01 R4 PIC 9(5).9(4).
       01 R5 PIC 9(5).99 VALUE SPACES.
       01 R6 PIC 9(9).9(9).
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT REC
           COMPUTE R1 = (A / B) * BIG
           COMPUTE R2 ROUNDED = (A / B) * BIG
           COMPUTE R3 = A / C
           COMPUTE R4 ROUNDED = A / C
           DIVIDE C INTO A GIVING R5 ROUNDED
           COMPUTE R6 = (A / C) * (A / C) / 7
           DISPLAY R1 " " R2 " " R3 " " R4 " [" R5 "] " R6
           STOP RUN.
"""


def _rec(a, b, c):
    return f"{a:07d}{b:018d}{c:04d}\n"


def _cases():
    rng = random.Random(20261130)
    fixed = [(1, 300000000000000000, 30), (100, 3, 3), (200, 7, 70), (1, 9999999999, 9999), (0, 7, 0),
             (1234567, 0, 0), (9999999, 1, 1), (1, 3, 3)]
    rnd = [(rng.randrange(10**7), rng.randrange(1, 10 ** rng.randrange(1, 18)), rng.randrange(1, 10**4)) for _ in range(250)]
    return [{"id": str(i), "stdin": _rec(*t)} for i, t in enumerate(fixed + rnd)]


def _outputs(src, cases):
    prog = parse_program(src)
    out = {"cobol": sandbox.run_batch("cobol", src, cases)}
    for t in ("python", "java"):
        a = targets.get(t)
        if a.available():
            out[t] = a.execute(a.generate(prog, src)["code"], cases)
    return {k: [(c["stdout"], c["exit_code"]) for c in v["cases"]] for k, v in out.items()}


@needs_docker
def test_uninitialised_edited_fields_match_gnucobol():
    outs = _outputs(INIT, [{"id": "0", "stdin": ""}])
    assert outs["cobol"][0][0] == "[          0.00][      ][0.00][     0][  0.00  ]\n"
    for t, o in outs.items():
        assert o == outs["cobol"], t


@needs_docker
def test_division_matches_gnucobol_for_all_targets():
    cases = _cases()
    outs = _outputs(DIV, cases)
    for t, o in outs.items():
        bad = [cases[i]["stdin"] for i, (x, y) in enumerate(zip(outs["cobol"], o)) if x != y]
        assert not bad, f"{t}: {len(bad)} mismatches, first {bad[:3]}"
    # division by zero leaves receiving fields unchanged (R5 keeps VALUE SPACES, R3 stays zero)
    assert "[        ]" in outs["cobol"][5][0] and " 00000.0000 " in outs["cobol"][5][0]


@needs_docker
def test_phase1_forty_digit_division_rule_would_have_diverged():
    """Evidence for the change: 1/3e17 * 1e30 under 40 significant digits differs from GnuCOBOL."""
    case = [{"id": "0", "stdin": _rec(1, 300000000000000000, 30)}]
    cobol_r1 = sandbox.run_batch("cobol", DIV, case)["cases"][0]["stdout"].split()[0]
    with localcontext() as ctx:
        ctx.prec = 40
        q = Decimal("0.01") / Decimal(300000000000000000)
    with localcontext() as ctx:
        ctx.prec = 100
        old = (q * Decimal(10) ** 30).quantize(Decimal(1).scaleb(-18), rounding=ROUND_DOWN)
    assert cobol_r1 == "33333333333.333333333300000000"
    assert f"{old:030.18f}" != cobol_r1


@needs_java
def test_java_worker_isolation_and_limits(monkeypatch):
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "should-not-leak")
    hostile = r'''
import java.io.*; import java.net.*; import java.util.*;
public class Hostile {
  public int run(BufferedReader in, PrintStream out, PrintStream err) throws Exception {
    String k = in.readLine();
    switch (k) {
      case "net": try { new Socket().connect(new InetSocketAddress("1.1.1.1", 53), 2000); out.println("NET-OPEN"); } catch (IOException e) { out.println("NET-BLOCKED"); } break;
      case "env": StringBuilder b = new StringBuilder(); for (String n : new TreeSet<>(System.getenv().keySet())) if (n.contains("AWS") || n.contains("KEY") || n.contains("TOKEN")) b.append(n); out.println("ENV=" + b); break;
      case "write": try { new FileWriter("/job/x").close(); out.println("WRITE-OK"); } catch (IOException e) { out.println("WRITE-BLOCKED"); } break;
      case "sock": out.println(new File("/var/run/docker.sock").exists() ? "SOCK-PRESENT" : "SOCK-ABSENT"); break;
      case "loop": while (true) { } 
      case "spam": for (int i = 0; i < 200000; i++) out.print("xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"); break;
      case "mem": long[][] h = new long[64][]; for (int i = 0; i < 64; i++) h[i] = new long[16 << 20]; out.println("MEM-OK " + h.length); break;
      case "exit": System.exit(3);
      default: out.println("OK");
    }
    return 0;
  }
}
'''
    keys = ["net", "env", "write", "sock", "loop", "after", "spam", "mem", "exit", "last"]
    res = {c["id"]: c for c in sandbox.run_batch("java", hostile, [{"id": k, "stdin": k + "\n"} for k in keys],
                                                main_class="Hostile")["cases"]}
    assert res["net"]["stdout"].strip() == "NET-BLOCKED"
    assert res["env"]["stdout"].strip() == "ENV="
    assert res["write"]["stdout"].strip() == "WRITE-BLOCKED"
    assert res["sock"]["stdout"].strip() == "SOCK-ABSENT"
    assert res["loop"]["timed_out"] and res["after"]["stdout"].strip() == "OK"  # JVM restarted after timeout
    assert res["spam"]["truncated"] and len(res["spam"]["stdout"]) == 64 * 1024
    assert "MEM-OK" not in res["mem"]["stdout"] and res["mem"]["exit_code"] != 0
    assert res["exit"]["exit_code"] == 3 and res["last"]["stdout"].strip() == "OK"  # System.exit contained
