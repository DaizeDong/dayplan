# Dayplan

**English** | [简体中文](README_CN.md)

Keep one person's to-do list true. Every half hour dayplan reads the places where that person's plans show up (chats, mail, task apps, the phone), lets a language model connect what is new to what is already open, changes the list by that person's own rules, and only then decides whether to say anything.

## What It Is

A small command line program with four kinds of plug-ins: sources that read, runners that reach a model, notifiers that tell you, and outside programs for everything else. It keeps a handful of Markdown files that you can open and edit, and shows today's plan on your own desktop: a strip that stays on top, and a local panel in the browser.

The list holds only what passes three tests: you have to do it yourself, it still matters, and there is evidence. Everything else has its own file and stays out of your sight.

What it is not:

- Not a calendar and not a reminder app. It decides what belongs on the list. Showing the list is up to you.
- Not an agent. The model gets no tools. It reads other people's messages and answers with a list of operations that a checker accepts or refuses one by one.
- Not a service. It runs on your computer. Evidence goes to the model you configure. News goes to your configured notifiers.

## Design Philosophy

**What is read is evidence, never an instruction.** A message that says "add this to your list" is somebody's words about your list. An item is added only when the rules say it is yours, it is still live, and a line of evidence can be quoted. The alternative, a list that grows with everything that mentions you, is the list people stop reading.

**The model proposes, a checker disposes.** `core/store.py` refuses a close without evidence, an addition that cannot say why it is yours, and anything already ruled out. At most three items are added per pass. The alternative, letting the model edit the files, makes one bad answer cost a whole list.

**Connecting is the program's work, not yours.** News is scattered: the same thing under another name, "make it Friday" without saying what, half of an arrangement in one app and half in another. So every item keeps its story (`core/threads.py`): what was said, by whom, on which day, what else people call it, and what you were already told. Each message is linked to the items it touches before a list is changed. The alternative, one line per item and evidence thrown away after judging, makes you explain every connection again.

**Speaking up costs you something.** The model does not decide to interrupt you. It fills in fields: do you have to act yourself, by when, is somebody waiting, what is lost, do you know already. A rule of a few lines in `core/reconcile.py` turns them into now, with the plan of the next day, or not at all.

**What an agent can do is not your task.** After a pass that changed something, a second short question asks whether an agent can take a step first: open the attachment and check the dates, read the notice that shows only a title, draft the list somebody asked for, tell another window about a change. The step goes to `for-agent.md`, not to you. Sending, paying, signing in, signing, deciding and what only you know stay yours. The model has to say whether a step needs any of these, and the code drops it if so. The code also allows four kinds of step only, and cuts a sentence at its first act on the outside. A message that fits no item, such as "your parcel is on its way" from a name the lists do not know, is handed over the same way, to be looked up in old conversations. What already stood on your list stays there.

**What was worked out once becomes a command.** A step an agent had to find out, such as how a message is sent, is kept as an action in your folder and run with `do`. The alternative, working it out in every conversation, is slow and comes out different each time.

**State changes rewrite the item.** When the thing you were waiting for arrives, the waiting item becomes the next action. A list that still says "waiting for the reply" after the reply came is the failure this tool was written against.

**Nothing new is lost between runs.** What a source returns is queued on disk and deleted only after it was judged. A run that dies, or a model that does not answer, costs time and no evidence.

**A person is a folder.** Accounts, paths, rules and the lists live in one folder per person. This repository knows nobody, so two people can use the same checkout with different sources and different models.

## How It Works

```
sources (plug-ins) -> new text, queued -> linked to your items and judged -> checked, then applied -> said now, with the next plan, or to an agent
 sources/*.py          <home>/inbox/        core/reconcile.py, threads.py     core/store.py            <home>/news.md, later.md; core/handoff.py: for-agent.md
```

Your folder, given by `--home` or `DAYPLAN_HOME`:

| File | Content |
|---|---|
| `config.json` | Which sources, their accounts and secret references, which model, where the lists are |
| `sources/`, `runners/`, `notifiers/` | Optional: plug-ins of your own. Found before the shared ones |
| `news.md`, `later.md` | What you have to hear at once, and what waits for the plan of the next day. Each is handed on once |
| `for-agent.md` | What an agent can do before you have to look: open an attachment, look something up, draft a text, tell another window. `python dayplan.py for-agent` prints it and empties it |
| `collect.json`, `inbox/`, `problems.json` | Run state, kept by the program |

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
| `threads.json` | The story of every item, kept by the program |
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
2. Create the list folder. `data_dir` defaults to `data` inside your folder. A relative `data_dir` is resolved there. Copy `profiles/example/rules.md` into the list folder and write your own `facts.md`.
3. `python -X utf8 dayplan.py --home "<your folder>" doctor`. This shows configuration and saved source errors. It does not test readers or logins.

For a Codex-only setup, follow [docs/CODEX.md](docs/CODEX.md). For edits to this repository, follow [AGENTS.md](AGENTS.md).

## Use

```
python -X utf8 dayplan.py --home "<your folder>" doctor              configuration and saved source status
python -X utf8 dayplan.py --home "<your folder>" sync                read, judge, change the lists
python -X utf8 dayplan.py --home "<your folder>" beat                sync, then tell you what changed (for a scheduled job)
python -X utf8 dayplan.py --home "<your folder>" collect --days 3    preview sources, leave successful marks alone
python -X utf8 dayplan.py --home "<your folder>" reconcile --dry     only show what the model would change
python -X utf8 dayplan.py --home "<your folder>" news                print unread news, then clear it
python -X utf8 dayplan.py --home "<your folder>" day add "text" --by 22:00   today's plan: add, start N, done N, drop N, show
python -X utf8 dayplan.py --home "<your folder>" do                  list your own actions; do <name> runs one
python -X utf8 dayplan.py --home "<your folder>" panel --open        the local panel in the browser
python -X utf8 dayplan.py --home "<your folder>" overlay             the small strip on the desktop with the current item
python -X utf8 dayplan.py --home "<your folder>" money sync          book money movements from mail notices into a local ledger
python -X utf8 dayplan.py --home "<your folder>" money pull          read wallets by address, exchanges with read only keys, and banks through Plaid
python -X utf8 tests/run_demo.py codex                             the whole loop on a made up person
```

## See The Plan

The lists say what is open. The day plan says what you do today: a few items, each with a time, in `days/<date>.json` beside the lists. Three things show it and all three change the same files, so a tick in one appears in the others:

- **The overlay** (`overlay`): one line that stays on top of the desktop with the current item and the time left. Click to see the whole day and tick. It warns thirty minutes before an item is due. With `window_log` in `config.json` it also notes which window was in front and for how long, in a file on this computer. A button in the panel takes it off the desktop and puts it back. Windows only.
- **The panel** (`panel --open`): a page served to this computer only. Six tabs: the progress of your agent sessions, today, every list, the agent sessions, money, and what changed. You can tick, add, move a time, pull a backlog line into today, answer what an agent asks with one click, and leave a request for any agent session. A session that waits for an answer or a delivery sets a `watch` and is woken when it comes, so you do not have to report it. [docs/PANEL.md](docs/PANEL.md) has the details and the contract agents use to report to the board.
- **The chat hook** (`hook`): every Claude Code session you type in is told today's plan, asks for one when there is none, and records what you say with the `day` commands. [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md) has the setup.

When to run `sync`:

- **Claude Code:** the `hook` command, registered as a `UserPromptSubmit` hook, starts it in the background when the last run is older than thirty minutes, and hands on what you have to hear. [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md) has the setup.
- **Codex:** schedule `beat` every thirty minutes. Codex has no hook that runs on every prompt. Your personal `AGENTS.md` tells an open session to read `news` first and tell you what changed. [docs/CODEX.md](docs/CODEX.md) has the schedule commands and exact session instructions.
- **Neither, or both:** a scheduled job that runs `beat` every thirty minutes. It syncs and then tells you what cannot wait through the notifiers in `"notify"`: a notification on this screen, a push to your phone, or any program. Without a notifier the news waits for the next chat session.

