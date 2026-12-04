import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.math.BigDecimal;
import java.math.RoundingMode;
public class OverdraftMigrated {
    static final BigDecimal RETAIL_FEE = new BigDecimal("35.00");
    static final BigDecimal BUSINESS_FEE = new BigDecimal("50.00");
    static String amt(BigDecimal v) {
        return String.format("%10s", v.setScale(2, RoundingMode.DOWN).toPlainString());
    }
    static boolean digits(String s) {
        return s.chars().allMatch(c -> c >= '0' && c <= '9');
    }
    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        String line = in.readLine();
        String rec = String.format("%-17s", line == null ? "" : line).substring(0, 17);
        char type = rec.charAt(0);
        String balS = rec.substring(1, 9);
        String debS = rec.substring(9, 17);
        String reason = "";
        if (type != 'R' && type != 'B') reason = "BAD-ACCOUNT-TYPE";
        else if (!digits(balS)) reason = "BALANCE-NOT-NUMERIC";
        else if (!digits(debS)) reason = "DEBIT-NOT-NUMERIC";
        if (!reason.isEmpty()) {
            System.out.print("STATUS=REJECTED\nREASON=" + String.format("%-20s", reason) + "\n");
            return;
        }
        BigDecimal balance = new BigDecimal(Long.parseLong(balS)).movePointLeft(2);
        BigDecimal debit = new BigDecimal(Long.parseLong(debS)).movePointLeft(2);
        String overdrawn = "N";
        BigDecimal shortfall = BigDecimal.ZERO;
        BigDecimal newBalance = BigDecimal.ZERO;
        BigDecimal fee = BigDecimal.ZERO;
        if (debit.compareTo(balance) > 0) {
            overdrawn = "Y";
            shortfall = debit.subtract(balance);
            fee = type == 'B' ? BUSINESS_FEE : RETAIL_FEE;
        } else {
            newBalance = balance.subtract(debit);
        }
        System.out.print("STATUS=OK\nOVERDRAWN=" + overdrawn + "\nSHORTFALL=" + amt(shortfall) + "\nNEW-BALANCE=" + amt(newBalance)
                + "\nFEE=" + amt(fee) + "\n");
    }
}
