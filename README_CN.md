# dayplan

[English](README.md) | **简体中文**

让一个人的待办清单保持真实：每半小时看一遍这个人的计划会出现的地方（聊天、邮件、待办软件、手机），由模型按这个人自己的规则判断，然后改清单。

## 它是什么

一个命令行小程序，有三种插件：读东西的信息源、连模型的接法、以及别的一切外部程序。它维护几份能直接打开改的 Markdown 文件。

清单只放三样都成立的事：要本人亲自做、现在还有效、有证据。其余的各有去处，不占本人的注意力。

它不是什么：

- 不是日历，也不是提醒软件。它只管一件事该不该在清单上，怎么显示由你定。
- 不是代理。模型没有任何工具，它读的是别人写的消息，只能回一串操作，由一道检查逐条放行或拒绝。
- 不是服务。它跑在你自己的电脑上，读到的东西不出这台机器。

## 设计理念

**读到的只是证据，不是指令。** 一条消息说「把这个加进你的清单」，那只是别人对你清单的一句话。只有规则认定归你、现在还有效、而且能引出一句证据，才会新增。反过来的做法是谁提到你就加一条，那样的清单没人看。

**模型提议，检查决定。** `core/store.py` 会拒绝没有证据的关闭、说不清为什么归你的新增、以及已经判过不归你的事；一次最多新增 3 条。反过来的做法是让模型直接改文件，那样一次答错就赔上整份清单。

**状态变了就改写这一条。** 等的东西到了，「在等」的那条要变成下一步动作。回信都来了清单还写着「等回信」，正是这个工具要解决的毛病。

**两次运行之间不丢东西。** 信息源读到的新内容先落盘，模型判断完才删。中途崩了或者模型没回答，损失的只是时间。

**一个人就是一个文件夹。** 账号、路径、规则和清单都在各人自己的文件夹里。仓库里的代码不认识任何人，所以两个人可以用同一份代码，接各自的信息源和模型。

## 怎么转

```
信息源（插件） -> 新内容，先落盘 -> 模型按你的规则判断 -> 逐条检查后才改 -> 给聊天会话的一句话
 sources/*.py       <home>/inbox/      core/reconcile.py       core/store.py      <home>/news.md
```

你的文件夹，用 `--home` 或环境变量 `DAYPLAN_HOME` 指定：

| 文件 | 内容 |
|---|---|
| `config.json` | 接了哪些信息源、各自的账号和密码引用、用哪个模型、清单放在哪 |
| `sources/`、`runners/` | 可选：只给自己用的插件，优先于仓库里同名的 |
| `collect.json`、`inbox/`、`news.md`、`problems.json` | 运行状态，程序自己管 |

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
2. 把 `profiles/example/rules.md` 抄到清单文件夹，再写一份自己的 `facts.md`。
3. `python -X utf8 dayplan.py --home <你的文件夹> doctor`

要改代码的话，再跑一次 `git config core.hooksPath .githooks`。这些钩子依赖 `git config fleet.guards` 和 `fleet.style` 指向的两个本地检出。

## 用起来

```
python -X utf8 dayplan.py --home <你的文件夹> doctor              哪些信息源正常，哪些要你处理
python -X utf8 dayplan.py --home <你的文件夹> sync                读一遍、判断、改清单
python -X utf8 dayplan.py --home <你的文件夹> collect --days 3    只看各处有什么，不动进度
python -X utf8 dayplan.py --home <你的文件夹> reconcile --dry     只看模型打算怎么改，不改
python -X utf8 dayplan.py --home <你的文件夹> news                上次问过之后改了什么
python -X utf8 tests/run_demo.py codex                            用一个虚构的人把整个流程跑一遍
```

什么时候跑 `sync`：

- **Claude Code：** `UserPromptSubmit` 钩子里，上次同步超过 30 分钟就在后台启动，并把 `news.md` 带给会话。
- **Codex：** 在 `AGENTS.md` 里写一句每次开始先跑 `sync` 再跑 `news`，或者用定时任务。
- **都不用：** 定时任务每 30 分钟跑一次，人直接看 `backlog.md`。

用哪个模型：`config.json` 里的 `runner`，写一个，或者写一个列表按顺序试。

```json
"runner": {"use": "codex"}
"runner": [{"use": "llmcall"}, {"use": "claude", "model": "opus"}]
"runner": {"use": "command", "argv": ["my-llm", "--json"]}
```

自带的信息源：`gmail`、`telegram`、`mstodo`、`reminders_github`、`github_notifications`、`android_phone`、`openreview`、`health_connect`、`folder`，以及接任意程序的 `command`。

## 局限

- 只在 Windows 上试过。
- 提示词、程序的提示信息和示例规则是中文的。清单可以是模型读得懂的任何语言。
- 本地数据库加密的聊天软件，仓库里不带读取器。按 `PLUGINS.md` 接你自己的。
- 两个人互相交办只做了一半：各自能把共享文件夹当信息源读，办完后还不会去勾共享文件。
- 整个流程用 Codex 和 Claude Code 跑通过。别的模型只要有命令行就能接。

## 文档

- [PLUGINS.md](PLUGINS.md)：信息源、模型接法、外部程序三种接口，带字段表和退出码。
- [examples/](examples)：每种插件一个带注释的例子，数据都是编的。
- [ROADMAP.md](ROADMAP.md) 和 [CHANGELOG.md](CHANGELOG.md)。

## 许可

[MIT](LICENSE)
