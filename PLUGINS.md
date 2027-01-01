# Plug-in Contracts

dayplan has four places where something of your own attaches. Sources and notifiers are lists in `config.json`. The runner is one entry or a list. Outside programs attach through the `command` adapter for one of these roles. A source or notifier program speaks JSON. A runner program reads prompt text and returns answer text. What a plug-in needs comes from its entry in that person's `config.json`.

| Kind | What it does | Lives in | Chosen by |
|---|---|---|---|
| Source | Reads one place where plans show up and returns what is new | `sources/<name>.py` | `"sources": [{"use": "<name>", ...}]` |
| Runner | Sends one prompt to a language model and returns the answer | `runners/<name>.py` | `"runner": {"use": "<name>", ...}` or a list |
| Notifier | Tells the person what changed, without a chat session | `notifiers/<name>.py` | `"notify": [{"use": "<name>", ...}]` |
| Program | A source, a runner or a notifier written in any language, or an outside tool such as a database decryptor | anywhere | `"use": "command", "argv": [...]` |

This is contract version 1. A change that breaks a plug-in written against it raises the version and is listed in `CHANGELOG.md`.

## Discovery Order

For a name `x` of kind `sources`, `runners` or `notifiers`, the first file that exists wins:

1. `<your folder>/sources/x.py` (or `runners/x.py`, `notifiers/x.py`). Your folder is `--home`, else `DAYPLAN_HOME`, else `DAYPLAN_CONFIG`, else a folder named `dayplan-config` beside this repository.
2. The same path in this repository.

So a private plug-in never has to be added to this repository, and a private file with the same name replaces a shared one. Files whose name starts with `_` are helpers and are not listed.

`python dayplan.py --home "<your folder>" doctor` lists connected sources, other available sources, runners and notifiers. It reports saved source errors. It does not run the sources or test logins. Use `collect --only <id> --days 2` to try a source now.

## Source Contract: Python

One file. Three names and one function.

| Name | Required | Meaning |
|---|---|---|
| `TITLE` | yes | Heading over this source's text |
| `NEEDS` | yes | What the person must set up or log in to. Shown by `doctor` |
| `EVERY` | no | Least seconds between two reads, for a service that minds being read often |
| `collect(since, cfg, ctx)` | yes | Returns what is new |

Two more names make a source one that can be waited on (`docs/PANEL.md`, "Waiting For Somebody Or Something"):

| Name | Meaning |
|---|---|
| `newer(since, cfg, ctx, who)` | The chat rows after `since` of the chats or senders whose name contains `who`. Rows as in `ctx.chat_text`. It runs every minute, so it must read only what it needs. Raise when the place cannot be read: an empty list means that nobody wrote |
| `WATCH_EVERY` | Least seconds between two calls of `newer`. Default: every round |

Two more make a source one that can look back, for `dayplan.py ready`. The first such source in `config.json` is used:

| Name | Meaning |
|---|---|
| `chats(start, end, cfg, ctx)` | The conversations of that time in which the person wrote too, newest first: `(application, chat, messages, last time)`. Use names a person would know, not numbers: the model picks from this list what to read |
| `search(words, chat, start, end, cfg, ctx, last=20)` | The newest `last` messages, oldest first: `(number, time, "application chat", who, text)`. Every word has to fit, in the text or in a name. `chat` is part of a name, or empty |

Arguments of `collect`:

| Argument | Meaning |
|---|---|
| `since` | Saved source mark, as Unix seconds. On the first read, two days ago. `collect --days N` overrides it with N days ago |
| `cfg` | This source's entry in `config.json`, as a dict |
| `ctx` | Helpers, see below |

Return value:

| Return | Meaning |
|---|---|
| `''` | Nothing new |
| `text` | Plain text. The mark becomes the time the run started |
| `(text, mark)` | Text, and the unix time the source read up to. Use this when the source knows how far it got |
| `('', mark)` | Nothing new, but read up to `mark` |

Errors:

| Raise | Meaning | What the caller does |
|---|---|---|
| `RuntimeError('one sentence')` | The person has to do something first: log in again, plug in the phone | Shows the sentence in `doctor` and once in the next judgment. The mark stays, so nothing is skipped |
| anything else | The source is broken | Same, with the first 200 characters of the error |

`ctx` gives a source what it may use:

| Member | Use |
|---|---|
| `ctx.home` | The person's folder, a `pathlib.Path`. Keep keys and caches here |
| `ctx.mask(text, cap=200)` | Hides passwords, codes and card numbers, shortens links to their host, cuts to `cap` |
| `ctx.chat_text(rows)` | Turns chat rows into text. A row is `(kind, chat, unix time, mine, who, text)` with kind `dm`, `group` or `room` |
| `ctx.secret(ref)` | A password or token from `env:NAME`, `file:path`, a vault reference, or the value itself |
| `ctx.tmp(prefix)` | A fresh temporary folder. The source deletes it |

