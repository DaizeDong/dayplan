# Apps On A Xiaomi Phone

The source `phone_apps` reads what apps keep only inside the phone, such as notes, payment notices and direct messages. It uses the phone's own backup service through `adb`. It needs no root and signs in to nothing. It works on Xiaomi phones whose system has the `MiuiBackup` service.

## Setup

1. Turn on USB debugging and connect the phone once by cable. The first run puts `phone/appdata.zip` on the phone. Its source is `phone/AppData.java` and `phone/stubs/`.
2. Install `cryptography` for the Python that runs dayplan. Only this source needs it.
3. Add an entry to `config.json` in your folder:

```json
{"id": "phone-apps", "use": "phone_apps", "adb": "~/platform-tools/adb.exe", "serial": "<usb id>", "wifi": "<phone address>:5555",
 "data": "~/phone-app-data", "key": "file:~/secrets/phone-key.txt", "quiet_hours": [2, 14],
 "plan": {"com.miui.notes": 20}, "look": [], "chats": [], "keep_out": []}
```

`key` is any long secret text. Exports are encrypted with it. The searchable table `library.db` in the `data` folder is not encrypted, so keep that folder on your own disk.

## How It Reads

- In the quiet hours `phone/nightly.py` runs in the background. It reads one app at a time, and only when nobody has touched the phone for half an hour and it plays nothing. The backup service stops an app for some seconds while it is read, which can clear that app's notifications.
- The service gives an app five minutes, and Wi-Fi is slow. So the phone picks the files and packs them before it sends them: for an app with a reader only the files that reader asks for, for an app in `look` everything except pictures, films, sound and program files.
- `plan` gives the least hours between two reads of an app. `look` lists apps to export once. `phone/peek.py` then shows their tables and row counts without contents.
- The phone is reached by cable, then over Wi-Fi, then through a second phone on a cable named by `helper`. Wireless debugging ends when the phone restarts and is turned on again the next time the cable is in.
- The result of every app is in `phone_apps.json` in your folder. An app that was not read for days is named in the digest.

## Add An App

Put a reader into a Python file in your folder and name that file in `readers`. Use `reader`, `sql` and `fields` as `phone/library.py` does. Photos, videos, sound and program files are never exported.

```text
python phone/library.py --home "<your folder>" count
python phone/library.py --home "<your folder>" find <words>
```
