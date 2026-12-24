# Roadmap

Current source version: **0.1.0**, as declared in `pyproject.toml`.

## Current

- The loop from sources to checked list changes, with evidence queued on disk between runs.
- Plug-in contracts, version 1, for sources, runners and outside programs. [PLUGINS.md](PLUGINS.md) defines them.
- Ten shipped sources and four shipped runners, listed in [README.md](README.md#use).
- A made up profile and a demo that runs the whole loop with a real model.

## Planned

Each line says how to tell it is done.

- **R1** Two people hand work to each other through a shared folder. Done when: an item one person writes for the other enters that person's list, and is ticked in the shared file once the checker closes it.
- **R2** A heartbeat that does not depend on a chat session. Done when: the repository declares a scheduled `sync` in `automation/tasks.json`, and a person gets the news without typing first.
- **R3** The person's folder as a private companion repository. Done when: `config.json` and private plug-ins are versioned there, run state is ignored, and `doctor` says which of the two is missing.
- **R4** An English prompt and English messages. Done when: `"language": "en"` in `config.json` switches both, and the demo passes in English.
- **R5** A calendar source. Done when: events of the next seven days arrive as evidence and a moved meeting rewrites its item.
- **R6** A run on Linux and on macOS. Done when: both test files and the demo pass there, and the limits in the README say which shipped sources are Windows only.

## Pending Verification

- `health_connect` has only been run on a made up export.
- The `command` source and the runner list have only been run by the tests, not in daily use.