Rules a source keeps:

- Read only. A source never sends, marks as read, or changes anything in the place it reads.
- Text only. No attachments, no pictures. Lines from other people go through `ctx.mask`.
- Run in parallel with the others. Do not share state with another source.

The smallest working source is `sources/folder.py`. A commented one against a made up help desk is `examples/sources/acme_tickets.py`.

## Source Contract: Any Program

Use this when the reader is not Python, or when it depends on a tool that only exists on your machine, such as a decryptor for a chat program's local database. The program is started once per read.

Entry in `config.json`:

```json
{"id": "acme-chat", "use": "command", "title": "Acme chat",
 "argv": ["python", "examples/programs/acme_chat.py"], "timeout": 120,
 "export": "examples/programs/chat.jsonl", "me": "lin"}
```

`argv` is a list of arguments, with no shell. Keep a path with spaces in one list element. `{home}` inside an argument becomes the person's folder. There is no other expansion, including `~` or environment variables. The process inherits dayplan's working directory, not the person's folder. The relative paths above work when started from the repository. Use absolute paths for scheduled runs.

The caller uses `id` as a unique source key, `use` to select the adapter, and `title` as the heading. `enabled` defaults to true. `every` is an optional minimum interval in seconds between attempts. `timeout` defaults to 120 seconds. The whole entry is passed as `config`, without expanding its paths or `{home}`. The program defines how its own fields, such as `export`, resolve paths.

Use UTF-8 without a byte order mark for the exchange. Read standard input to EOF. The caller does not promise a trailing newline. Print only the reply on standard output. Send diagnostics to standard error. In Windows PowerShell, set both console encodings explicitly, as the calendar example does.

Standard input, one JSON object:

| Field | Meaning |
|---|---|
| `schema` | `1` |
| `kind` | `"source"` |
| `since` | Saved source mark in Unix seconds, or the `--days` cutoff |
| `home` | The person's folder |
| `config` | The whole entry from `config.json` |

Standard output on exit 0 or 1, one JSON object:

| Field | Required | Meaning |
|---|---|---|
| `schema` | yes | `1` |
| `ok` | yes | `true` when the read worked, including when nothing is new |
| `text` | no | Plain text. The caller masks each nonblank line and limits it to 400 characters |
| `rows` | no | Chat rows `[kind, chat, unix time, mine, who, text]`, turned into text and masked by the caller |
| `mark` | no | Numeric Unix seconds read up to, including zero. If omitted, the caller uses the time the run started |
| `need` | when `ok` is false | One sentence telling the person what to do |

Exit codes:

| Code | Meaning |
|---|---|
| 0 | Answered. `ok: true` means success, even with empty text. `ok: false` reports a refusal through `need` |
| 1 | The person has to act. `need` says what |
| 2 | Broken. Write a diagnostic to standard error. No JSON reply is needed |

A reply that is not JSON, has another `schema`, or takes longer than `timeout` counts as broken. The mark stays in every failing case.

Masking can hide innocent tokens too. A packed ISO timestamp such as `2030-01-02T09:00:00Z` can lose its date. The calendar example uses separate date and time fields so its dates stay readable.

Use the timestamp that records a change, not an event's scheduled start. Return changes strictly after `since`. For a complete export, a safe mark is the greatest change timestamp returned, or `since` when nothing changed. Do not advance past records you have not read. An empty success can return `{"schema": 1, "ok": true, "text": "", "mark": 0}` when `since` is zero.

### PowerShell Calendar Example

`examples/programs/acme_calendar.ps1` reads the made up list in `calendar.json` beside the script. Each event has `title`, `start`, `changed` and `with`. Both timestamps are Unix seconds. The program returns text lines with UTC start times and a mark based on `changed`. A missing export returns `ok: false`, a `need` sentence, and exit 1. Invalid input or an unreadable export exits 2 with a diagnostic.

For a local trial, save this as `<your folder>/config.json`. Replace the repository placeholder with its absolute path. `collect` needs no runner:

```json
{
  "data_dir": "data",
  "sources": [{
    "id": "acme-calendar", "use": "command", "title": "Acme calendar",
    "argv": ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", "<repository folder>/examples/programs/acme_calendar.ps1"]
  }]
}
```

The execution policy option applies only to this process. It does not change the machine's policy. An organization policy may still block the script. With PowerShell 7 on Linux or macOS, use `pwsh` and omit `-ExecutionPolicy` and `Bypass`.

```text
python -X utf8 dayplan.py --home "<your folder>" collect --only acme-calendar --days 3650
```

