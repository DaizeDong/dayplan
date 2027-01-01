# Changelog

## [Unreleased]

### Added

- `day ahead [days]`: what the list holds for the coming days, soonest first, appointments and deadlines apart.
- A clue that fits no item is handed to an agent to be looked up in old conversations, when it speaks of a parcel, a bill, a reply that is waited for or an invitation.
- `ready`: before the person is told to do something, a model looks back through old conversations and lists what the thing still waits for, each with the message that says so. It runs by itself for every item that enters a day plan. Needs a source with `chats` and `search`; `ready_to` in `config.json` names the session to wake. `core/ready.py`.
- `ready --lost`, and by itself once a week: the other way round, what was begun in a chat and never reached a list. The session checks it first. `not_lost` in the source names chats to leave out.
- A word that a chat calls a password is hidden from the model whatever its shape.
- `watch`: a session names whom or what it waits for and is woken with their words when they come, or told when the time is up. The panel looks once a minute without a model. `newer` in a source makes it one that can be watched: Gmail and Telegram have it. `docs/PANEL.md`.
- `board wait --to` and `board outbox --to`: only the requests for one session.
- The strip on the desktop starts the panel in the background, so watches go on after a restart of the computer.
- `window_log` in `config.json`: the strip on the desktop also notes which window was in front and for how long, in a file on this computer. Off by default; private browser windows keep no title.
- `one_at_a_time` in `config.json`: the strip on the desktop and the reminder in the chat show one unfinished item, the next one due, and the following one after it is done. The panel still lists the whole day.
- `do`: runs your own actions, one Python file each in `<your folder>/actions/`. `do` alone lists them.
- `steam`: which games were played, from the file Steam keeps on this computer. No sign-in.
- `phone_apps`: apps on a Xiaomi phone whose data lives only inside the phone, read at night through the phone's own backup service. `docs/PHONE.md`.
- `for-agent.md` and the command `for-agent`: what an agent can do before the person has to look. When a pass rewrote an item or has something to say, `core/handoff.py` asks a second, much shorter question about those items only. The first question keeps every word, so its answers stay what they were. For each step the model fills in the kind (read, look up, draft, pass to another window), what to do, which message it comes from, by when, and whether the person can only know after it what to do. A rule in the same file writes only those four kinds, drops every step the model marks as needing the person (sending, paying, signing in, signing, deciding, what only they know), cuts the sentence at the first act on the outside, and writes the same step from the same message once.
- When the agent goes first, a line the pass just wrote on the person's list moves to `agent.md`, and the person hears the outcome instead of the task. When the second question fails, the pass goes on without it.
- `exam/`: five more practice timelines. The steps handed to an agent are counted beside the load.
- The panel has a button, 桌面显示, that takes the strip off the desktop and puts it back. Before, a click on 退出 in the menu of the strip was final until the next login. The menu entry now says where to find the button.

### Changed

- `reminders` replaces `reminders_github`: it reads the schedule-reminder database on this computer instead of a nightly export on GitHub, and shows the local date. In `config.json` give `db` instead of `account` and `path`; `skip_sources` leaves out what a program wrote.

### Fixed

- `android_phone` reads picture messages too. Long texts and many notices of firms arrive as MMS and were never seen.
- What already stood on the list stays there when an agent can prepare something. A line that a pass had only reworded was moved to `agent.md`, out of sight.
- The number of a parcel is no longer hidden from the model as if it were a secret.
- `phone_apps` reads big apps over Wi-Fi again. The backup service stops after five minutes, and pictures and films were sent along only to be dropped on the computer. The phone now sends just the files that are wanted, packed. An export that was cut off between two files no longer passes for a whole one.
- A forwarded mail keeps what it passes on. Everything below "Forwarded message" was taken for a quoted reply and dropped, so a deadline sent on by a colleague was never seen.
- `phone_apps` reports what was read since the last time, not what was written since. An app is read at night, hours after its messages came, so they were all skipped.
- The `android_` sources fall back to the phone's Wi-Fi address, set as `wifi`, when no cable is in.
- When an item gets a new date, the words that still tell the earlier one ("原定 03-05", "03-05 改到 03-09") are taken out of its line. An earlier date that is still a deadline stays.
- A message from another session, or a timer listed under `not_typed` in `config.json`, no longer counts as the person speaking, so it does not use up their news.

## [0.9.0] - 2026-12-29

### Changed

- A message is linked to the items it is about before a list is changed. Every item keeps its story in `threads.json` beside the lists: dated facts, other names, what the person was told. Half of an arrangement waits as a loose lead until the other half comes. What closed in the last two weeks is still shown to the model, so a late reminder does not bring it back.
- The model no longer writes the news. It fills in fields (act yourself, by when, somebody waiting, loss, known, private), and a rule in `core/reconcile.py` turns them into now (`news.md`), with the plan of the next day (`later.md`), or not at all. The same thing with the same time is said once.
- The chat hook hands on `later.md` with the first prompt of a day. `news` prints both files.
- The `llmcall` runner asks in text mode, without tools, settings or a saved session, and keeps the model it was given on every line.

### Added

