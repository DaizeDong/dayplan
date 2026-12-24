# Changelog

## [0.1.0] - 2026-12-24

### Added

- The loop: sources read, evidence is queued on disk, a model judges it against the person's rules, a checker applies the operations to Markdown lists, and one line of news is kept for the chat session.
- Three kinds of plug-ins with a written contract (`PLUGINS.md`, contract version 1): sources as Python files, runners as Python files, and any program through a JSON exchange on standard input and output.
- Plug-ins in the person's own folder are found before the shared ones, so private readers stay out of this repository.
- `"runner"` accepts a list that is tried in order.
- Sources: `gmail`, `telegram`, `mstodo`, `reminders_github`, `github_notifications`, `android_phone`, `openreview`, `health_connect`, `folder`, `command`.
- Runners: `claude`, `codex`, `llmcall`, `command`.
- A made up profile (`profiles/demo`) and `tests/run_demo.py` to run the whole loop with a real model.
