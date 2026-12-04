       IDENTIFICATION DIVISION.
       PROGRAM-ID. SHIPINS.
      *****************************************************************
      * SYNTHETIC PARCEL INSURANCE PROGRAM (REBIRTHPROOF HELD-OUT 2)  *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (9 CHARS)             *
      *   COL 1-8   DECLARED VALUE 9(6)V99 (IMPLIED DECIMAL)          *
      *   COL 9     FRAGILE FLAG   Y=YES N=NO                         *
      * OUTPUT: KEY=VALUE LINES ON STDOUT                             *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-IN-REC.
          05 IN-VALUE          PIC 9(6)V99.
          05 IN-FRAGILE        PIC X(1).
             88 FRAGILE-YES    VALUE "Y".
             88 FRAGILE-NO     VALUE "N".
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-INS               PIC 9(5)V99  VALUE ZERO.
       01 WS-HANDLING          PIC 9(3)V99  VALUE ZERO.
       01 WS-TOTAL             PIC 9(5)V99  VALUE ZERO.
       01 WS-OUT-AMT           PIC Z(6)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-IN-REC
           IF IN-VALUE IS NOT NUMERIC
               MOVE "VALUE-NOT-NUMERIC" TO WS-REJECT-REASON
           ELSE
               IF NOT FRAGILE-YES AND NOT FRAGILE-NO
                   MOVE "BAD-FRAGILE-FLAG" TO WS-REJECT-REASON
               END-IF
           END-IF
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM INS-PARA
           PERFORM REPORT-PARA
           STOP RUN.
       INS-PARA.
           COMPUTE WS-INS ROUNDED = IN-VALUE * 0.01
           IF WS-INS > 50.00
               MOVE 50.00 TO WS-INS
           END-IF
           IF FRAGILE-YES
               MOVE 5.00 TO WS-HANDLING
           END-IF
           COMPUTE WS-TOTAL = WS-INS + WS-HANDLING.
       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-INS TO WS-OUT-AMT
           DISPLAY "INSURANCE=" WS-OUT-AMT
           MOVE WS-HANDLING TO WS-OUT-AMT
           DISPLAY "HANDLING=" WS-OUT-AMT
           MOVE WS-TOTAL TO WS-OUT-AMT
           DISPLAY "TOTAL=" WS-OUT-AMT.
