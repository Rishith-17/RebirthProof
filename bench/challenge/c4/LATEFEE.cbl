       IDENTIFICATION DIVISION.
       PROGRAM-ID. LATEFEE.
      *****************************************************************
      * SYNTHETIC LATE PAYMENT FEE PROGRAM (REBIRTHPROOF CHALLENGE).  *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (10 CHARS)            *
      *   COL 1-3   DAYS LATE      9(3)                               *
      *   COL 4-10  INVOICE AMOUNT 9(5)V99  (IMPLIED DECIMAL)         *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-DAYS-LATE      PIC 9(3).
          05 IN-AMOUNT         PIC 9(5)V99.
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-FEE               PIC 9(5)V99  VALUE ZERO.
       01 WS-DUE               PIC 9(6)V99  VALUE ZERO.
       01 WS-OUT-AMT           PIC Z(6)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF IN-DAYS-LATE IS NOT NUMERIC
               MOVE "DAYS-NOT-NUMERIC" TO WS-REJECT-REASON
           ELSE
               IF IN-AMOUNT IS NOT NUMERIC
                   MOVE "AMOUNT-NOT-NUMERIC" TO WS-REJECT-REASON
               ELSE
                   IF IN-AMOUNT = 0
                       MOVE "AMOUNT-ZERO" TO WS-REJECT-REASON
                   END-IF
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
           IF IN-DAYS-LATE > 5
               COMPUTE WS-FEE ROUNDED = IN-AMOUNT * 0.02
               IF WS-FEE > 50
                   MOVE 50.00 TO WS-FEE
               END-IF
           END-IF
           COMPUTE WS-DUE = IN-AMOUNT + WS-FEE.

       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-FEE TO WS-OUT-AMT
           DISPLAY "FEE=" WS-OUT-AMT
           MOVE WS-DUE TO WS-OUT-AMT
           DISPLAY "DUE=" WS-OUT-AMT.