The long window includes the fixture's fixed dates. To use your own export, set `export` in the source entry. This example resolves a relative `export` against the request's `home`. Other programs may use other rules. `examples/programs/acme_chat.py` shows the `rows` reply instead.

## Runner Contract

One file with `TITLE`, `NEEDS` and one of two functions.

| Function | Use it when | Contract |
|---|---|---|
| `command(cfg)` | The model is reached through a program | Returns the command as a list. The prompt arrives on standard input. The answer is what the program prints, or what it writes to the file named by `{out}` in the command. `{timeout}` becomes the limit in seconds |
| `ask(prompt, cfg)` | Anything else, such as an HTTP call | Returns the answer as text |

`cfg` is the runner's entry. `model`, `effort` and `timeout` are the customary fields; a runner may read any other.

`"runner"` may be one entry or a list. A list is tried in order and the first runner that answers wins. A runner that fails, or answers nothing, is skipped and named in the error if all fail.

```json
"runner": [{"use": "llmcall"}, {"use": "claude", "model": "opus"}]
```

What a runner must not do: give the model tools. The model reads other people's chats and mail. Its only way to act is the JSON it returns, which `core/store.py` checks one operation at a time.

Shipped runners: `claude` (Claude Code), `codex` (Codex CLI), `llmcall` (its text mode: no tools, no saved session; `chain` names the lines to try, `model` and `effort` are kept on every line), `command` (any program). `examples/runners/canned.py` shows `ask`.

## Notifier Contract

A notifier carries what cannot wait to the person when no chat session is open. `python dayplan.py beat` runs a `sync` and then gives the text of `news.md` to every entry of `"notify"`:

```json
"notify": [{"use": "toast"}, {"use": "ntfy", "url": "https://ntfy.example.com/a-long-random-topic"}]
```

One file with `TITLE`, `NEEDS` and one function.

| Function | Contract |
|---|---|
| `send(text, cfg, ctx)` | Delivers `text`, a few lines of plain text. Returns nothing. Raises when the person was not told |

`cfg` is the notifier's entry and `ctx` is the same object a source gets.

What `beat` does with the result:

| Outcome | News |
|---|---|
| At least one notifier delivered | Cleared: the person has it |
| None delivered, or `"notify"` is empty | Kept for the chat session, which shows it the next time the person types |

A notifier that is a program uses `"use": "command"`. Standard input is one JSON object with `schema` (`1`), `kind` (`"notify"`), `text`, `home` and `config`. Exit code 0 means the person was told; anything else means not.

Shipped notifiers: `toast` (this computer's screen, Windows), `ntfy` (a push to a phone through an ntfy topic), `command`.

What a notifier must not do: send anything but the text it was given, or send it to anyone but the person whose folder this is.

## Action Contract

An action is something done more than once, kept as one command so that nobody has to work out the steps again. Put a Python file in `<your folder>/actions/`. The first line of its docstring says what it does.

```text
python dayplan.py --home "<your folder>" do                    list the actions
python dayplan.py --home "<your folder>" do <name> [words]     run one
```

It runs as a program of its own with `DAYPLAN_HOME` set, and its exit code is passed on. This repository ships no action. One that sends or pays must keep the check its owner has set for that.

## Outside Tools

A tool that a source depends on, such as a key reader or a database decryptor, is not part of dayplan. Attach it in one of two ways:

- Wrap it in a program that follows "Source Contract: Any Program" and returns `rows` or `text`. The tool stays where it is, in whatever language it is written.
- Write a private Python source in `<your folder>/sources/` that calls it. The path of the tool is a field of that source's entry.

Either way the tool, its keys and its paths stay in your folder. This repository ships no reader for a chat program that keeps an encrypted local database, for that reason.

## New Plugin Checklist

1. Put a Python plug-in in `<your folder>/sources/`, `<your folder>/runners/` or `<your folder>/notifiers/`. An outside program can stay anywhere. Name it through `argv` with `use: command`.
2. Add an entry to `config.json`.
3. `python dayplan.py --home "<your folder>" doctor` shows the configuration and saved source status.
4. `python dayplan.py --home "<your folder>" collect --only <id> --days 2` prints what it reads. Failures appear on standard error. It moves no successful mark and queues no evidence unless `--keep` is given. Sources with `every` still respect their cooldown and record the attempt. `--only` alone does not prevent marks from moving. Plain `collect` advances marks and queues evidence.
5. `python tests/test_plugins.py` still passes.

## Limits

- Tried on Windows only. The contracts use nothing specific to it, but the shipped sources for the phone and for Microsoft To Do do.
- A source has no way to report progress. A slow one holds up the read until it returns or its program times out.
- One contract version. There is no negotiation: a program that answers with another `schema` is refused.
