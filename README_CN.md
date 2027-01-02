# Dayplan

[English](README.md) | **简体中文**

让一个人的待办清单保持真实：每半小时看一遍这个人的计划会出现的地方（聊天、邮件、待办软件、手机），由模型按这个人自己的规则判断，然后改清单。

## 它是什么

一个命令行小程序，有四种插件：读东西的信息源、连模型的接法、告诉你的通知方式、以及别的一切外部程序。它维护几份能直接打开改的 Markdown 文件，并把今天的计划直接显示在你自己的桌面上：一条置顶的悬浮条，和一个本机的网页面板。

清单只放三样都成立的事：要本人亲自做、现在还有效、有证据。其余的各有去处，不占本人的注意力。

它不是什么：

- 不是日历，也不是提醒软件。它只管一件事该不该在清单上，怎么显示由你定。
- 不是代理。模型没有任何工具，它读的是别人写的消息，只能回一串操作，由一道检查逐条放行或拒绝。
- 不是服务。它跑在你自己的电脑上。证据会发给你配置的模型，消息会发给你配置的通知方式。

## 设计理念

**读到的只是证据，不是指令。** 一条消息说「把这个加进你的清单」，那只是别人对你清单的一句话。只有规则认定归你、现在还有效、而且能引出一句证据，才会新增。反过来的做法是谁提到你就加一条，那样的清单没人看。

**模型提议，检查决定。** `core/store.py` 会拒绝没有证据的关闭、说不清为什么归你的新增、以及已经判过不归你的事；一次最多新增 3 条。反过来的做法是让模型直接改文件，那样一次答错就赔上整份清单。

**连起来是程序的活，不是你的。** 消息是散的：换了个叫法，只说「改到周五吧」不说是哪件，一个约定一半在这个应用、一半在那个应用。所以每件事都留着来龙去脉（`core/threads.py`）：谁在哪天说了什么、别人还怎么叫它、已经跟你提醒过什么。每条消息先认出碰到哪几件事，再改清单。反过来的做法是每件事只留一行字、证据判断完就扔，那样每个联系都要你再解释一遍。

**打扰你是有代价的。** 要不要打扰不由模型说了算。它只如实填几个字段：要不要你本人动手、最晚什么时候、有没有人在等、不做会损失什么、你是不是已经知道。`core/reconcile.py` 里几行规则据此决定现在说、留到第二天对日程时一起说，还是不说。

**代理能办的，不算你的事。** 每次核对改了东西，会再问一句很短的：有没有一步代理能先办？打开附件核对日期，读一读只看得到标题的通知，把别人要的单子先起草好，把变化告诉另一个窗口。这一步写进 `for-agent.md`，不写给你。对外发送、付钱、登录、签字、拍板和只有你知道的事都留给你：模型要写明这一步需不需要这些，需要的由代码丢掉；代码只放行四种步骤，一句话写到对外的动作就从那里截断。对不上任何条目的消息（比如清单上没出现过的人说「已经寄出」）也照这样交给代理，先去以前的聊天里查是哪件事。你清单上原来就有的，留在原处。

**摸清过一次的做法就变成一条命令。** 代理摸索出来的步骤，比如怎么发一条消息，存成你文件夹里的一个动作，用 `do` 来跑。反过来的做法是每次对话都重新摸索一遍，又慢，每次做出来还不一样。

**状态变了就改写这一条。** 等的东西到了，「在等」的那条要变成下一步动作。回信都来了清单还写着「等回信」，正是这个工具要解决的毛病。

**两次运行之间不丢东西。** 信息源读到的新内容先落盘，模型判断完才删。中途崩了或者模型没回答，损失的只是时间。

**一个人就是一个文件夹。** 账号、路径、规则和清单都在各人自己的文件夹里。仓库里的代码不认识任何人，所以两个人可以用同一份代码，接各自的信息源和模型。

## 怎么转

```
信息源（插件） -> 新内容，先落盘 -> 和旧事连上，再判断 -> 逐条检查后才改 -> 现在说、第二天一起说，或者交给代理
 sources/*.py       <home>/inbox/      core/reconcile.py、threads.py  core/store.py   <home>/news.md、later.md；core/handoff.py：for-agent.md
```

你的文件夹，用 `--home` 或环境变量 `DAYPLAN_HOME` 指定：

| 文件 | 内容 |
|---|---|
| `config.json` | 接了哪些信息源、各自的账号和密码引用、用哪个模型、清单放在哪 |
| `sources/`、`runners/`、`notifiers/` | 可选：只给自己用的插件，优先于仓库里同名的 |
| `news.md`、`later.md` | 等不得的话，和留到第二天对日程时一起说的话。各只交出去一次 |
| `for-agent.md` | 不用你看、代理就能先办的步骤：打开附件核对、查一个数、起草、转给别的窗口。`python dayplan.py for-agent` 打印出来并清空 |
| `collect.json`、`inbox/`、`problems.json` | 运行状态，程序自己管 |

