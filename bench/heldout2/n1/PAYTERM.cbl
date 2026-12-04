       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYTERM.
      *****************************************************************
      * SYNTHETIC PAYMENT TERMS PROGRAM (REBIRTHPROOF HELD-OUT SET 2) *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (12 CHARS)            *
      *   COL 1     TERMS          I=IMMEDIATE N=NET-30 E=EARLY-PAY   *
      *   COL 2-4   DAYS TO PAY    9(3)                               *
      *   COL 5-12  INVOICE AMOUNT 9(6)V99 (IMPLIED DECIMAL)          *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-TERMS          PIC X(1).
             88 TERMS-IMMED    VALUE "I".
             88 TERMS-NET      VALUE "N".
             88 TERMS-EARLY    VALUE "E".
          05 IN-DAYS           PIC 9(3).
          05 IN-AMOUNT         PIC 9(6)V99.
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-DISCOUNT          PIC 9(6)V99  VALUE ZERO.
       01 WS-LATE              PIC 9(6)V99  VALUE ZERO.
       01 WS-DUE               PIC 9(7)V99  VALUE ZERO.
       01 WS-OUT-AMT           PIC Z(6)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF NOT TERMS-IMMED AND NOT TERMS-NET AND NOT TERMS-EARLY
               MOVE "BAD-TERMS" TO WS-REJECT-REASON
           ELSE
               IF IN-DAYS IS NOT NUMERIC
                   MOVE "DAYS-NOT-NUMERIC" TO WS-REJECT-REASON
               ELSE
                   IF IN-AMOUNT IS NOT NUMERIC
                       MOVE "AMOUNT-NOT-NUMERIC" TO WS-REJECT-REASON
                   END-IF
               END-IF
           END-IF
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM TERMS-PARA
           PERFORM REPORT-PARA
           STOP RUN.
       TERMS-PARA.
           EVALUATE TRUE
               WHEN TERMS-EARLY AND IN-DAYS <= 10
                   COMPUTE WS-DISCOUNT ROUNDED = IN-AMOUNT * 0.02
               WHEN TERMS-NET AND IN-DAYS > 30
                   COMPUTE WS-LATE ROUNDED = IN-AMOUNT * 0.015
               WHEN OTHER
                   CONTINUE
           END-EVALUATE
           COMPUTE WS-DUE = IN-AMOUNT - WS-DISCOUNT + WS-LATE.
       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-DISCOUNT TO WS-OUT-AMT
           DISPLAY "DISCOUNT=" WS-OUT-AMT
           MOVE WS-LATE TO WS-OUT-AMT
           DISPLAY "LATE-CHARGE=" WS-OUT-AMT
           MOVE WS-DUE TO WS-OUT-AMT
           DISPLAY "DUE=" WS-OUT-AMT.
