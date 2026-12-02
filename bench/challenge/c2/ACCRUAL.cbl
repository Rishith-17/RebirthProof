       IDENTIFICATION DIVISION.
       PROGRAM-ID. ACCRUAL.
      *****************************************************************
      * SYNTHETIC MONTHLY INTEREST ACCRUAL (REBIRTHPROOF CHALLENGE).  *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (10 CHARS)            *
      *   COL 1-9   BALANCE        9(7)V99  (IMPLIED DECIMAL)         *
      *   COL 10    ACCOUNT TYPE   S=SAVINGS P=PREMIUM                *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-BALANCE        PIC 9(7)V99.
          05 IN-ACCT-TYPE      PIC X(1).
             88 ACCT-SAVINGS   VALUE "S".
             88 ACCT-PREMIUM   VALUE "P".
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-RATE              PIC 9V9999   VALUE ZERO.
       01 WS-ANNUAL            PIC 9(7)V99  VALUE ZERO.
       01 WS-MONTHLY           PIC 9(7)V99  VALUE ZERO.
       01 WS-OUT-AMT           PIC Z(6)9.99.
       01 WS-OUT-RATE          PIC 9.9999.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF IN-BALANCE IS NOT NUMERIC
               MOVE "BALANCE-NOT-NUMERIC" TO WS-REJECT-REASON
           ELSE
               IF NOT ACCT-SAVINGS AND NOT ACCT-PREMIUM
                   MOVE "BAD-ACCOUNT-TYPE" TO WS-REJECT-REASON
               END-IF
           END-IF
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM ACCRUE-PARA
           PERFORM REPORT-PARA
           STOP RUN.

       ACCRUE-PARA.
           EVALUATE TRUE
               WHEN IN-BALANCE < 10000
                   MOVE 0.0150 TO WS-RATE
               WHEN IN-BALANCE < 50000
                   MOVE 0.0225 TO WS-RATE
               WHEN OTHER
                   MOVE 0.0300 TO WS-RATE
           END-EVALUATE
           IF ACCT-PREMIUM
               ADD 0.0050 TO WS-RATE
           END-IF
           COMPUTE WS-ANNUAL ROUNDED = IN-BALANCE * WS-RATE
           COMPUTE WS-MONTHLY ROUNDED = WS-ANNUAL / 12.

       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-RATE TO WS-OUT-RATE
           DISPLAY "RATE=" WS-OUT-RATE
           MOVE WS-ANNUAL TO WS-OUT-AMT
           DISPLAY "ANNUAL=" WS-OUT-AMT
           MOVE WS-MONTHLY TO WS-OUT-AMT
           DISPLAY "MONTHLY=" WS-OUT-AMT.
