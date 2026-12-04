import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.math.BigDecimal;
import java.math.RoundingMode;
public class PaytermMigrated {
    static final BigDecimal EARLY_RATE = new BigDecimal("0.02");
    static final BigDecimal LATE_RATE = new BigDecimal("0.015");
    static String amt(BigDecimal v) {
        return String.format("%10s", v.setScale(2, RoundingMode.DOWN).toPlainString());
    }
    static boolean digits(String s) {
        return s.chars().allMatch(c -> c >= '0' && c <= '9');
    }
    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        String line = in.readLine();
        String rec = String.format("%-12s", line == null ? "" : line).substring(0, 12);
        char terms = rec.charAt(0);
        String daysS = rec.substring(1, 4);
        String amountS = rec.substring(4, 12);
        String reason = "";
        if (terms != 'I' && terms != 'N' && terms != 'E') reason = "BAD-TERMS";
        else if (!digits(daysS)) reason = "DAYS-NOT-NUMERIC";
        else if (!digits(amountS)) reason = "AMOUNT-NOT-NUMERIC";
        if (!reason.isEmpty()) {
            System.out.print("STATUS=REJECTED\nREASON=" + String.format("%-20s", reason) + "\n");
            return;
        }
        int days = Integer.parseInt(daysS);
        BigDecimal amount = new BigDecimal(Long.parseLong(amountS)).movePointLeft(2);
        BigDecimal discount = BigDecimal.ZERO;
        BigDecimal late = BigDecimal.ZERO;
        if (terms == 'E' && days <= 10) {
            discount = amount.multiply(EARLY_RATE).setScale(2, RoundingMode.HALF_UP);
        } else if (terms == 'N' && days > 30) {
            late = amount.multiply(LATE_RATE).setScale(2, RoundingMode.HALF_UP);
        }
        BigDecimal due = amount.subtract(discount).add(late);
        System.out.print("STATUS=OK\nDISCOUNT=" + amt(discount) + "\nLATE-CHARGE=" + amt(late) + "\nDUE=" + amt(due) + "\n");
    }
}
