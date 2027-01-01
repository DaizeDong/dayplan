import android.os.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.regex.Pattern;
import java.util.zip.*;
import miui.app.backup.IBackupManager;

/**
 * Asks the Xiaomi backup service for the private data of one app and sends it to standard output, without the backup screen.
 * Runs as the adb shell user: CLASSPATH=appdata.zip app_process / AppData <package>, where package@999 means the copy in the second space.
 * The service stops an app while it is read, for five minutes at most, and starts it again itself, also when this program dies.
 * So the choice is made here, before the slow way to the computer, by three patterns from the environment: with ONLY just the files
 * whose name fits it are sent, without it all but those whose name fits LEAVE or whose first bytes fit START. The names and sizes of
 * the others come last, as _left_out.jsonl. The last line on standard error is "ok <bytes> <files sent> <files left>", or what went wrong.
 */
public class AppData {
  static long bytes, sent, left;

  static Pattern pattern(String name) { String p = System.getenv(name); return p == null || p.isEmpty() ? null : Pattern.compile(p); }

  static String text(byte[] b, int from, int most) { int n = 0; while (n < most && b[from + n] != 0) n++; return new String(b, from, n, StandardCharsets.UTF_8); }

  static void put(byte[] b, int at, String s) { byte[] x = s.getBytes(StandardCharsets.US_ASCII); System.arraycopy(x, 0, b, at, x.length); }

  /** The path in an extended header, whose records are "<length> <key>=<value>\n". */
  static String path(byte[] x, int size) {
    for (int i = 0; i < size;) {
      int gap = i; while (x[gap] != ' ') gap++;
      int n = Integer.parseInt(new String(x, i, gap - i, StandardCharsets.US_ASCII)); String r = new String(x, gap + 1, i + n - gap - 2, StandardCharsets.UTF_8);
      if (r.startsWith("path=")) return r.substring(5);
      i += n;
    }
    return null;
  }

  static void sift(DataInputStream in, OutputStream out) throws IOException {
    Pattern only = pattern("ONLY"), leave = pattern("LEAVE"), start = pattern("START");
    ByteArrayOutputStream top = new ByteArrayOutputStream(), before = new ByteArrayOutputStream(); StringBuilder others = new StringBuilder();
    for (int lines = -1; lines < 3;) {
      top.write(in.readByte()); String s = top.toString("ISO-8859-1");
      if (s.endsWith("\n")) { if (lines >= 0) lines++; else if (s.endsWith("ANDROID BACKUP\n")) lines = 0; }
    }
    String head = top.toString("ISO-8859-1"), plain = "0\nnone\n";
    if (!head.endsWith("\n" + plain)) throw new IOException("packed or encrypted");
    out.write((head.substring(0, head.length() - plain.length()) + "1\nnone\n").getBytes(StandardCharsets.ISO_8859_1));
    DeflaterOutputStream to = new DeflaterOutputStream(out, new Deflater(1), 1 << 16);      // the same format, packed: a database shrinks to a fraction
    byte[] h = new byte[512], b = new byte[1 << 16]; String name = null;
    for (in.readFully(h); h[0] != 0; in.readFully(h)) {      // a stream without the empty block at the end was cut off
      long size = Long.parseLong(text(h, 124, 12).trim(), 8), rest = (size + 511) / 512 * 512;
      if (h[156] == 'x') { byte[] x = new byte[(int) rest]; in.readFully(x); before.write(h); before.write(x); name = path(x, (int) size); continue; }
      if (name == null) name = (h[345] == 0 ? "" : text(h, 345, 155) + "/") + text(h, 0, 100);
      int n = (int) Math.min(rest, b.length); in.readFully(b, 0, n);
      boolean file = h[156] == '0' || h[156] == 0, want = file && (only != null ? only.matcher(name).find()
          : !(leave != null && leave.matcher(name).find()) && !(start != null && start.matcher(new String(b, 0, (int) Math.min(size, 16), StandardCharsets.ISO_8859_1)).lookingAt()));
      if (want) { before.writeTo(to); to.write(h); to.write(b, 0, n); sent++; bytes += size; }
      else if (file) { others.append("[\"" + name.replaceAll("([\"\\\\])", "\\\\$1").replaceAll("\\p{Cntrl}", "?") + "\", " + size + ", " + Long.parseLong(text(h, 136, 12).trim(), 8) + "]\n"); left++; }
      for (rest -= n; rest > 0; rest -= n) { n = (int) Math.min(rest, b.length); in.readFully(b, 0, n); if (want) to.write(b, 0, n); }
      before.reset(); name = null;
    }
    byte[] note = others.toString().getBytes(StandardCharsets.UTF_8); Arrays.fill(h, (byte) 0);
    put(h, 0, "_left_out.jsonl"); put(h, 100, "0000600"); put(h, 108, "0000000"); put(h, 116, "0000000"); put(h, 124, String.format("%011o", note.length)); put(h, 136, "00000000000");
    put(h, 148, "        0"); put(h, 257, "ustar\00000"); int sum = 0; for (byte x : h) sum += x & 255; put(h, 148, String.format("%06o\0 ", sum));
    to.write(h); to.write(note); to.write(new byte[(512 - note.length % 512) % 512 + 1024]); to.close();
  }

  public static void main(final String[] a) throws Exception {
    IBackupManager s = IBackupManager.Stub.asInterface(ServiceManager.getService("MiuiBackup"));
    if (!s.acquire(null, new Binder())) { System.err.println("busy"); System.exit(2); }
    final String[] wrong = {null};
    try {
      final ParcelFileDescriptor[] pipe = ParcelFileDescriptor.createPipe();
      Thread copy = new Thread() { public void run() {
        try (DataInputStream in = new DataInputStream(new BufferedInputStream(new FileInputStream(pipe[0].getFileDescriptor()), 1 << 20))) {
          try { sift(in, new BufferedOutputStream(new FileOutputStream(FileDescriptor.out), 1 << 16)); } catch (EOFException e) { wrong[0] = "cut off"; } catch (Exception e) { wrong[0] = e.toString(); }
          while (in.read(new byte[1 << 16]) > 0);      // the service waits until all it gives is taken
        } catch (IOException e) { wrong[0] = e.toString(); }
      } };
      copy.start();
      try { s.backupPackage(pipe[1], pipe[0], a[0].split("@")[0], -1, "", "", false, true, false, a[0].endsWith("@999"), null); }
      finally { pipe[1].close(); }
      copy.join();
    } finally { s.release(null); }
    System.err.println(wrong[0] == null ? "ok " + bytes + " " + sent + " " + left : wrong[0]);
    System.exit(0);
  }
}
