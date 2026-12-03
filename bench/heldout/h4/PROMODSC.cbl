       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROMODSC.
      *****************************************************************
      * SYNTHETIC ORDER DISCOUNT PROGRAM (REBIRTHPROOF HELD-OUT SET). *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (9 CHARS)             *
      *   COL 1-7   ORDER AMOUNT   9(5)V99  (IMPLIED DECIMAL)         *
      *   COL 8     MEMBER FLAG    Y/N                                *
      *   COL 9     PROMO CODE     Y/N                                *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-AMOUNT         PIC 9(5)V99.
          05 IN-MEMBER         PIC X(1).
             88 MEMBER-YES     VALUE "Y".
             88 MEMBER-NO      VALUE "N".
          05 IN-PROMO          PIC X(1).
             88 PROMO-YES      VALUE "Y".
             88 PROMO-NO       VALUE "N".
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-DISC              PIC 9(5)V99  VALUE ZERO.
       01 WS-PAYABLE           PIC 9(5)V99  VALUE ZERO.
       01 WS-OUT-AMT           PIC Z(4)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF IN-AMOUNT IS NOT NUMERIC
               MOVE "AMOUNT-NOT-NUMERIC" TO WS-REJECT-REASON
           ELSE
               IF NOT MEMBER-YES AND NOT MEMBER-NO
                   MOVE "BAD-MEMBER-FLAG" TO WS-REJECT-REASON
               ELSE
                   IF NOT PROMO-YES AND NOT PROMO-NO
                       MOVE "BAD-PROMO-FLAG" TO WS-REJECT-REASON
                   END-IF
               END-IF
           END-IF
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM DISCOUNT-PARA
           PERFORM REPORT-PARA
           STOP RUN.

       DISCOUNT-PARA.
           IF (MEMBER-YES AND IN-AMOUNT >= 200) OR PROMO-YES
               COMPUTE WS-DISC ROUNDED = IN-AMOUNT * 0.10
           END-IF
           COMPUTE WS-PAYABLE = IN-AMOUNT - WS-DISC.

       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-DISC TO WS-OUT-AMT
           DISPLAY "DISCOUNT=" WS-OUT-AMT
           MOVE WS-PAYABLE TO WS-OUT-AMT
           DISPLAY "PAYABLE=" WS-OUT-AMT.
