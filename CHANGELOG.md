# Changelog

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
