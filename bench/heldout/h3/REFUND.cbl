       IDENTIFICATION DIVISION.
       PROGRAM-ID. REFUND.
      *****************************************************************
      * SYNTHETIC RETAIL REFUND PROGRAM (REBIRTHPROOF HELD-OUT SET).  *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (11 CHARS)            *
      *   COL 1-3   DAYS SINCE PURCHASE  9(3)                         *
      *   COL 4-10  PRICE PAID           9(5)V99 (IMPLIED DECIMAL)    *
      *   COL 11    ITEM CONDITION       N=NEW U=USED                 *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-DAYS           PIC 9(3).
          05 IN-PRICE          PIC 9(5)V99.
          05 IN-COND           PIC X(1).
             88 COND-NEW       VALUE "N".
             88 COND-USED      VALUE "U".
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-FEE               PIC 9(5)V99  VALUE ZERO.
       01 WS-REFUND            PIC 9(5)V99  VALUE ZERO.
       01 WS-OUT-AMT           PIC Z(4)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF IN-DAYS IS NOT NUMERIC
               MOVE "DAYS-NOT-NUMERIC" TO WS-REJECT-REASON
           ELSE
               IF IN-PRICE IS NOT NUMERIC
                   MOVE "PRICE-NOT-NUMERIC" TO WS-REJECT-REASON
               ELSE
                   IF NOT COND-NEW AND NOT COND-USED
                       MOVE "BAD-CONDITION" TO WS-REJECT-REASON
                   END-IF
               END-IF
           END-IF
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM REFUND-PARA
           PERFORM REPORT-PARA
           STOP RUN.

       REFUND-PARA.
           IF IN-DAYS > 30
               MOVE 0 TO WS-REFUND
           ELSE
               IF COND-USED
                   COMPUTE WS-FEE ROUNDED = IN-PRICE * 0.15
               END-IF
               COMPUTE WS-REFUND = IN-PRICE - WS-FEE
           END-IF.

       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-FEE TO WS-OUT-AMT
           DISPLAY "RESTOCK-FEE=" WS-OUT-AMT
           MOVE WS-REFUND TO WS-OUT-AMT
           DISPLAY "REFUND=" WS-OUT-AMT.
