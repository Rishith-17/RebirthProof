       IDENTIFICATION DIVISION.
       PROGRAM-ID. TAXBAND.
      *****************************************************************
      * SYNTHETIC INCOME TAX BAND PROGRAM (REBIRTHPROOF HELD-OUT SET).*
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (9 CHARS)             *
      *   COL 1-8   ANNUAL INCOME  9(6)V99  (IMPLIED DECIMAL)         *
      *   COL 9     RESIDENT FLAG  Y/N                                *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-INCOME         PIC 9(6)V99.
          05 IN-RESIDENT       PIC X(1).
             88 RESIDENT-YES   VALUE "Y".
             88 RESIDENT-NO    VALUE "N".
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-RATE              PIC 9V99     VALUE ZERO.
       01 WS-TAX               PIC 9(6)V99  VALUE ZERO.
       01 WS-LEVY              PIC 9(4)V99  VALUE ZERO.
       01 WS-DUE               PIC 9(7)V99  VALUE ZERO.
       01 WS-OUT-AMT           PIC Z(6)9.99.
       01 WS-OUT-RATE          PIC 9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF IN-INCOME IS NOT NUMERIC
               MOVE "INCOME-NOT-NUMERIC" TO WS-REJECT-REASON
           ELSE
               IF NOT RESIDENT-YES AND NOT RESIDENT-NO
                   MOVE "BAD-RESIDENT-FLAG" TO WS-REJECT-REASON
               END-IF
           END-IF
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM TAX-PARA
           PERFORM REPORT-PARA
           STOP RUN.

       TAX-PARA.
           EVALUATE TRUE
               WHEN IN-INCOME > 80000
                   MOVE 0.30 TO WS-RATE
               WHEN IN-INCOME > 40000
                   MOVE 0.20 TO WS-RATE
               WHEN IN-INCOME > 10000
                   MOVE 0.10 TO WS-RATE
               WHEN OTHER
                   MOVE 0 TO WS-RATE
           END-EVALUATE
           COMPUTE WS-TAX ROUNDED = IN-INCOME * WS-RATE
           IF RESIDENT-NO
               MOVE 150.00 TO WS-LEVY
           END-IF
           COMPUTE WS-DUE = WS-TAX + WS-LEVY.

       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-RATE TO WS-OUT-RATE
           DISPLAY "RATE=" WS-OUT-RATE
           MOVE WS-TAX TO WS-OUT-AMT
           DISPLAY "TAX=" WS-OUT-AMT
           MOVE WS-LEVY TO WS-OUT-AMT
           DISPLAY "LEVY=" WS-OUT-AMT
           MOVE WS-DUE TO WS-OUT-AMT
           DISPLAY "DUE=" WS-OUT-AMT.