- `claude_sessions` source: what the person types in Claude Code windows and what each window concluded.
- `exam/`: made up timelines with answers a program can check, a score for the load a version puts on the person, and a runner that keeps a change only when it is better. On the final 22 timelines, which no version was tuned on, one pass each with Sonnet, the load fell from 381 to 42: missed reminders 2 to 0, wrong records 20 to 2, needless interruptions 57 to 4.

## [0.8.0] - 2026-12-25

### Changed

- An agent can no longer park anything it likes on the person. `board task --state owner` is refused unless it says what is needed (`--need nod` or `source`), what the agent suggests and by when. Past that time the agent goes ahead, unless the ask says `--silent wait`. `docs/PANEL.md` has the four steps to go through before asking.
- The tab 进度 shows three asks at a time, soonest first, each with buttons: 照建议办, 不同意, or a sentence. The answer reaches the owning session through the outbox.
- What an agent settled without the person is listed under 替你定了的 and can be overturned there.
- Dropped items of today are folded away.
- An open page loads the new one by itself after the panel's page was changed.

### Added

- `board asks [--due]`: the open asks, or only those whose time has come.

## [0.7.0] - 2026-12-24

### Added

- The panel opens on a new tab 进度: decisions that wait for the person, work packages by project, a score table and live news. Anything without a recent update is marked as old.
- `board task` and `board log`: agent sessions report their own work packages and one-line news.
- `board.remote`: commands that fetch progress from other machines on a timer, shown read only.
- The expanded overlay has one line with how many work packages are running, blocked or waiting for the person.

## [0.6.0] - 2026-12-24

### Added

- The panel has a tab 钱: payments that fall due, last known balances, this month by kind and the largest spending, for one owner or all.
- `money` source: books the ledger once a day and reports payments that fall due soon. `money/upcoming.json` lists them.

## [0.5.0] - 2026-12-24

### Added

- `money`: a ledger on this computer, booked from the notices that banks, cards and exchanges send by mail. `money sync`, `money show`, `money rebuild`. `docs/MONEY.md`.
- Every ledger entry has an owner (`personal`, `business` or `unsure`), worked out from the person's own rules in `money/owners.json`.

## [0.4.0] - 2026-12-24

### Added

- `android_calendar`: what is coming up in the phone's own calendar, with repeating events expanded, for a person whose real schedule lives there.
- `android_screen`: when the phone was put down and picked up, from its screen history. A guess at sleep until a band reports through `health_connect`.
- `board wait`: blocks until the person leaves a request in the panel, so a hub is woken by it instead of polling.

## [0.3.0] - 2026-12-24

### Added

- The day plan as part of the program (`core/day.py`, `dayplan.py day ...`): a few items with a time each, in `days/<date>.json` beside the lists. An item picked from the backlog stays linked to its line: ticking one ticks the other, also after the background sync rewords the line.
- `panel`: a page served to this computer only, with today, every list, the agent sessions and what changed. `docs/PANEL.md`.
- `overlay`: the always on top strip for the desktop with the current item and reminders (Windows).
- `hook`: the Claude Code `UserPromptSubmit` hook, which tells every session today's plan, starts the background sync and hands on the news. `docs/CLAUDE_CODE.md`.
- `board`: plain files and a few commands through which any agent reports its state to the panel and reads what the person asked of it.

### Changed

- Every change to the lists or the day plan now holds one lock across processes, so the hook's commands, the overlay, the panel and the background sync cannot overwrite each other.

## [0.2.0] - 2026-12-24

### Added

- `beat`: one heartbeat for a scheduled job. It runs a `sync` and then tells the person what changed, so nobody has to type first.
- A fourth kind of plug-in, the notifier, with its contract in `PLUGINS.md`. Shipped: `toast`, `ntfy`, `command`.

- `docs/CODEX.md`: a Codex only setup, the scheduled heartbeat and the text for a personal `AGENTS.md`. Root `AGENTS.md`: rules for an agent editing this repository.
- A second outside program example in PowerShell, `examples/programs/acme_calendar.ps1`, written from the contract alone.

### Changed

- `PLUGINS.md` spells out what a first reader had to guess: `doctor` reports saved status and does not probe, `argv` has no shell, the exchange is UTF-8, how marks and empty reads work, and that masking can hide packed timestamps.

### Fixed

- The `codex` runner passes the reasoning effort with `--effort`.
- An outside program that returns `"mark": 0` keeps that mark.
- `collect --days` shows a source's failure on standard error instead of printing nothing.

## [0.1.0] - 2026-12-24

### Added

- The loop: sources read, evidence is queued on disk, a model judges it against the person's rules, a checker applies the operations to Markdown lists, and one line of news is kept for the chat session.
- Three kinds of plug-ins with a written contract (`PLUGINS.md`, contract version 1): sources as Python files, runners as Python files, and any program through a JSON exchange on standard input and output.
- Plug-ins in the person's own folder are found before the shared ones, so private readers stay out of this repository.
- `"runner"` accepts a list that is tried in order.
- Sources: `gmail`, `telegram`, `mstodo`, `reminders_github`, `github_notifications`, `android_phone`, `openreview`, `health_connect`, `folder`, `command`.
- Runners: `claude`, `codex`, `llmcall`, `command`.
- A made up profile (`profiles/demo`) and `tests/run_demo.py` to run the whole loop with a real model.
