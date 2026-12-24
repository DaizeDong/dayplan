# Roadmap

Current source version: **0.2.0**, as declared in `pyproject.toml`.

## Current

- The loop from sources to checked list changes, with evidence queued on disk between runs.
- Plug-in contracts, version 1, for sources, runners and outside programs. [PLUGINS.md](PLUGINS.md) defines them.
- Ten shipped sources, four shipped runners and three shipped notifiers, listed in [README.md](README.md#use) and [PLUGINS.md](PLUGINS.md).
- `beat`, a heartbeat that syncs and then tells the person what changed.
- A made up profile and a demo that runs the whole loop with a real model.

## Planned

Each line says how to tell it is done.

- **R1** Two people hand work to each other through a shared folder. Done when: an item one person writes for the other enters that person's list, and is ticked in the shared file once the checker closes it.
- **R2** The heartbeat as a declared scheduled task. Done when: the repository declares `beat` in `automation/tasks.json` and a scheduler console can install it without hand editing.
- **R3** The person's folder as a private companion repository. Done when: `config.json` and private plug-ins are versioned there, run state is ignored, and `doctor` says which of the two is missing.
- **R4** An English prompt and English messages. Done when: `"language": "en"` in `config.json` switches both, and the demo passes in English.
- **R5** A calendar source. Done when: events of the next seven days arrive as evidence and a moved meeting rewrites its item.
- **R6** A run on Linux and on macOS. Done when: both test files and the demo pass there, and the limits in the README say which shipped sources are Windows only.

## Pending Verification

- `health_connect` has only been run on a made up export.
- The `command` source and the runner list have only been run by the tests, not in daily use.
- `beat` and the `toast` and `ntfy` notifiers have not been run in daily use.