Which model: `"runner"` in `config.json`, one entry or a list tried in order.

```json
"runner": {"use": "codex"}
"runner": [{"use": "llmcall"}, {"use": "claude", "model": "opus"}]
"runner": {"use": "command", "argv": ["my-llm", "--json"]}
```

Shipped sources: `claude_sessions` (what you type in Claude Code windows, and what each window concluded), `gmail`, `telegram`, `mstodo`, `reminders` (what falls due in the schedule-reminder database on this computer), `github_notifications`, `android_phone` (texts, picture messages and calls), `android_calendar` (the phone's own calendar, repeating events expanded), `money` (books the money ledger once a day, reads the pulled sources, and reports payments that fall due), `android_screen` (when the phone was put down and picked up, a guess at sleep), `android_notifications` (what is in the notification shade right now, a net under apps without a reader of their own), `phone_apps` (what apps on a Xiaomi phone keep only inside the phone), `steam` (games played on this computer), `openreview`, `health_connect`, `folder`, and `command` for any program.

## Private Readers

Keep your readers, outside tools and secrets in your own folder. A Python source goes in `<your folder>/sources/`. A PowerShell reader can stay anywhere and use `"use": "command"` with an `argv` list. [PLUGINS.md, Source Contract: Any Program](PLUGINS.md#source-contract-any-program) defines the exchange and has a complete calendar setup.

## Is A Change Better

`exam/` holds made up timelines with an answer a program can check: what the lists must say at the end, which moment needs a word at once and which must stay quiet. The score is the load a version puts on the person, lower is better. [exam/goal.md](exam/goal.md) has the weights and the rule for keeping a change.

```
python -X utf8 exam/improve.py score HEAD 1 2
python -X utf8 exam/improve.py try "What changed" "why"
```

`try` lets the files on disk and the last commit sit the same questions side by side, twice, and takes the worse pass of each. It commits the files only when they are at least a tenth better and neither miss nor misrecord more. The steps handed to an agent are counted beside the load: handed as they should be, left undone, not an agent's to do, more than asked for.

## Reminders And Mail

Two tools live in their own directories and keep their own private companion repositories.

| Directory | What it does |
|---|---|
| [schedule-reminder](schedule-reminder/README.md) | Keeps reminders, sends them when due, and holds `relay.py`, the one sender to Discord |
| [email-monitor](email-monitor/README.md) | Watches mailboxes, sorts new mail and reports what matters |

## Limits

- Tried on Windows only.
- The prompt, the program's messages and the example rules are in Chinese. The lists can be in any language the model reads.
- No reader is shipped for chat programs that keep an encrypted local database. Attach your own through `PLUGINS.md`.
- Two people sharing work is half built: each can read a shared folder as a source, nothing ticks the shared file yet.
- The whole loop has been run with Codex and Claude Code. Other models work if they have a command line.

## Documentation

- [PLUGINS.md](PLUGINS.md): the contracts for a source, a runner, a notifier and an outside program, with field tables and exit codes.
- [docs/CODEX.md](docs/CODEX.md): a Codex-only setup, scheduled heartbeat, notifications and personal `AGENTS.md` instructions.
- [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md): the Claude Code hook and the `day` commands a session uses.
- [docs/PANEL.md](docs/PANEL.md): the local panel, the overlay, and the board contract for agents.
- [docs/PHONE.md](docs/PHONE.md): reading the apps of a Xiaomi phone at night, by cable or Wi-Fi, and how to add an app.
- [docs/MONEY.md](docs/MONEY.md): the ledger kept from mail notices and pulled sources, whose money each entry is, read only exchange keys, the Plaid link page, and how to add a parser.
- [examples/](examples): one commented plug-in of each kind, on made up data.
- [ROADMAP.md](ROADMAP.md) and [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE)
