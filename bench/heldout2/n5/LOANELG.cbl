       IDENTIFICATION DIVISION.
       PROGRAM-ID. LOANELG.
      *****************************************************************
      * SYNTHETIC LOAN ELIGIBILITY PROGRAM (REBIRTHPROOF HELD-OUT 2)  *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (10 CHARS)            *
      *   COL 1-3   CREDIT SCORE   9(3)                               *
      *   COL 4-9   ANNUAL INCOME  9(6) (WHOLE UNITS)                 *
      *   COL 10    COLLATERAL     Y=YES N=NO                         *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-SCORE          PIC 9(3).
          05 IN-INCOME         PIC 9(6).
          05 IN-COLL           PIC X(1).
             88 COLL-YES       VALUE "Y".
             88 COLL-NO        VALUE "N".
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-ELIG              PIC X(1)     VALUE "N".
       01 WS-DECISION          PIC X(8)     VALUE SPACES.
       01 WS-RATE              PIC 99V99    VALUE ZERO.
       01 WS-OUT-RATE          PIC Z9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF IN-SCORE IS NOT NUMERIC
               MOVE "SCORE-NOT-NUMERIC" TO WS-REJECT-REASON
           ELSE
               IF IN-INCOME IS NOT NUMERIC
                   MOVE "INCOME-NOT-NUMERIC" TO WS-REJECT-REASON
               ELSE
                   IF NOT COLL-YES AND NOT COLL-NO
                       MOVE "BAD-COLLATERAL-FLAG" TO WS-REJECT-REASON
                   END-IF
               END-IF
           END-IF
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM DECIDE-PARA
           PERFORM REPORT-PARA
           STOP RUN.
       DECIDE-PARA.
           IF IN-SCORE >= 700 AND IN-INCOME >= 30000
               MOVE "Y" TO WS-ELIG
           END-IF
           IF IN-SCORE >= 650 AND COLL-YES
               MOVE "Y" TO WS-ELIG
           END-IF
           IF WS-ELIG = "Y"
               MOVE "APPROVED" TO WS-DECISION
               IF IN-SCORE >= 750
                   MOVE 8.50 TO WS-RATE
               ELSE
                   MOVE 11.00 TO WS-RATE
               END-IF
           ELSE
               IF IN-SCORE >= 600
                   MOVE "REFERRED" TO WS-DECISION
               ELSE
                   MOVE "DECLINED" TO WS-DECISION
               END-IF
           END-IF.
       REPORT-PARA.
           DISPLAY "STATUS=OK"
           DISPLAY "DECISION=" WS-DECISION
           MOVE WS-RATE TO WS-OUT-RATE
           DISPLAY "RATE=" WS-OUT-RATE.
