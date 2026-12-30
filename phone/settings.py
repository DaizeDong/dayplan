"""The settings of the phone reader: the entry with "use": "phone_apps" in the config.json of the person's folder.
The folder is --home, else DAYPLAN_HOME, else dayplan-config beside this repository. Nothing about the person is kept here."""
import functools, json, os, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path: sys.path.append(str(ROOT))


def home():
    if '--home' in sys.argv: return pathlib.Path(sys.argv[sys.argv.index('--home') + 1])
    return pathlib.Path(os.environ.get('DAYPLAN_HOME') or ROOT.parent / 'dayplan-config')


@functools.cache
def load(folder=None):
    from core.plugins import Ctx
    folder = pathlib.Path(folder or home()); os.environ['DAYPLAN_HOME'] = str(folder); whole = json.loads((folder / 'config.json').read_text('utf-8'))
    cfg = dict(next(s for s in whole['sources'] if s.get('use') == 'phone_apps')); data = pathlib.Path(cfg['data']).expanduser()
    cfg.update(home=str(folder), data=data, database=data / 'library.db', export_dir=data / 'nightly', state=folder / 'phone_apps.json', health_csv=folder / 'health_daily.csv')
    cfg['adb'] = str(pathlib.Path(cfg.get('adb') or 'adb').expanduser())
    cfg['secret'] = lambda: Ctx(folder, whole).secret(cfg['key'])
    return cfg


def arguments():
    """The command line without --home."""
    a = sys.argv[1:]
    if '--home' in a: i = a.index('--home'); del a[i:i + 2]
    return a
