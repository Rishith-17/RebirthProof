       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYCALC.
      *****************************************************************
      * SYNTHETIC WEEKLY PAYROLL PROGRAM (REBIRTHPROOF DEMO).         *
      * INPUT : ONE FIXED-WIDTH RECORD ON STDIN (11 CHARS)            *
      *   COL 1     EMPLOYEE TYPE  H=HOURLY S=SALARIED                *
      *   COL 2-5   HOURS WORKED   9(3)V9   (IMPLIED DECIMAL)         *
      *   COL 6-10  HOURLY RATE    9(3)V99  (IMPLIED DECIMAL)         *
      *   COL 11    NIGHT SHIFT    Y/N                                *
      * KNOWN LEGACY BEHAVIOUR: OVERTIME IS PAID AT 1.2 X RATE.       *
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-PAY-REC.
          05 IN-EMP-TYPE       PIC X(1).
             88 EMP-HOURLY     VALUE "H".
             88 EMP-SALARIED   VALUE "S".
          05 IN-HOURS          PIC 9(3)V9.
          05 IN-RATE           PIC 9(3)V99.
          05 IN-NIGHT-FLAG     PIC X(1).
             88 NIGHT-YES      VALUE "Y".
             88 NIGHT-NO       VALUE "N".
       01 WS-REJECT-REASON     PIC X(20) VALUE SPACES.
       01 WS-REG-HOURS         PIC 9(3)V9   VALUE ZERO.
       01 WS-OT-HOURS          PIC 9(3)V9   VALUE ZERO.
       01 WS-REG-PAY           PIC 9(7)V99  VALUE ZERO.
       01 WS-OT-PAY            PIC 9(7)V99  VALUE ZERO.
       01 WS-NIGHT-PREM        PIC 9(7)V99  VALUE ZERO.
       01 WS-GROSS-PAY         PIC 9(8)V99  VALUE ZERO.
       01 WS-OT-FACTOR         PIC 9V9      VALUE 1.2.
       01 WS-AUDIT-FLAG        PIC X(1)     VALUE "N".
       01 WS-OUT-AMT           PIC Z(7)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-PAY-REC
           PERFORM VALIDATE-PARA
           IF WS-REJECT-REASON NOT = SPACES
               DISPLAY "STATUS=REJECTED"
               DISPLAY "REASON=" WS-REJECT-REASON
               STOP RUN
           END-IF
           PERFORM PAY-PARA
           PERFORM REPORT-PARA
           STOP RUN.

       VALIDATE-PARA.
           IF NOT EMP-HOURLY AND NOT EMP-SALARIED
               MOVE "BAD-EMPLOYEE-TYPE" TO WS-REJECT-REASON
           ELSE
               IF IN-HOURS IS NOT NUMERIC OR IN-RATE IS NOT NUMERIC
                   MOVE "NOT-NUMERIC" TO WS-REJECT-REASON
               ELSE
                   IF IN-HOURS > 168
                       MOVE "HOURS-OUT-OF-RANGE" TO WS-REJECT-REASON
                   ELSE
                       IF NOT NIGHT-YES AND NOT NIGHT-NO
                           MOVE "BAD-NIGHT-FLAG" TO WS-REJECT-REASON
                       END-IF
                   END-IF
               END-IF
           END-IF.

       PAY-PARA.
           IF EMP-SALARIED
               COMPUTE WS-REG-PAY = IN-RATE * 40
           ELSE
               IF IN-HOURS > 40
                   MOVE 40 TO WS-REG-HOURS
                   COMPUTE WS-OT-HOURS = IN-HOURS - 40
               ELSE
                   MOVE IN-HOURS TO WS-REG-HOURS
               END-IF
               COMPUTE WS-REG-PAY ROUNDED = WS-REG-HOURS * IN-RATE
      *        LEGACY OVERTIME FACTOR (POLICY SAYS 1.5)
               COMPUTE WS-OT-PAY ROUNDED =
                   WS-OT-HOURS * IN-RATE * WS-OT-FACTOR
           END-IF
      *    NIGHT SHIFT PREMIUM: 0.75 PER HOUR WORKED
           IF NIGHT-YES
               COMPUTE WS-NIGHT-PREM ROUNDED = IN-HOURS * 0.75
           END-IF
      *    DEAD LEGACY AUDIT CHECK (HOURS ABOVE 168 ARE REJECTED EARLIER)
           IF IN-HOURS > 200
               MOVE "Y" TO WS-AUDIT-FLAG
           END-IF
           COMPUTE WS-GROSS-PAY =
               WS-REG-PAY + WS-OT-PAY + WS-NIGHT-PREM.

       REPORT-PARA.
           DISPLAY "STATUS=OK"
           MOVE WS-REG-PAY TO WS-OUT-AMT
           DISPLAY "REGULAR-PAY=" WS-OUT-AMT
           MOVE WS-OT-PAY TO WS-OUT-AMT
           DISPLAY "OVERTIME-PAY=" WS-OUT-AMT
           MOVE WS-NIGHT-PREM TO WS-OUT-AMT
           DISPLAY "NIGHT-PREMIUM=" WS-OUT-AMT
           MOVE WS-GROSS-PAY TO WS-OUT-AMT
           DISPLAY "GROSS-PAY=" WS-OUT-AMT
           DISPLAY "AUDIT=" WS-AUDIT-FLAG.
