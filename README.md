# email-monitor

<!-- generated:languages -->
**English** | [简体中文](README_CN.md)
<!-- /generated:languages -->

Monitor Gmail with Claude Code, get Discord alerts for important new mail, and draft replies for review.

<!-- generated:badges -->
[![Claude Code: Skill](https://img.shields.io/badge/Claude%20Code-Skill-D97757)](https://docs.claude.com/en/docs/claude-code/skills)
[![Version: v3.2.0](https://img.shields.io/badge/Version-v3.2.0-blue)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Config Schema: v2](https://img.shields.io/badge/Config%20Schema-v2-informational)](CONFIG.md)
[![Built with: skill-smith](https://img.shields.io/badge/Built%20with-skill--smith-blueviolet)](https://github.com/DaizeDong/skill-smith)
<!-- /generated:badges -->

## How It Works

If you watch several Gmail inboxes, the scheduled task checks each one every five minutes over IMAP
without marking messages as read. When a message meets your alert rules, the configured Discord
relay delivers a short summary with recognized addresses and links removed. When you want to reply,
ask Claude to prepare a Gmail draft in your chosen language with your signature. You review and send it.

<p align="center">
  <a href="docs/diagrams/workflow-en.png"><img src="docs/diagrams/workflow-en.png" width="760" alt="Email workflow: read and classify mail, save private intents, apply enabled actions, and confirm or reconcile; the caller drafts replies for manual sending."></a>
</p>

You can also enable topic labels or archive low-priority mail. With schedule-reminder installed,
the monitor can track follow-up tasks and deliver a daily summary.

Default agent classification sends sender, subject and up to 12,000 body characters through the
installed `llmcall` routing policy, which may use external providers. For local-only processing set
`runtime.local_only=true`, `classifier.mode="heuristic"` and `topic_labeling.enabled=false`.

The [skill instructions](skills/email-monitor/SKILL.md) cover the triage rules and reply workflow.

## Alternatives

<!-- generated:comparison -->
| Project | When It Checks Mail | What You Review |
|---|---|---|
| **[email-monitor](skills/email-monitor/SKILL.md)** | The scheduled task checks one or more Gmail inboxes over IMAP every five minutes | Discord alerts for selected priorities. Ask the calling session for a Gmail draft to review. |
| [Claude Email Assistant](https://github.com/marian-kamenistak/claude-email-assistant#how-it-works) | A macOS job runs on weekday mornings using the Google Workspace CLI | Prepares Gmail drafts for review and blocks calendar time to work through the inbox. |
| [email-triage](https://github.com/ai-orchestrators/email-triage#what-you-get-after-one-setup-run) | Setup generates an on-demand skill for each Gmail or Outlook mailbox | Groups mail by urgency and drafts replies for categories you select at setup. |
| [Claude Inbox Zero](https://github.com/claireknorth/claude-inbox-zero#what-it-does) | Uses Claude’s Gmail connector on demand or with an optional schedule | Summarizes threads and drafts replies in your voice. A weekly review compares drafts with sent mail. |

Project documentation checked on 2026-12-06.

- With the shipped example rules, the offline classifier returned `ACTION` for the VIP sender, `URGENT` for the sender with an override, and `NOISE` for the newsletter sender. All three inputs were synthetic. (2026-12-06, [evidence](rules.json.example))
<!-- /generated:comparison -->

## Install

Use the first command in Claude Code 2.1.275 or later, or the second in a terminal.

<!-- generated:install -->
```text
/plugin install email-monitor --marketplace DaizeDong/email-monitor
```

```bash
npx skills add DaizeDong/email-monitor
```
<!-- /generated:install -->

To run the monitor, you need Python 3.11 or later, a local fleet-guards checkout and access to
llmcall. From the repository root, install the dependencies in the interpreter that runs the monitor.

```bash
python -m pip install -e "$(git config --get fleet.guards)"
python -m pip install -r requirements.txt
```

The `llmcall` Git dependency needs authorized repository access. If your host supplies an approved
llmcall wheel, you can use it in place of that dependency. Install the wheel, `jsonschema>=4.17`
and, on Windows, `tzdata`. The package named `llmcall` on PyPI belongs to a different project.

Then create a PRIVATE companion repository for accounts, rules, templates and runtime state, point
`EMAIL_MONITOR_CONFIG` at it, and initialize it with `config_cli.py init`; [CONFIG.md](CONFIG.md)
describes every setting and the setup and upgrade steps, and [DATA.md](DATA.md) covers keeping,
moving and restoring the companion. A dry tick plans actions without applying them (it still reads
and classifies mail through your routing policy):

```bash
python skills/email-monitor/scripts/config_cli.py init --config-dir <companion>
python skills/email-monitor/scripts/em_tick.py --config-dir <companion> --dry
```

[automation/tasks.json](automation/tasks.json) declares the `EmailMonitorTick` heartbeat and the
opt-in `EmailClassificationReview`, for a task registration tool that reads the manifest.

## Limitations

- The monitor watches new Gmail messages over IMAP. For bulk changes to older mail, use
  `skills/email-monitor/scripts/gmail-imap-label.py` directly.
- Classification quality, alert delivery and unattended scheduling are not guaranteed; verify them on
  a controlled mailbox before registering the task.
- Reply prose comes from the calling session, whose model routing needs its own review.

## Documentation

<!-- generated:docs -->
- [CONFIG.md](CONFIG.md)
- [DATA.md](DATA.md)
- [PHILOSOPHY.md](PHILOSOPHY.md)
- [ROADMAP.md](ROADMAP.md)
<!-- /generated:docs -->

## Acknowledgements and Citation

Built with [skill-smith](https://github.com/DaizeDong/skill-smith) (MIT); email-monitor keeps its own [LICENSE](LICENSE). To cite email-monitor, use [CITATION.cff](CITATION.cff) ("Cite this repository" on GitHub).
