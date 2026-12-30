# Repository Working Rules

These rules are for editing dayplan. Personal session instructions are in [docs/CODEX.md](docs/CODEX.md).

## Read First

Read `README.md`, `PLUGINS.md`, `dayplan.py`, `core/`, `sources/command.py`, `runners/`, `notifiers/`, `examples/` and `tests/` before editing. For the day plan, the hook, the overlay or the panel, also read `core/day.py`, `docs/PANEL.md` and `docs/CLAUDE_CODE.md`: everything that shows or changes the plan goes through `core/day.py`. Read `README_CN.md` when changing documentation. Keep existing work intact.

## Keep The Contracts Clear

Treat `PLUGINS.md` as the public guide for all four plugin contracts. A person with private readers must be able to attach them without reading core code. Keep private readers, outside tools, keys and personal state out of this repository. Change core code only for a clear bug and keep the fix small.

Keep Python dependencies in the standard library. Only `phone/` needs one more, `cryptography`. Keep examples and fixtures made up. Add new fixtures to `tools/make_fixtures.py` and `.dataclass.json`. The generator must reproduce their bytes exactly.

## Write And Verify

Use plain short sentences and Title Case Markdown headings. Use no en dash or em dash characters, including in Chinese text and code comments. Use no real person, account, email address, phone number, user name or machine path. Use made up names and path placeholders such as `<your folder>`. Keep both READMEs in sync, with natural Chinese.

Keep tests few. Add a check only for a contract bug or a safety gate, in the test file of the part you changed. Use a temporary person's folder for manual trials and remove that folder after the trial.

Run these checks before finishing:

```text
python -X utf8 tools/make_fixtures.py --check
python -X utf8 tests/test_plugins.py
python -X utf8 tests/test_store.py
python -X utf8 tests/test_judgment.py
python -X utf8 tests/test_hook.py
python -X utf8 tests/test_panel.py
python -X utf8 tests/test_money.py
```

Report what changed and the check results.

A change to the prompt, to what the model is shown or to the reminder rule is a change of judgment. Tests cannot tell whether it is better. Play it with `python -X utf8 exam/improve.py try "What changed" "why"`, which asks a model a few hundred times. Never put anything from the exam's questions into the prompt, and never change `exam/goal.md`.

## Boundaries

Commit or push only when the person asks. Run `git config core.hooksPath .githooks` once in a fresh clone: the hooks scan every commit and push for private data, and they need the checkouts named by `git config fleet.guards` and `fleet.style`. Never skip the hooks, change Git configuration beyond that, or edit `.githooks/`. Rename or delete a file only when the task calls for it.
