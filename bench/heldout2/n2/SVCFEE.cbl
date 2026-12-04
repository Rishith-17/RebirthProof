       IDENTIFICATION DIVISION.
       PROGRAM-ID. SVCFEE.
      *****************************************************************
      * SYNTHETIC SERVICE CHARGE PROGRAM (REBIRTHPROOF HELD-OUT SET 2)*
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (9 CHARS)             *
      *   COL 1     SERVICE CLASS  S=STANDARD P=PREMIUM               *
      *   COL 2-9   AMOUNT         9(6)V99 (IMPLIED DECIMAL)          *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-CLASS          PIC X(1).
             88 CLASS-STD      VALUE "S".
             88 CLASS-PREM     VALUE "P".
          05 IN-AMOUNT         PIC 9(6)V99.
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-FEE               PIC 9(6)V99  VALUE ZERO.
       01 WS-TOTAL             PIC 9(7)V99  VALUE ZERO.
       01 WS-OUT-AMT           PIC Z(6)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF NOT CLASS-STD AND NOT CLASS-PREM
               MOVE "BAD-CLASS" TO WS-REJECT-REASON
           ELSE
               IF IN-AMOUNT IS NOT NUMERIC
                   MOVE "AMOUNT-NOT-NUMERIC" TO WS-REJECT-REASON
               END-IF
           END-IF
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM FEE-PARA
           PERFORM REPORT-PARA
           STOP RUN.
       FEE-PARA.
           IF CLASS-PREM
               COMPUTE WS-FEE ROUNDED = IN-AMOUNT * 0.075
           ELSE
               COMPUTE WS-FEE ROUNDED = IN-AMOUNT * 0.125
           END-IF
           COMPUTE WS-TOTAL = IN-AMOUNT + WS-FEE.
       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-FEE TO WS-OUT-AMT
           DISPLAY "FEE=" WS-OUT-AMT
           MOVE WS-TOTAL TO WS-OUT-AMT
           DISPLAY "TOTAL=" WS-OUT-AMT.
