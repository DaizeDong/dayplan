# Repository Working Rules

These rules are for editing dayplan. Personal session instructions are in [docs/CODEX.md](docs/CODEX.md).

## Read First

Read `README.md`, `PLUGINS.md`, `dayplan.py`, `core/`, `sources/command.py`, `runners/`, `notifiers/`, `examples/` and `tests/` before editing. Read `README_CN.md` when changing documentation. Keep existing work intact.

## Keep The Contracts Clear

Treat `PLUGINS.md` as the public guide for all four plugin contracts. A person with private readers must be able to attach them without reading core code. Keep private readers, outside tools, keys and personal state out of this repository. Change core code only for a clear bug and keep the fix small.

Keep Python dependencies in the standard library. Keep examples and fixtures made up. Add new fixtures to `tools/make_fixtures.py` and `.dataclass.json`. The generator must reproduce their bytes exactly.

## Write And Verify

Use plain short sentences and Title Case Markdown headings. Use no en dash or em dash characters, including in Chinese text and code comments. Use no real person, account, email address, phone number, user name or machine path. Use made up names and path placeholders such as `<your folder>`. Keep both READMEs in sync, with natural Chinese.

Keep tests few. Add a check only for a contract bug or a safety gate, in `tests/test_plugins.py` or `tests/test_store.py`. Use a temporary person's folder for manual trials and remove that folder after the trial.

Run these checks before finishing:

```text
python -X utf8 tools/make_fixtures.py --check
python -X utf8 tests/test_plugins.py
python -X utf8 tests/test_store.py
```

Report what changed and the check results.

## Boundaries

Commit or push only when the person asks. Run `git config core.hooksPath .githooks` once in a fresh clone: the hooks scan every commit and push for private data, and they need the checkouts named by `git config fleet.guards` and `fleet.style`. Never skip the hooks, change Git configuration beyond that, or edit `.githooks/`. Rename or delete a file only when the task calls for it.
