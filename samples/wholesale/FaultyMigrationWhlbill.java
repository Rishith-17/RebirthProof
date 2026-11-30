// =====================================================================
// FAULTY MIGRATION FIXTURE -- DELIBERATELY WRONG, FOR DEMO PURPOSES ONLY
// Hand-written Java "migration" of WHLBILL.cbl containing a seeded defect:
// the 10% quantity tier uses `qty > 100` instead of `qty >= 100`.
// RebirthProof's Digital Twin must detect this automatically.
// =====================================================================
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.math.BigDecimal;
import java.math.RoundingMode;

public class FaultyMigrationWhlbill {
    static String fmt(BigDecimal v) {
        return String.format("%14s", v.setScale(2, RoundingMode.DOWN).toPlainString());
    }

    static boolean digits(String s) {
        return s.chars().allMatch(c -> c >= '0' && c <= '9');
    }

    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        String line = in.readLine();
        String rec = String.format("%-15s", line == null ? "" : line).substring(0, 15);
        char cust = rec.charAt(0), tax = rec.charAt(13), freight = rec.charAt(14);
        String qtyS = rec.substring(1, 6), priceS = rec.substring(6, 13);
        String reason = "";
        if (cust != 'S' && cust != 'P') reason = "BAD-CUSTOMER-TYPE";
        else if (!digits(qtyS)) reason = "QTY-NOT-NUMERIC";
        else if (Integer.parseInt(qtyS) == 0 || Integer.parseInt(qtyS) > 50000) reason = "QTY-OUT-OF-RANGE";
        else if (!digits(priceS)) reason = "PRICE-NOT-NUMERIC";
        else if (Integer.parseInt(priceS) == 0) reason = "PRICE-ZERO";
        else if (tax != 'Y' && tax != 'N') reason = "BAD-TAX-FLAG";
        else if (freight != 'Y' && freight != 'N') reason = "BAD-FREIGHT-FLAG";
        if (!reason.isEmpty()) {
            System.out.print("STATUS=REJECTED\nREASON=" + String.format("%-20s", reason) + "\n");
            return;
        }
        int qty = Integer.parseInt(qtyS);
        BigDecimal price = new BigDecimal(Integer.parseInt(priceS)).movePointLeft(2);
        BigDecimal gross = BigDecimal.valueOf(qty).multiply(price);
        BigDecimal rate;
        if (qty >= 1000) rate = new BigDecimal("0.15");
        else if (qty >= 500) rate = new BigDecimal("0.12");
        else if (qty > 100) rate = new BigDecimal("0.10"); // SEEDED DEFECT: original COBOL uses >= 100
        else rate = new BigDecimal("0.00");
        if (cust == 'P') rate = rate.add(new BigDecimal("0.02"));
        BigDecimal disc = gross.multiply(rate).setScale(2, RoundingMode.HALF_UP);
        BigDecimal net = gross.subtract(disc);
        BigDecimal fr = freight == 'Y' && net.compareTo(new BigDecimal("500")) < 0 ? new BigDecimal("25.00") : BigDecimal.ZERO;
        BigDecimal tx = tax == 'Y' ? net.multiply(new BigDecimal("0.0825")).setScale(2, RoundingMode.HALF_UP) : BigDecimal.ZERO;
        BigDecimal total = net.add(fr).add(tx);
        StringBuilder out = new StringBuilder();
        out.append("STATUS=OK\n");
        out.append("GROSS=").append(fmt(gross)).append('\n');
        out.append("DISCOUNT-RATE=").append(rate.setScale(2, RoundingMode.DOWN).toPlainString()).append('\n');
        out.append("DISCOUNT=").append(fmt(disc)).append('\n');
        out.append("NET=").append(fmt(net)).append('\n');
        out.append("FREIGHT=").append(fmt(fr)).append('\n');
        out.append("TAX=").append(fmt(tx)).append('\n');
        out.append("TOTAL=").append(fmt(total)).append('\n');
        System.out.print(out);
        System.out.flush();
    }
}
