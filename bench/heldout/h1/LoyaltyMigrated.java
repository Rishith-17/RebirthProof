import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.math.BigDecimal;
import java.math.RoundingMode;

public class LoyaltyMigrated {
    static String pts(long v) {
        return String.format("%7d", v);
    }

    static boolean digits(String s) {
        return s.chars().allMatch(c -> c >= '0' && c <= '9');
    }

    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        String line = in.readLine();
        String rec = String.format("%-8s", line == null ? "" : line).substring(0, 8);
        char tier = rec.charAt(0);
        String spendS = rec.substring(1, 8);
        String reason = "";
        if (tier != 'B' && tier != 'S' && tier != 'G') reason = "BAD-TIER";
        else if (!digits(spendS)) reason = "SPEND-NOT-NUMERIC";
        if (!reason.isEmpty()) {
            System.out.print("STATUS=REJECTED\nREASON=" + String.format("%-20s", reason) + "\n");
            return;
        }
        BigDecimal spend = new BigDecimal(Long.parseLong(spendS)).movePointLeft(2);
        int mult = tier == 'G' ? 3 : tier == 'S' ? 2 : 1;
        long points = spend.multiply(new BigDecimal(mult)).setScale(0, RoundingMode.DOWN).longValueExact() % 10000000L;
        long bonus = spend.compareTo(new BigDecimal("1000")) >= 0 ? 100 : 0;
        long total = (points + bonus) % 10000000L;
        System.out.print("STATUS=OK\nPOINTS=" + pts(points) + "\nBONUS=" + pts(bonus) + "\nTOTAL-POINTS=" + pts(total) + "\n");
    }
}
