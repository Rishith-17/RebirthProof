import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.math.BigDecimal;
import java.math.RoundingMode;

public class AccrualMigrated {
    static String fmt(BigDecimal v) {
        return String.format("%10s", v.setScale(2, RoundingMode.DOWN).toPlainString());
    }

    static boolean digits(String s) {
        return s.chars().allMatch(c -> c >= '0' && c <= '9');
    }

    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        String line = in.readLine();
        String rec = String.format("%-10s", line == null ? "" : line).substring(0, 10);
        String balS = rec.substring(0, 9);
        char type = rec.charAt(9);
        String reason = "";
        if (!digits(balS)) reason = "BALANCE-NOT-NUMERIC";
        else if (type != 'S' && type != 'P') reason = "BAD-ACCOUNT-TYPE";
        if (!reason.isEmpty()) {
            System.out.print("STATUS=REJECTED\nREASON=" + String.format("%-20s", reason) + "\n");
            return;
        }
        BigDecimal bal = new BigDecimal(Long.parseLong(balS)).movePointLeft(2);
        BigDecimal rate;
        if (bal.compareTo(new BigDecimal("10000")) < 0) rate = new BigDecimal("0.0150");
        else if (bal.compareTo(new BigDecimal("50000")) < 0) rate = new BigDecimal("0.0225");
        else rate = new BigDecimal("0.0300");
        if (type == 'P') rate = rate.add(new BigDecimal("0.0050"));
        BigDecimal annual = bal.multiply(rate).setScale(2, RoundingMode.HALF_UP);
        BigDecimal monthly = annual.divide(new BigDecimal("12"), 2, RoundingMode.DOWN);
        StringBuilder out = new StringBuilder();
        out.append("STATUS=OK\n");
        out.append("RATE=").append(rate.setScale(4, RoundingMode.DOWN).toPlainString()).append("\n");
        out.append("ANNUAL=").append(fmt(annual)).append("\n");
        out.append("MONTHLY=").append(fmt(monthly)).append("\n");
        System.out.print(out);
    }
}
