# email-monitor

<!-- generated:languages -->
[English](README.md) | **简体中文**
<!-- /generated:languages -->

用 Claude Code 盯着 Gmail 收件箱，重要邮件通过 Discord 提醒你。需要回信时，可以让 Claude 写好草稿供你审阅。

<!-- generated:badges -->
[![Claude Code: Skill](https://img.shields.io/badge/Claude%20Code-Skill-D97757)](https://docs.claude.com/en/docs/claude-code/skills)
[![Version: v3.1.2](https://img.shields.io/badge/Version-v3.1.2-blue)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Config Schema: v2](https://img.shields.io/badge/Config%20Schema-v2-informational)](CONFIG.md)
[![Built with: skill-smith](https://img.shields.io/badge/Built%20with-skill--smith-blueviolet)](https://github.com/DaizeDong/skill-smith)
<!-- /generated:badges -->

## 工作方式

如果你要同时照看几个 Gmail 邮箱，定时任务会每五分钟通过 IMAP 检查一次，未读邮件仍然是未读。遇到符合提醒规则的邮件，配置好的 Discord 通知服务会发来一条简短摘要，去掉识别出的邮箱地址和链接。需要回信时，让 Claude 按你选的语言和签名写一封 Gmail 草稿，你看过后再发送。

<p align="center">
  <a href="docs/diagrams/workflow-en.png"><img src="docs/diagrams/workflow-en.png" width="760" alt="邮件流程：读取并分类邮件，保存私有意图，执行已开启的动作，再确认或对账；回复由调用方起草，手动发送。"></a>
</p>

你也可以让它按主题打标签，或把不重要的邮件归档。装了 schedule-reminder，还可以跟踪邮件里的待办事项，每天收一份摘要。

默认的 agent 分类会把发件人、标题和最多 12,000 个正文字符交给已安装的 `llmcall` 路由策略，可能会走外部模型。只想在本地处理的话，设 `runtime.local_only=true`、`classifier.mode="heuristic"` 和 `topic_labeling.enabled=false`。

邮件怎么分类、回复怎么起草，见[技能说明](skills/email-monitor/SKILL.md)。

## 同类项目

<!-- generated:comparison -->
| 项目 | 什么时候检查邮件 | 你会看到什么 |
|---|---|---|
| **[email-monitor](skills/email-monitor/SKILL.md)** | 定时任务每五分钟通过 IMAP 检查一个或多个 Gmail 收件箱 | 指定优先级的邮件会触发 Discord 提醒。需要回复时，可以让当前会话起草，供你审阅。 |
| [Claude Email Assistant](https://github.com/marian-kamenistak/claude-email-assistant#how-it-works) | macOS 定时任务在工作日早晨通过 Google Workspace CLI 检查邮箱 | 准备 Gmail 回复草稿，并在日历上留出处理邮件的时间。 |
| [email-triage](https://github.com/ai-orchestrators/email-triage#what-you-get-after-one-setup-run) | 为每个 Gmail 或 Outlook 邮箱生成一个可按需运行的分拣技能 | 按紧急程度汇总邮件，只为设置时选定的类别起草回复。 |
| [Claude Inbox Zero](https://github.com/claireknorth/claude-inbox-zero#what-it-does) | 通过 Claude 的 Gmail 连接器按需检查，也可以设置定时任务 | 汇总会话，按你的口吻起草回复，每周对照草稿和实际发出的邮件。 |

资料核对日期为 2026-12-06，项目链接指向各自的说明。

- 用仓库自带的示例规则离线分类，三个合成发件人分别得到以下结果：VIP 为 `ACTION`，单独指定优先级的发件人为 `URGENT`，订阅邮件的发件人为 `NOISE`。 (2026-12-06, [证据](rules.json.example))
<!-- /generated:comparison -->

## 安装

第一条命令在 Claude Code 2.1.275 或更高版本中运行，第二条可以直接在终端运行，任选其一。

<!-- generated:install -->
```text
/plugin install email-monitor --marketplace DaizeDong/email-monitor
```

```bash
npx skills add DaizeDong/email-monitor
```
<!-- /generated:install -->

运行监控需要 Python 3.11 或更高版本、本地的 fleet-guards 仓库，以及 llmcall 的访问权限。在仓库根目录运行以下命令，把依赖装进定时任务使用的解释器。

```bash
python -m pip install -e "$(git config --get fleet.guards)"
python -m pip install -r requirements.txt
```

`llmcall` 的 Git 仓库需要访问权限。如果你的环境提供了核准过的 llmcall wheel，可以用它替代这项 Git 依赖。安装 wheel 时，还要装好 `jsonschema>=4.17`，Windows 上另需 `tzdata`。PyPI 上同名的 `llmcall` 属于另一个项目。

接着建一个私有（PRIVATE）伴生仓，用来放账号、规则、模板和运行状态，把 `EMAIL_MONITOR_CONFIG` 指向它，再用 `config_cli.py init` 初始化。每个配置项以及初始化和升级步骤见 [CONFIG.md](CONFIG.md)，伴生仓怎么保留、迁移和恢复见 [DATA.md](DATA.md)。试跑（dry tick）只规划动作、不实际执行，但仍会读邮件，并按你的路由策略做分类：

```bash
python skills/email-monitor/scripts/config_cli.py init --config-dir <companion>
python skills/email-monitor/scripts/em_tick.py --config-dir <companion> --dry
```

[automation/tasks.json](automation/tasks.json) 声明了心跳任务 `EmailMonitorTick` 和需要手动开启的 `EmailClassificationReview`，供读取这份清单的任务注册工具使用。

## 局限

- 只监控通过 IMAP 读取的 Gmail 新邮件。批量整理旧邮件可以直接用 `skills/email-monitor/scripts/gmail-imap-label.py`。
- 分类质量、提醒送达和无人值守的定时运行都不打包票；注册任务之前，先在一个可控的邮箱上验证一遍。
- 回复正文来自调用它的会话，那边的模型路由要单独审。

## 文档

<!-- generated:docs -->
- [CONFIG.md](CONFIG.md)（英文）
- [DATA.md](DATA.md)（英文）
- [PHILOSOPHY.md](PHILOSOPHY.md)（英文）
- [ROADMAP.md](ROADMAP.md)（英文）
<!-- /generated:docs -->

## 致谢与引用

本仓库用 [skill-smith](https://github.com/DaizeDong/skill-smith)（MIT）构建，email-monitor 使用自己的 [LICENSE](LICENSE)。引用 email-monitor 请用 [CITATION.cff](CITATION.cff)（GitHub 上的 "Cite this repository"）。
