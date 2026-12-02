       IDENTIFICATION DIVISION.
       PROGRAM-ID. SHIPCHG.
      *****************************************************************
      * SYNTHETIC SHIPPING CHARGE PROGRAM (REBIRTHPROOF CHALLENGE).   *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (6 CHARS)             *
      *   COL 1     ZONE           A/B/C                              *
      *   COL 2-5   WEIGHT (KG)    9(4)                               *
      *   COL 6     EXPRESS FLAG   Y/N                                *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-ZONE           PIC X(1).
             88 ZONE-A         VALUE "A".
             88 ZONE-B         VALUE "B".
             88 ZONE-C         VALUE "C".
          05 IN-WEIGHT         PIC 9(4).
          05 IN-EXPRESS        PIC X(1).
             88 EXPRESS-YES    VALUE "Y".
             88 EXPRESS-NO     VALUE "N".
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-RATE              PIC 9V99     VALUE ZERO.
       01 WS-BASE              PIC 9(7)V99  VALUE ZERO.
       01 WS-DISC              PIC 9(7)V99  VALUE ZERO.
       01 WS-EXPRESS-FEE       PIC 9(3)V99  VALUE ZERO.
       01 WS-CHARGE            PIC 9(7)V99  VALUE ZERO.
       01 WS-OUT-AMT           PIC Z(6)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           PERFORM VALIDATE-PARA
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM CHARGE-PARA
           PERFORM REPORT-PARA
           STOP RUN.

       VALIDATE-PARA.
           IF NOT ZONE-A AND NOT ZONE-B AND NOT ZONE-C
               MOVE "BAD-ZONE" TO WS-REJECT-REASON
           ELSE
               IF IN-WEIGHT IS NOT NUMERIC
                   MOVE "WEIGHT-NOT-NUMERIC" TO WS-REJECT-REASON
               ELSE
                   IF IN-WEIGHT = 0 OR IN-WEIGHT > 2000
                       MOVE "WEIGHT-OUT-OF-RANGE" TO WS-REJECT-REASON
                   ELSE
                       IF NOT EXPRESS-YES AND NOT EXPRESS-NO
                           MOVE "BAD-EXPRESS-FLAG" TO WS-REJECT-REASON
                       END-IF
                   END-IF
               END-IF
           END-IF.

       CHARGE-PARA.
           EVALUATE TRUE
               WHEN ZONE-A
                   MOVE 1.50 TO WS-RATE
               WHEN ZONE-B
                   MOVE 2.25 TO WS-RATE
               WHEN OTHER
                   MOVE 3.10 TO WS-RATE
           END-EVALUATE
           COMPUTE WS-BASE = IN-WEIGHT * WS-RATE
           IF IN-WEIGHT >= 250
               COMPUTE WS-DISC ROUNDED = WS-BASE * 0.05
           END-IF
           IF EXPRESS-YES
               MOVE 12.00 TO WS-EXPRESS-FEE
           END-IF
           COMPUTE WS-CHARGE = WS-BASE - WS-DISC + WS-EXPRESS-FEE.

       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-RATE TO WS-OUT-AMT
           DISPLAY "RATE=" WS-OUT-AMT
           MOVE WS-BASE TO WS-OUT-AMT
           DISPLAY "BASE=" WS-OUT-AMT
           MOVE WS-DISC TO WS-OUT-AMT
           DISPLAY "DISCOUNT=" WS-OUT-AMT
           MOVE WS-EXPRESS-FEE TO WS-OUT-AMT
           DISPLAY "EXPRESS=" WS-OUT-AMT
           MOVE WS-CHARGE TO WS-OUT-AMT
           DISPLAY "CHARGE=" WS-OUT-AMT.
