       IDENTIFICATION DIVISION.
       PROGRAM-ID. INVCTL.
      *****************************************************************
      * SYNTHETIC INVENTORY CONTROL PROGRAM (REBIRTHPROOF DEMO).      *
      * ONE TRANSACTION PER RUN. CURRENT ITEM STATE IS SUPPLIED BY    *
      * THE EXTERNAL STATE ADAPTER (NO FILE I/O IN THE SUBSET):       *
      *   COL 1-6   ITEM ID          X(6)                             *
      *   COL 7-11  ON HAND          9(5)                             *
      *   COL 12-16 REORDER LEVEL    9(5)                             *
      *   COL 17-21 REORDER QTY      9(5)                             *
      *   COL 22-28 UNIT COST        9(5)V99                          *
      *   COL 29    TXN TYPE         P=PURCHASE S=SALE                *
      *   COL 30-34 TXN QTY          9(5)                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-TXN-REC.
          05 IN-ITEM-ID        PIC X(6).
          05 IN-ON-HAND        PIC 9(5).
          05 IN-REORDER-LEVEL  PIC 9(5).
          05 IN-REORDER-QTY    PIC 9(5).
          05 IN-UNIT-COST      PIC 9(5)V99.
          05 IN-TXN-TYPE       PIC X(1).
             88 TXN-PURCHASE   VALUE "P".
             88 TXN-SALE       VALUE "S".
          05 IN-TXN-QTY        PIC 9(5).
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-NEW-ON-HAND       PIC 9(6)     VALUE ZERO.
       01 WS-REORDER-FLAG      PIC X(1)     VALUE "N".
       01 WS-ORDER-QTY         PIC 9(5)     VALUE ZERO.
       01 WS-STOCK-VALUE       PIC 9(11)V99 VALUE ZERO.
       01 WS-OUT-QTY           PIC Z(5)9.
       01 WS-OUT-AMT           PIC Z(10)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-TXN-REC
           PERFORM VALIDATE-PARA
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "ITEM=" IN-ITEM-ID
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM APPLY-PARA
           PERFORM REPORT-PARA
           STOP RUN.

       VALIDATE-PARA.
           IF NOT TXN-PURCHASE AND NOT TXN-SALE
               MOVE "BAD-TXN-TYPE" TO WS-REJECT-REASON
           ELSE
               IF IN-ON-HAND IS NOT NUMERIC
                  OR IN-TXN-QTY IS NOT NUMERIC
                  OR IN-REORDER-LEVEL IS NOT NUMERIC
                  OR IN-REORDER-QTY IS NOT NUMERIC
                  OR IN-UNIT-COST IS NOT NUMERIC
                   MOVE "NOT-NUMERIC" TO WS-REJECT-REASON
               ELSE
                   IF IN-TXN-QTY = 0
                       MOVE "INVALID-QUANTITY" TO WS-REJECT-REASON
                   ELSE
                       IF TXN-SALE AND IN-TXN-QTY > IN-ON-HAND
                           MOVE "INSUFFICIENT-STOCK"
                             TO WS-REJECT-REASON
                       ELSE
                           IF TXN-PURCHASE
                              AND IN-ON-HAND + IN-TXN-QTY > 99999
                               MOVE "STOCK-OVERFLOW"
                                 TO WS-REJECT-REASON
                           END-IF
                       END-IF
                   END-IF
               END-IF
           END-IF.

       APPLY-PARA.
           IF TXN-PURCHASE
               COMPUTE WS-NEW-ON-HAND = IN-ON-HAND + IN-TXN-QTY
           ELSE
               COMPUTE WS-NEW-ON-HAND = IN-ON-HAND - IN-TXN-QTY
           END-IF
      *    REORDER WHEN STOCK FALLS TO OR BELOW THE REORDER LEVEL
           IF WS-NEW-ON-HAND <= IN-REORDER-LEVEL
               MOVE "Y" TO WS-REORDER-FLAG
               MOVE IN-REORDER-QTY TO WS-ORDER-QTY
           END-IF
           COMPUTE WS-STOCK-VALUE = WS-NEW-ON-HAND * IN-UNIT-COST.

       REPORT-PARA.
           DISPLAY "STATUS=OK"
           DISPLAY "ITEM=" IN-ITEM-ID
           MOVE WS-NEW-ON-HAND TO WS-OUT-QTY
           DISPLAY "ON-HAND=" WS-OUT-QTY
           DISPLAY "REORDER=" WS-REORDER-FLAG
           MOVE WS-ORDER-QTY TO WS-OUT-QTY
           DISPLAY "ORDER-QTY=" WS-OUT-QTY
           MOVE WS-STOCK-VALUE TO WS-OUT-AMT
           DISPLAY "STOCK-VALUE=" WS-OUT-AMT.
