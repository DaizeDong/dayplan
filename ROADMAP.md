# Roadmap

Current source version: **0.4.0**, as declared in `pyproject.toml`.

## Current

- The loop from sources to checked list changes, with evidence queued on disk between runs.
- Plug-in contracts, version 1, for sources, runners and outside programs. [PLUGINS.md](PLUGINS.md) defines them.
- Twelve shipped sources, four shipped runners and three shipped notifiers, listed in [README.md](README.md#use) and [PLUGINS.md](PLUGINS.md).
- `beat`, a heartbeat that syncs and then tells the person what changed.
- The day plan, shown by a desktop overlay, a local panel and a Claude Code hook. [docs/PANEL.md](docs/PANEL.md) and [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md).
- A board of agent sessions in the panel, kept by a hub session through the `board` commands.
- A made up profile and a demo that runs the whole loop with a real model.

## Planned

Each line says how to tell it is done.

- **R1** Two people hand work to each other through a shared folder. Done when: an item one person writes for the other enters that person's list, and is ticked in the shared file once the checker closes it.
- **R2** The heartbeat as a declared scheduled task. Done when: the repository declares `beat` in `automation/tasks.json` and a scheduler console can install it without hand editing.
- **R3** The person's folder as a private companion repository. Done when: `config.json` and private plug-ins are versioned there, run state is ignored, and `doctor` says which of the two is missing.
- **R4** An English prompt and English messages. Done when: `"language": "en"` in `config.json` switches both, and the demo passes in English.
- **R5** A cloud calendar source beside the phone one. Done when: events of the next seven days from a hosted calendar arrive as evidence and a moved meeting rewrites its item.
- **R6** A run on Linux and on macOS. Done when: both test files and the demo pass there, and the limits in the README say which shipped sources are Windows only.

- **R7** A board that keeps itself current. Done when: each agent session reports its own state on a heartbeat, so the panel does not depend on one hub session refreshing the list.
- **R8** The overlay on Linux and macOS. Done when: `overlay --check` passes there and the strip stays on top.

## Pending Verification

- `health_connect` has only been run on a made up export.
- `android_calendar` and `android_screen` have been run on one phone, over USB, for one day.
- The `command` source and the runner list have only been run by the tests, not in daily use.
- `beat` and the `toast` and `ntfy` notifiers have not been run in daily use.
- The panel has been used on one machine for less than a day. Opening it from the overlay button and typing through a Chinese input method were not tried by hand.
