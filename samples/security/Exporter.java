// CONTROLLED FIXTURE: deliberately insecure class for scanner tests. Never run it.
import java.io.*;
import java.security.MessageDigest;

public class Exporter {
    private static final String API_TOKEN = "fake-token-0123456789abcdef";

    public static void export(String file) throws Exception {
        Runtime.getRuntime().exec("cp " + file + " /tmp/out");
    }

    public static Object read(InputStream in) throws Exception {
        return new ObjectInputStream(in).readObject();
    }

    public static byte[] hash(byte[] b) throws Exception {
        return MessageDigest.getInstance("MD5").digest(b);
    }
}
