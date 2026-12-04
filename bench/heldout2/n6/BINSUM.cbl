       IDENTIFICATION DIVISION.
       PROGRAM-ID. BINSUM.
      *****************************************************************
      * SYNTHETIC STORAGE BIN TOTAL PROGRAM (REBIRTHPROOF HELD-OUT 2) *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (4 CHARS)             *
      *   COL 1-4   UNITS PER BIN  9(4)                               *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-UNITS          PIC 9(4).
       01 WS-BINS.
          05 WS-BIN            PIC 9(6) OCCURS 10 TIMES.
       01 WS-I                 PIC 9(2)     VALUE ZERO.
       01 WS-TOTAL             PIC 9(7)     VALUE ZERO.
       01 WS-OUT-QTY           PIC Z(6)9.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF IN-UNITS IS NOT NUMERIC
               DISPLAY "STATUS=REJECTED"
               STOP RUN
           END-IF
           PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-I > 10
               COMPUTE WS-BIN (WS-I) = IN-UNITS * WS-I
               ADD WS-BIN (WS-I) TO WS-TOTAL
           END-PERFORM
           DISPLAY "STATUS=OK"
           MOVE WS-TOTAL TO WS-OUT-QTY
           DISPLAY "TOTAL=" WS-OUT-QTY
           STOP RUN.
