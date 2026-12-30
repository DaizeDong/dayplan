import android.os.*;
import java.io.*;
import miui.app.backup.IBackupManager;

/**
 * Asks the Xiaomi backup service for the private data of apps, one file per app, without the backup screen.
 * Runs as the adb shell user: CLASSPATH=appdata.zip app_process / AppData <folder> <package>...
 * With - as the folder the data goes to standard output. package@999 means the copy in the second space.
 * The service stops an app while it is read and starts it again itself, also when this program dies.
 */
public class AppData {
  public static void main(String[] a) throws Exception {
    IBackupManager s = IBackupManager.Stub.asInterface(ServiceManager.getService("MiuiBackup"));
    if (!s.acquire(null, new Binder())) { System.out.println("busy"); System.exit(2); }
    try {
      for (int i = 1; i < a.length; i++) {
        long t = System.currentTimeMillis();
        final ParcelFileDescriptor[] pipe = ParcelFileDescriptor.createPipe();
        final long[] size = {0};
        final boolean out = a[0].equals("-"), twin = a[i].endsWith("@999");
        final File file = new File(a[0], a[i] + ".part");
        Thread copy = new Thread() { public void run() {
          byte[] b = new byte[1 << 16];
          try (InputStream in = new FileInputStream(pipe[0].getFileDescriptor()); OutputStream to = out ? new FileOutputStream(FileDescriptor.out) : new FileOutputStream(file)) {
            for (int n; (n = in.read(b)) > 0; size[0] += n) to.write(b, 0, n);
          } catch (IOException e) { System.err.println(e); }
        } };
        copy.start();
        try { s.backupPackage(pipe[1], pipe[0], a[i].split("@")[0], -1, "", "", false, true, false, twin, null); }
        finally { pipe[1].close(); }
        copy.join(out ? 0 : 20000);
        boolean ok = size[0] > 100 && (out || file.renameTo(new File(a[0], a[i] + ".bak")));
        System.err.println((ok ? "ok " : "failed ") + a[i] + " " + size[0] + " " + (System.currentTimeMillis() - t));
      }
    } finally { s.release(null); }
    System.exit(0);
  }
}
