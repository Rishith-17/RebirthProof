       IDENTIFICATION DIVISION.
       PROGRAM-ID. OVERDRFT.
      *****************************************************************
      * SYNTHETIC OVERDRAFT FEE PROGRAM (REBIRTHPROOF HELD-OUT SET 2) *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (17 CHARS)            *
      *   COL 1     ACCOUNT TYPE   R=RETAIL B=BUSINESS                *
      *   COL 2-9   BALANCE        9(6)V99 (IMPLIED DECIMAL)          *
      *   COL 10-17 DEBIT          9(6)V99 (IMPLIED DECIMAL)          *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-TYPE           PIC X(1).
             88 TYPE-RETAIL    VALUE "R".
             88 TYPE-BUS       VALUE "B".
          05 IN-BALANCE        PIC 9(6)V99.
          05 IN-DEBIT          PIC 9(6)V99.
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-OD-FLAG           PIC X(1)     VALUE "N".
       01 WS-SHORT             PIC 9(6)V99  VALUE ZERO.
       01 WS-NEW-BAL           PIC 9(6)V99  VALUE ZERO.
       01 WS-FEE               PIC 9(3)V99  VALUE ZERO.
       01 WS-OUT-AMT           PIC Z(6)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF NOT TYPE-RETAIL AND NOT TYPE-BUS
               MOVE "BAD-ACCOUNT-TYPE" TO WS-REJECT-REASON
           ELSE
               IF IN-BALANCE IS NOT NUMERIC
                   MOVE "BALANCE-NOT-NUMERIC" TO WS-REJECT-REASON
               ELSE
                   IF IN-DEBIT IS NOT NUMERIC
                       MOVE "DEBIT-NOT-NUMERIC" TO WS-REJECT-REASON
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
           IF IN-DEBIT > IN-BALANCE
               MOVE "Y" TO WS-OD-FLAG
               COMPUTE WS-SHORT = IN-DEBIT - IN-BALANCE
               IF TYPE-BUS
                   MOVE 50.00 TO WS-FEE
               ELSE
                   MOVE 35.00 TO WS-FEE
               END-IF
           ELSE
               COMPUTE WS-NEW-BAL = IN-BALANCE - IN-DEBIT
           END-IF.
       REPORT-PARA.
           DISPLAY "STATUS=OK"
           DISPLAY "OVERDRAWN=" WS-OD-FLAG
           MOVE WS-SHORT TO WS-OUT-AMT
           DISPLAY "SHORTFALL=" WS-OUT-AMT
           MOVE WS-NEW-BAL TO WS-OUT-AMT
           DISPLAY "NEW-BALANCE=" WS-OUT-AMT
           MOVE WS-FEE TO WS-OUT-AMT
           DISPLAY "FEE=" WS-OUT-AMT.
