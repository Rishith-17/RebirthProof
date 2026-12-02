       IDENTIFICATION DIVISION.
       PROGRAM-ID. LEDGRPT.
      *****************************************************************
      * SYNTHETIC LEDGER REPORT PROGRAM (REBIRTHPROOF CHALLENGE).     *
      * READS A SEQUENTIAL LEDGER FILE AND PRINTS A RUNNING TOTAL.    *
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT LEDGER-FILE ASSIGN TO "LEDGER.DAT"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD LEDGER-FILE.
       01 LEDGER-REC.
          05 LR-ACCOUNT        PIC X(6).
          05 LR-AMOUNT         PIC 9(7)V99.
       WORKING-STORAGE SECTION.
       01 WS-EOF               PIC X(1) VALUE "N".
       01 WS-TOTAL             PIC 9(9)V99 VALUE ZERO.
       01 WS-OUT-AMT           PIC Z(8)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           OPEN INPUT LEDGER-FILE
           PERFORM UNTIL WS-EOF = "Y"
               READ LEDGER-FILE
                   AT END MOVE "Y" TO WS-EOF
                   NOT AT END ADD LR-AMOUNT TO WS-TOTAL
               END-READ
           END-PERFORM
           CLOSE LEDGER-FILE
           MOVE WS-TOTAL TO WS-OUT-AMT
           DISPLAY "TOTAL=" WS-OUT-AMT
           STOP RUN.
