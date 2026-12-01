import java.io.*;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

/**
 * Trusted in-image harness: runs a compiled candidate once per case inside one warm JVM.
 * Prefers {@code public int run(BufferedReader, PrintStream, PrintStream)} on a fresh instance;
 * falls back to {@code main(String[])} with redirected System streams.
 * Emits one tab-separated result line per case on the original stdout.
 * On a per-case timeout it reports the case and halts the JVM (the driver restarts at the next case).
 */
public final class Harness {
    static final class Capped extends OutputStream {
        final ByteArrayOutputStream buf = new ByteArrayOutputStream();
        final int cap; long total;
        Capped(int cap) { this.cap = cap; }
        @Override public synchronized void write(int b) { total++; if (buf.size() < cap) buf.write(b); }
        @Override public synchronized void write(byte[] b, int off, int len) {
            total += len; int room = cap - buf.size();
            if (room > 0) buf.write(b, off, Math.min(room, len));
        }
    }

    public static void main(String[] a) throws Exception {
        String cls = a[0];
        List<String[]> cases = read(Paths.get(a[1]));
        int start = Integer.parseInt(a[2]);
        long timeoutMs = Long.parseLong(a[3]);
        int maxOut = Integer.parseInt(a[4]);
        int end = a.length > 6 ? Math.min(Integer.parseInt(a[6]), cases.size()) : cases.size();
        PrintStream report = new PrintStream(new FileOutputStream(FileDescriptor.out), true, "UTF-8");
        InputStream sysIn = System.in; PrintStream sysOut = System.out, sysErr = System.err;
        java.net.URL classes = Paths.get(a[5]).toUri().toURL();
        for (int i = start; i < end; i++) {
            // Fresh class loader per case: candidate static state cannot leak between cases.
            // (JVM-wide state such as System properties, default Locale or threads is NOT reset.)
            java.net.URLClassLoader loader = new java.net.URLClassLoader(new java.net.URL[]{classes},
                    ClassLoader.getPlatformClassLoader());
            Class<?> c = Class.forName(cls, true, loader);
            Method run = null;
            try { run = c.getMethod("run", BufferedReader.class, PrintStream.class, PrintStream.class); } catch (NoSuchMethodException e) { }
            final Method main = run == null ? c.getMethod("main", String[].class) : null;
            final Method runM = run;
            String id = cases.get(i)[0];
            byte[] stdin = cases.get(i)[1].getBytes(StandardCharsets.ISO_8859_1);
            Capped out = new Capped(maxOut), err = new Capped(4096);
            PrintStream po = new PrintStream(out, true, "ISO-8859-1"), pe = new PrintStream(err, true, "ISO-8859-1");
            int[] code = {0};
            Thread t = new Thread(() -> {
                try {
                    if (runM != null) {
                        Object inst = c.getDeclaredConstructor().newInstance();
                        BufferedReader br = new BufferedReader(new InputStreamReader(new ByteArrayInputStream(stdin), StandardCharsets.ISO_8859_1));
                        code[0] = (Integer) runM.invoke(inst, br, po, pe);
                    } else {
                        System.setIn(new ByteArrayInputStream(stdin)); System.setOut(po); System.setErr(pe);
                        main.invoke(null, (Object) new String[0]);
                    }
                } catch (Throwable ex) {
                    Throwable root = ex instanceof java.lang.reflect.InvocationTargetException ? ex.getCause() : ex;
                    pe.println(root);
                    code[0] = 1;
                } finally {
                    po.flush(); pe.flush();
                }
            });
            t.setDaemon(true);
            long t0 = System.nanoTime();
            t.start();
            t.join(timeoutMs);
            boolean timedOut = t.isAlive();
            double ms = (System.nanoTime() - t0) / 1e6;
            System.setIn(sysIn); System.setOut(sysOut); System.setErr(sysErr);
            Base64.Encoder b64 = Base64.getEncoder();
            report.println("RP\t" + id + "\t" + (timedOut ? -9 : code[0]) + "\t" + timedOut + "\t" + (out.total > maxOut)
                    + "\t" + String.format(Locale.ROOT, "%.3f", ms) + "\t" + b64.encodeToString(out.buf.toByteArray())
                    + "\t" + b64.encodeToString(err.buf.toByteArray()));
            if (timedOut) { report.flush(); Runtime.getRuntime().halt(137); }
            loader.close();
        }
        report.flush();
        if (Boolean.getBoolean("rp.cds")) System.exit(0); // image build only: lets the JVM write the CDS archive
        Runtime.getRuntime().halt(0);
    }

    /** Case file: repeated [id line][byte-length line][bytes]. */
    static List<String[]> read(Path p) throws IOException {
        byte[] all = Files.readAllBytes(p);
        List<String[]> out = new ArrayList<>();
        int pos = 0;
        while (pos < all.length) {
            int nl = indexOf(all, pos); String id = new String(all, pos, nl - pos, StandardCharsets.UTF_8); pos = nl + 1;
            nl = indexOf(all, pos); int len = Integer.parseInt(new String(all, pos, nl - pos, StandardCharsets.UTF_8)); pos = nl + 1;
            out.add(new String[]{id, new String(all, pos, len, StandardCharsets.ISO_8859_1)}); pos += len;
        }
        return out;
    }

    static int indexOf(byte[] b, int from) { for (int i = from; i < b.length; i++) if (b[i] == '\n') return i; throw new IllegalStateException("bad case file"); }
}