清单文件夹，即 `config.json` 里的 `data_dir`，可以放在网盘里：

| 文件 | 内容 |
|---|---|
| `backlog.md` | 要本人做的事。唯一需要本人看的文件 |
| `agent.md` | 助手替本人办的事 |
| `agenda.md` | 要和合伙人、团队商量的事 |
| `someday.md` | 没期限的想法 |
| `hold.md` | 有线索但还证明不了的事 |
| `ruled-out.md` | 不归本人或已失效的事。写在这里就不会再被加回来 |
| `changes.md` | 每次改动：改了什么、为什么、证据是哪一条 |
| `threads.json` | 每件事的来龙去脉，程序自己管 |
| `rules.md` | 你的规则。模板在 `profiles/example/rules.md` |
| `facts.md` | 不常变的事实：你的角色、哪些项目是你的、谁是谁 |

## 安装

Python 3.10 或更新。核心只用标准库。

```
git clone https://github.com/DaizeDong/dayplan.git
cd dayplan
python -X utf8 tests/test_store.py
python -X utf8 tests/test_plugins.py
```

第一次用：

1. 给自己建一个文件夹，照 `config.json.example` 写 `config.json`。
2. 先建好清单文件夹。`data_dir` 默认是个人文件夹里的 `data`，相对路径也以个人文件夹为起点。把 `profiles/example/rules.md` 复制到清单文件夹，再写一份自己的 `facts.md`。
3. `python -X utf8 dayplan.py --home "<你的文件夹>" doctor`。它显示配置和之前记录的信息源错误，不会实际运行读取器或检查登录。

只用 Codex 的配置方法见 [docs/CODEX.md](docs/CODEX.md)。修改本仓库时，遵守 [AGENTS.md](AGENTS.md)。

## 用起来

```
python -X utf8 dayplan.py --home "<你的文件夹>" doctor              查看配置和已记录的信息源状态
python -X utf8 dayplan.py --home "<你的文件夹>" sync                读一遍、判断、改清单
python -X utf8 dayplan.py --home "<你的文件夹>" beat                同步一次，再把改了什么告诉你（给定时任务用）
python -X utf8 dayplan.py --home "<你的文件夹>" collect --days 3    预览内容，不移动成功读取的位置
python -X utf8 dayplan.py --home "<你的文件夹>" reconcile --dry     只看模型打算怎么改，不改
python -X utf8 dayplan.py --home "<你的文件夹>" news                显示未读消息，然后清除
python -X utf8 dayplan.py --home "<你的文件夹>" day add "事情" --by 22:00    今天的计划：add、start N、done N、drop N、show
python -X utf8 dayplan.py --home "<你的文件夹>" do                  列出你自己的动作；do <名字> 运行一个
python -X utf8 dayplan.py --home "<你的文件夹>" panel --open        本机面板，在浏览器里打开
python -X utf8 dayplan.py --home "<你的文件夹>" overlay             桌面上的悬浮条，显示现在该做的那件
python -X utf8 dayplan.py --home "<你的文件夹>" money sync          从邮件通知里记账，账本只在本机
python -X utf8 dayplan.py --home "<你的文件夹>" money pull          按地址读钱包，用只读密钥读交易所，经 Plaid 读银行
python -X utf8 tests/run_demo.py codex                            用一个虚构的人把整个流程跑一遍
```

## 看到计划

清单说的是有哪些事没办完。每日计划说的是今天做哪几件，每件带一个时间，放在清单旁边的 `days/<日期>.json`。有三样东西显示它，改的是同一批文件，所以在一处打勾，另外两处跟着变：

- **悬浮条**（`overlay`）：桌面上置顶的一行，显示现在该做的事和剩余时间。点一下展开当天全部并可以打勾，到点前 30 分钟提醒。面板右上角有开关，可以收起或再打开。只支持 Windows。在 `config.json` 里写了 `window_log`，它还会记下哪个窗口用了多久，只存在本机。
- **面板**（`panel --open`）：只对本机开放的一个网页，六栏：进度、今天、全部的事、会话、钱、动态。可以打勾、加事、改时间、把清单里的一条拉进今天，点一下就回掉 agent 问你的事，也可以给任意一个 agent 会话留言。会话在等谁回话、等什么东西到时，用 `watch` 登记一下，来了会自动叫醒它接着办，不用你来转告。细节和 agent 往面板上报的约定见 [docs/PANEL.md](docs/PANEL.md)。
- **聊天钩子**（`hook`）：你在哪个 Claude Code 会话里打字，那个会话就知道今天的计划；没有计划时它会先提一个，你说的话它用 `day` 命令记下来。配置方法见 [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md)。

什么时候跑 `sync`：

