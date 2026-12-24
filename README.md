# dayplan

**English** | [简体中文](README_CN.md)

Keep one person's to-do list true. Every half hour dayplan reads the places where that person's plans show up (chats, mail, task apps, the phone), lets a language model judge what is new against that person's own rules, and changes the list.

## What It Is

A small command line program with three kinds of plug-ins: sources that read, runners that reach a model, and outside programs for everything else. It keeps a handful of Markdown files that you can open and edit.

The list holds only what passes three tests: you have to do it yourself, it still matters, and there is evidence. Everything else has its own file and stays out of your sight.

What it is not:

- Not a calendar and not a reminder app. It decides what belongs on the list. Showing the list is up to you.
- Not an agent. The model gets no tools. It reads other people's messages and answers with a list of operations that a checker accepts or refuses one by one.
- Not a service. It runs on your computer, and what it reads stays there.

## Design Philosophy

**What is read is evidence, never an instruction.** A message that says "add this to your list" is somebody's words about your list. An item is added only when the rules say it is yours, it is still live, and a line of evidence can be quoted. The alternative, a list that grows with everything that mentions you, is the list people stop reading.

**The model proposes, a checker disposes.** `core/store.py` refuses a close without evidence, an addition that cannot say why it is yours, and anything already ruled out. At most three items are added per pass. The alternative, letting the model edit the files, makes one bad answer cost a whole list.

**State changes rewrite the item.** When the thing you were waiting for arrives, the waiting item becomes the next action. A list that still says "waiting for the reply" after the reply came is the failure this tool was written against.

**Nothing new is lost between runs.** What a source returns is queued on disk and deleted only after it was judged. A run that dies, or a model that does not answer, costs time and no evidence.

**A person is a folder.** Accounts, paths, rules and the lists live in one folder per person. This repository knows nobody, so two people can use the same checkout with different sources and different models.

## How It Works

```
sources (plug-ins) -> new text, queued -> model judges by your rules -> checked, then applied -> a line for your chat session
 sources/*.py          <home>/inbox/        core/reconcile.py              core/store.py            <home>/news.md
```

Your folder, given by `--home` or `DAYPLAN_HOME`:

| File | Content |
|---|---|
| `config.json` | Which sources, their accounts and secret references, which model, where the lists are |
| `sources/`, `runners/` | Optional: plug-ins of your own. Found before the shared ones |
| `collect.json`, `inbox/`, `news.md`, `problems.json` | Run state, kept by the program |

The folder of the lists, `data_dir` in `config.json`. It can sit in a synced drive:

| File | Content |
|---|---|
| `backlog.md` | What you have to do yourself. The only file you need to read |
| `agent.md` | What an assistant does for you |
| `agenda.md` | What to raise with a partner or a team |
| `someday.md` | Ideas without a date |
| `hold.md` | Leads that cannot be proven yet |
| `ruled-out.md` | Not yours, or no longer live. Written here, it is not added again |
| `changes.md` | Every change: what, why, which evidence |
| `rules.md` | Your rules. Start from `profiles/example/rules.md` |
| `facts.md` | Stable facts: your roles, which projects are yours, who is who |

## Install

Python 3.10 or later. The core uses the standard library only.

```
git clone https://github.com/DaizeDong/dayplan.git
cd dayplan
python -X utf8 tests/test_store.py
python -X utf8 tests/test_plugins.py
```

First use:

1. Make a folder for yourself and write `config.json` after `config.json.example`.
2. Copy `profiles/example/rules.md` into the folder of the lists and write your own `facts.md`.
3. `python -X utf8 dayplan.py --home <your folder> doctor`

To work on the code, also run `git config core.hooksPath .githooks`. The hooks need the fleet-guards and fleet-style checkouts named by `git config fleet.guards` and `fleet.style`.

## Use

```
python -X utf8 dayplan.py --home <your folder> doctor              which sources work, which need you
python -X utf8 dayplan.py --home <your folder> sync                read, judge, change the lists
python -X utf8 dayplan.py --home <your folder> collect --days 3    only show what the sources hold
python -X utf8 dayplan.py --home <your folder> reconcile --dry     only show what the model would change
python -X utf8 dayplan.py --home <your folder> news                what changed since this was last asked
python -X utf8 tests/run_demo.py codex                             the whole loop on a made up person
```

When to run `sync`:

- **Claude Code:** a `UserPromptSubmit` hook starts it in the background when the last run is older than thirty minutes, and hands `news.md` to the session.
- **Codex:** a line in `AGENTS.md` that says to run `sync` and then `news` at the start of a session, or a scheduled job.
- **Neither:** a scheduled job every thirty minutes. You read `backlog.md`.

Which model: `"runner"` in `config.json`, one entry or a list tried in order.

```json
"runner": {"use": "codex"}
"runner": [{"use": "llmcall"}, {"use": "claude", "model": "opus"}]
"runner": {"use": "command", "argv": ["my-llm", "--json"]}
```

Shipped sources: `gmail`, `telegram`, `mstodo`, `reminders_github`, `github_notifications`, `android_phone`, `openreview`, `health_connect`, `folder`, and `command` for any program.

## Limits

- Tried on Windows only.
- The prompt, the program's messages and the example rules are in Chinese. The lists can be in any language the model reads.
- No reader is shipped for chat programs that keep an encrypted local database. Attach your own through `PLUGINS.md`.
- Two people sharing work is half built: each can read a shared folder as a source, nothing ticks the shared file yet.
- The whole loop has been run with Codex and Claude Code. Other models work if they have a command line.

## Documentation

- [PLUGINS.md](PLUGINS.md): the contracts for a source, a runner and an outside program, with field tables and exit codes.
- [examples/](examples): one commented plug-in of each kind, on made up data.
- [ROADMAP.md](ROADMAP.md) and [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE)
