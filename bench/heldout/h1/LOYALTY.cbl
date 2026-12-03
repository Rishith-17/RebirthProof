       IDENTIFICATION DIVISION.
       PROGRAM-ID. LOYALTY.
      *****************************************************************
      * SYNTHETIC LOYALTY POINTS PROGRAM (REBIRTHPROOF HELD-OUT SET). *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (8 CHARS)             *
      *   COL 1     TIER           B=BRONZE S=SILVER G=GOLD           *
      *   COL 2-8   SPEND          9(5)V99  (IMPLIED DECIMAL)         *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-TIER           PIC X(1).
             88 TIER-BRONZE    VALUE "B".
             88 TIER-SILVER    VALUE "S".
             88 TIER-GOLD      VALUE "G".
          05 IN-SPEND          PIC 9(5)V99.
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-MULT              PIC 9        VALUE ZERO.
       01 WS-POINTS            PIC 9(7)     VALUE ZERO.
       01 WS-BONUS             PIC 9(4)     VALUE ZERO.
       01 WS-TOTAL-POINTS      PIC 9(7)     VALUE ZERO.
       01 WS-OUT-PTS           PIC Z(6)9.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF NOT TIER-BRONZE AND NOT TIER-SILVER AND NOT TIER-GOLD
               MOVE "BAD-TIER" TO WS-REJECT-REASON
           ELSE
               IF IN-SPEND IS NOT NUMERIC
                   MOVE "SPEND-NOT-NUMERIC" TO WS-REJECT-REASON
               END-IF
           END-IF
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM POINTS-PARA
           PERFORM REPORT-PARA
           STOP RUN.

       POINTS-PARA.
           EVALUATE TRUE
               WHEN TIER-GOLD
                   MOVE 3 TO WS-MULT
               WHEN TIER-SILVER
                   MOVE 2 TO WS-MULT
               WHEN OTHER
                   MOVE 1 TO WS-MULT
           END-EVALUATE
           COMPUTE WS-POINTS = IN-SPEND * WS-MULT
           IF IN-SPEND >= 1000
               MOVE 100 TO WS-BONUS
           END-IF
           COMPUTE WS-TOTAL-POINTS = WS-POINTS + WS-BONUS.

       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-POINTS TO WS-OUT-PTS
           DISPLAY "POINTS=" WS-OUT-PTS
           MOVE WS-BONUS TO WS-OUT-PTS
           DISPLAY "BONUS=" WS-OUT-PTS
           MOVE WS-TOTAL-POINTS TO WS-OUT-PTS
           DISPLAY "TOTAL-POINTS=" WS-OUT-PTS.