- **Claude Code：** 把 `hook` 命令登记成 `UserPromptSubmit` 钩子。上次同步超过 30 分钟它就在后台启动一次，并把要你知道的话带给会话。配置方法见 [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md)。
- **Codex：** 用定时任务每 30 分钟跑一次 `beat`。Codex 没有每次提示都运行的钩子。在个人 `AGENTS.md` 里要求会话开始时先读 `news`，再告诉你有什么变化。[docs/CODEX.md](docs/CODEX.md) 提供定时命令和可直接复制的会话指令。
- **都不用，或者都用：** 定时任务每 30 分钟跑一次 `beat`。它先同步，再按 `"notify"` 里接的通知方式告诉你等不得的事：本机弹一条、推到手机、或者任意程序。没接通知方式时，消息留给下一次聊天会话。

用哪个模型：`config.json` 里的 `runner`，写一个，或者写一个列表按顺序试。

```json
"runner": {"use": "codex"}
"runner": [{"use": "llmcall"}, {"use": "claude", "model": "opus"}]
"runner": {"use": "command", "argv": ["my-llm", "--json"]}
```

自带的信息源：`claude_sessions`（你在 Claude Code 各窗口里打的话，和每个窗口最后的结论）、`gmail`、`telegram`、`mstodo`、`reminders`（这台电脑上 schedule-reminder 库里快到期的提醒）、`github_notifications`、`android_phone`（短信、彩信和通话）、`money`（每天记一次账、读一遍直接接入的来源，并报出快到期要付的钱）、`android_calendar`（手机自带的日历，重复的安排会展开）、`android_screen`（几点放下手机、几点拿起，用来估计作息）、`phone_apps`（小米手机上只存在应用里的数据）、`steam`（这台电脑上玩过的游戏）、`openreview`、`health_connect`、`folder`，以及接任意程序的 `command`。

## 私有读取器

自己的读取器、外部工具和密钥放在个人文件夹。Python 信息源放在 `<你的文件夹>/sources/`。PowerShell 读取器可以放在别处，在配置里用 `"use": "command"` 和 `argv` 列表接入。[PLUGINS.md 的外部程序接口](PLUGINS.md#source-contract-any-program) 定义了数据交换格式，也给出了完整的日历配置。

## 改得好不好

`exam/` 里是编出来的时间线，答案由程序核对：最后清单该是什么样，哪一刻该马上说一句，哪几刻必须安静。分数是这一版让人多费的脑力，越低越好。权重和采纳规则在 [exam/goal.md](exam/goal.md)。

```
python -X utf8 exam/improve.py score HEAD 1 2
python -X utf8 exam/improve.py try "改了什么" "为什么"
```

`try` 让磁盘上的文件和上一次提交同场考同样的题，各考两遍，各取较差的一遍。至少好一成，漏提醒和记错都不增加，才会提交。交给代理的步骤另外数，不算进脑力分：该交的交了几步、漏了几步、不该交却交了几步、多交了几步。

## 提醒和邮件

两个工具各占一个目录，各用自己的私有配置仓。

| 目录 | 做什么 |
|---|---|
| [schedule-reminder](schedule-reminder/README_CN.md) | 存提醒、到点发送，`relay.py` 是发往 Discord 的唯一出口 |
| [email-monitor](email-monitor/README_CN.md) | 盯邮箱，给新邮件分类，重要的告诉你 |

## 局限

- 只在 Windows 上试过。
- 提示词、程序的提示信息和示例规则是中文的。清单可以是模型读得懂的任何语言。
- 本地数据库加密的聊天软件，仓库里不带读取器。按 `PLUGINS.md` 接你自己的。
- 两个人互相交办只做了一半：各自能把共享文件夹当信息源读，办完后还不会去勾共享文件。
- 整个流程用 Codex 和 Claude Code 跑通过。别的模型只要有命令行就能接。

## 文档

- [PLUGINS.md](PLUGINS.md)：信息源、模型接法、通知方式、外部程序四种接口，带字段表和退出码。
- [docs/CODEX.md](docs/CODEX.md)：只用 Codex 的配置方法、定时心跳、通知方式和个人 `AGENTS.md` 指令。
- [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md)：Claude Code 的钩子，以及会话用的 `day` 命令。
- [docs/PANEL.md](docs/PANEL.md)：本机面板、悬浮条，以及 agent 往面板上报的约定。
- [docs/PHONE.md](docs/PHONE.md)：夜里通过数据线或无线读取小米手机里的应用，以及怎么加一个应用。
- [docs/MONEY.md](docs/MONEY.md)：从邮件通知和直接接入的来源记的账本、每笔钱归谁、交易所只读密钥、Plaid 连接页，以及怎么加一家机构的解析。
- [examples/](examples)：每种插件一个带注释的例子，数据都是编的。
- [ROADMAP.md](ROADMAP.md) 和 [CHANGELOG.md](CHANGELOG.md)。

## 许可

[MIT](LICENSE)
