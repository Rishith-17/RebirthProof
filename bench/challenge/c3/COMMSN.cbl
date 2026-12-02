       IDENTIFICATION DIVISION.
       PROGRAM-ID. COMMSN.
      *****************************************************************
      * SYNTHETIC SALES COMMISSION PROGRAM (REBIRTHPROOF CHALLENGE).  *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (10 CHARS)            *
      *   COL 1-8   SALE AMOUNT    9(6)V99  (IMPLIED DECIMAL)         *
      *   COL 9     REGION         N=NORTH S=SOUTH                    *
      *   COL 10    NEW CUSTOMER   Y/N                                *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-AMOUNT         PIC 9(6)V99.
          05 IN-REGION         PIC X(1).
             88 REGION-NORTH   VALUE "N".
             88 REGION-SOUTH   VALUE "S".
          05 IN-NEW-CUST       PIC X(1).
             88 NEW-CUST-YES   VALUE "Y".
             88 NEW-CUST-NO    VALUE "N".
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-BASE-COMM         PIC 9(6)V99  VALUE ZERO.
       01 WS-REGION-BONUS      PIC 9(6)V99  VALUE ZERO.
       01 WS-NEW-BONUS         PIC 9(3)V99  VALUE ZERO.
       01 WS-TOTAL-COMM        PIC 9(7)V99  VALUE ZERO.
       01 WS-OUT-AMT           PIC Z(6)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF IN-AMOUNT IS NOT NUMERIC
               MOVE "AMOUNT-NOT-NUMERIC" TO WS-REJECT-REASON
           ELSE
               IF NOT REGION-NORTH AND NOT REGION-SOUTH
                   MOVE "BAD-REGION" TO WS-REJECT-REASON
               ELSE
                   IF NOT NEW-CUST-YES AND NOT NEW-CUST-NO
                       MOVE "BAD-NEW-CUST-FLAG" TO WS-REJECT-REASON
                   END-IF
               END-IF
           END-IF
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM COMMISSION-PARA
           PERFORM REPORT-PARA
           STOP RUN.

       COMMISSION-PARA.
           COMPUTE WS-BASE-COMM ROUNDED = IN-AMOUNT * 0.05
           IF REGION-SOUTH AND IN-AMOUNT >= 10000
               COMPUTE WS-REGION-BONUS ROUNDED = IN-AMOUNT * 0.01
           END-IF
           IF NEW-CUST-YES
               MOVE 25.00 TO WS-NEW-BONUS
           END-IF
           COMPUTE WS-TOTAL-COMM =
               WS-BASE-COMM + WS-REGION-BONUS + WS-NEW-BONUS.

       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-BASE-COMM TO WS-OUT-AMT
           DISPLAY "BASE-COMMISSION=" WS-OUT-AMT
           MOVE WS-REGION-BONUS TO WS-OUT-AMT
           DISPLAY "REGION-BONUS=" WS-OUT-AMT
           MOVE WS-NEW-BONUS TO WS-OUT-AMT
           DISPLAY "NEW-CUSTOMER-BONUS=" WS-OUT-AMT
           MOVE WS-TOTAL-COMM TO WS-OUT-AMT
           DISPLAY "COMMISSION=" WS-OUT-AMT.
