       IDENTIFICATION DIVISION.
       PROGRAM-ID. WHLBILL.
      *****************************************************************
      * SYNTHETIC WHOLESALE BILLING PROGRAM (REBIRTHPROOF DEMO).      *
      * INPUT : ONE FIXED-WIDTH ORDER RECORD ON STDIN (15 CHARS)      *
      *   COL 1     CUSTOMER TYPE  S=STANDARD P=PREFERRED             *
      *   COL 2-6   QUANTITY       9(5)                               *
      *   COL 7-13  UNIT PRICE     9(5)V99  (IMPLIED DECIMAL)         *
      *   COL 14    TAX FLAG       Y/N                                *
      *   COL 15    FREIGHT FLAG   Y/N                                *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-ORDER-REC.
          05 IN-CUST-TYPE      PIC X(1).
             88 CUST-STANDARD  VALUE "S".
             88 CUST-PREFERRED VALUE "P".
          05 IN-QTY            PIC 9(5).
          05 IN-UNIT-PRICE     PIC 9(5)V99.
          05 IN-TAX-FLAG       PIC X(1).
             88 TAX-YES        VALUE "Y".
             88 TAX-NO         VALUE "N".
          05 IN-FREIGHT-FLAG   PIC X(1).
             88 FREIGHT-YES    VALUE "Y".
             88 FREIGHT-NO     VALUE "N".
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-GROSS             PIC 9(10)V99 VALUE ZERO.
       01 WS-DISC-RATE         PIC 9V99     VALUE ZERO.
       01 WS-DISC-AMT          PIC 9(10)V99 VALUE ZERO.
       01 WS-NET               PIC 9(10)V99 VALUE ZERO.
       01 WS-FREIGHT           PIC 9(5)V99  VALUE ZERO.
       01 WS-TAX               PIC 9(9)V99  VALUE ZERO.
       01 WS-TOTAL             PIC 9(11)V99 VALUE ZERO.
       01 WS-TAX-RATE          PIC 9V9999   VALUE 0.0825.
       01 WS-OUT-AMT           PIC Z(10)9.99.
       01 WS-OUT-RATE          PIC 9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-ORDER-REC
           PERFORM VALIDATE-PARA
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM PRICE-PARA
           PERFORM REPORT-PARA
           STOP RUN.

       VALIDATE-PARA.
           IF NOT CUST-STANDARD AND NOT CUST-PREFERRED
               MOVE "BAD-CUSTOMER-TYPE" TO WS-REJECT-REASON
           ELSE
               IF IN-QTY IS NOT NUMERIC
                   MOVE "QTY-NOT-NUMERIC" TO WS-REJECT-REASON
               ELSE
                   IF IN-QTY = 0 OR IN-QTY > 50000
                       MOVE "QTY-OUT-OF-RANGE" TO WS-REJECT-REASON
                   ELSE
                       IF IN-UNIT-PRICE IS NOT NUMERIC
                           MOVE "PRICE-NOT-NUMERIC" TO WS-REJECT-REASON
                       ELSE
                           IF IN-UNIT-PRICE = 0
                               MOVE "PRICE-ZERO" TO WS-REJECT-REASON
                           ELSE
                               IF NOT TAX-YES AND NOT TAX-NO
                                   MOVE "BAD-TAX-FLAG"
                                     TO WS-REJECT-REASON
                               ELSE
                                   IF NOT FREIGHT-YES AND NOT FREIGHT-NO
                                       MOVE "BAD-FREIGHT-FLAG"
                                         TO WS-REJECT-REASON
                                   END-IF
                               END-IF
                           END-IF
                       END-IF
                   END-IF
               END-IF
           END-IF.

       PRICE-PARA.
           COMPUTE WS-GROSS = IN-QTY * IN-UNIT-PRICE
      *    QUANTITY DISCOUNT TIERS
           EVALUATE TRUE
               WHEN IN-QTY >= 1000
                   MOVE 0.15 TO WS-DISC-RATE
               WHEN IN-QTY >= 500
                   MOVE 0.12 TO WS-DISC-RATE
               WHEN IN-QTY >= 100
                   MOVE 0.10 TO WS-DISC-RATE
               WHEN OTHER
                   MOVE 0 TO WS-DISC-RATE
           END-EVALUATE
      *    PREFERRED CUSTOMERS EARN 2 EXTRA POINTS OF DISCOUNT
           IF CUST-PREFERRED
               ADD 0.02 TO WS-DISC-RATE
           END-IF
           COMPUTE WS-DISC-AMT ROUNDED = WS-GROSS * WS-DISC-RATE
           COMPUTE WS-NET = WS-GROSS - WS-DISC-AMT
      *    FREIGHT: FLAT CHARGE BELOW 500.00 NET, FREE OTHERWISE
           IF FREIGHT-YES AND WS-NET < 500
               MOVE 25.00 TO WS-FREIGHT
           END-IF
           IF TAX-YES
               COMPUTE WS-TAX ROUNDED = WS-NET * WS-TAX-RATE
           END-IF
           COMPUTE WS-TOTAL = WS-NET + WS-FREIGHT + WS-TAX.

       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-GROSS TO WS-OUT-AMT
           DISPLAY "GROSS=" WS-OUT-AMT
           MOVE WS-DISC-RATE TO WS-OUT-RATE
           DISPLAY "DISCOUNT-RATE=" WS-OUT-RATE
           MOVE WS-DISC-AMT TO WS-OUT-AMT
           DISPLAY "DISCOUNT=" WS-OUT-AMT
           MOVE WS-NET TO WS-OUT-AMT
           DISPLAY "NET=" WS-OUT-AMT
           MOVE WS-FREIGHT TO WS-OUT-AMT
           DISPLAY "FREIGHT=" WS-OUT-AMT
           MOVE WS-TAX TO WS-OUT-AMT
           DISPLAY "TAX=" WS-OUT-AMT
           MOVE WS-TOTAL TO WS-OUT-AMT
           DISPLAY "TOTAL=" WS-OUT-AMT.
