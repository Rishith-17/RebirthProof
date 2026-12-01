import java.io.*;
import java.math.*;

/** Build-time only: exercises common JDK classes so the AppCDS archive covers them. Never shipped to jobs. */
public class Warm {
    public static void main(String[] a) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        String l = in.readLine();
        BigDecimal x = new BigDecimal("12.34").multiply(BigDecimal.valueOf(3)).setScale(2, RoundingMode.HALF_UP);
        StringBuilder b = new StringBuilder().append(String.format("%-5s|%14s", l, x.toPlainString()));
        System.out.print(b + "\n" + new BigInteger("99").pow(3) + "\n" + "abc".chars().allMatch(c -> c > 0));
    }
}
