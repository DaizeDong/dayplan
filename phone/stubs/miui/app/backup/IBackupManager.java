package miui.app.backup; import android.os.*;
public interface IBackupManager extends IInterface {
  boolean acquire(IBackupServiceStateObserver o, IBinder b) throws RemoteException;
  void release(IBackupServiceStateObserver o) throws RemoteException;
  void backupPackage(ParcelFileDescriptor out, ParcelFileDescriptor read, String pkg, int feature, String pwd, String encryptedPwd, boolean apk, boolean force, boolean skipData, boolean xspace, IPackageBackupRestoreObserver o) throws RemoteException;
  boolean isServiceIdle() throws RemoteException;
  abstract class Stub extends Binder implements IBackupManager { public static IBackupManager asInterface(IBinder b) { return null; } } }
