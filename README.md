# agent-efficiency

**Codex Skill · 4.3.1** ｜ [技能说明](SKILL.md) · [更新记录](CHANGELOG.md) · [回归测试](test_gate.py)

在 Codex 中按任务规模安排工作。简单问答直接处理，复杂任务先计划、再执行，交付前核对产物。可选的本地 MCP 服务和钩子负责记录项目用量、限制重复派工，并在接续工作时复用已有结果。

## 工作方式

- **费用估算**　按模型和每次请求的输入长度，分别计算普通输入、缓存读写和输出。20 万输入时提示减量，25 万时提示评估压缩或交接，超过 27.2 万时按长上下文档估算。
- **派工和收尾**　子任务使用独立上下文，按历史用量预留费用。首批至多两项，子 Agent、独立模型终端和返工合计至多两项在途。默认把 70% 用于执行，15% 用于修复复测，15% 用于保存验收。
- **恢复和验收**　保存任务依赖、完成回执和文件摘要。只接续同目录下目标相同且尚未全部验收的计划。接续时核对产物并合并用量。已结项后的新任务单独计量。

## 费用复核与增派

主会话按独立的参考费用定期复核。基准沿用一个主任务的执行段估算，按当前模型和服务档，以 36 次、每次 6 万输入（其中 5.8 万缓存）和 1000 输出估价。这些数字只用于换算参考费用。主会话达到参考金额时，钩子从当前受检查的调用开始自动调整策略。提高项目预算或增加派工数量不会抬高这条线，复核也不会自动加钱或换模型。

本地钩子根据用量回执列出主会话和外派的费用、返工、预留、项目最大费用项及处理建议。`plan_status.cost_audit` 可单独核对主会话用量。缓存读取占比高时先合并检查、缩短上下文。回执缺失时先查预留。费用分布说明开销来自哪里，不能单凭它判断某次工作是否必要。

`plan_status.cost_strategy` 显示执行状态。已启动的任务继续运行，已有项目预算与用户指定上限始终有效。

| 状态 | 自动执行的措施 |
| --- | --- |
| normal | 常规执行，最多两项外派在途。 |
| economy | 主会话达到参考费用后，新增派工和返工共用一个在途名额。同一命令连续失败两次后停止原样重试。同一进度阶段内不重复读取未变化的文件。 |
| verify | 进入精简执行或最近一次有效进度后，主会话又花费半个参考金额仍无新证据，暂停外部工具探索和新增派工。保留本地编辑、保存、测试和验收。提交带新文件的 `checkpoint` 或验收一项成果后回到 economy。单纯查状态、重报计划或跨轮接续不会解除核验。 |

精简执行和核验期间，支持 [PreToolUse 输入改写](https://developers.openai.com/codex/hooks/) 的宿主会把单独的 `cat 文件名` 大文本查看改为标有省略提示的首尾预览。仅处理大于 16 KiB 的常见日志、文本和源代码文件，读取前 4096 和后 2048 字节。保留原文件和当前模型。管道、重定向、脚本组合、符号链接、`AGENTS.md` 和 `SKILL.md` 不改写。完整内容用 `cat -- 文件名`，精确定位用 `sed` 或 `rg`。钩子不能缩减已发送的上下文或改变已经产生的费用。

第 3 项及以后的新增派工需要有已验收并结算的前序成果。每多放行一项，至少要多验收一项。用现有 `checkpoint` 提交新的本地复核证据，`progress` 按“派工复核 任务ID 增派理由”填写，说明已有结果和增派收益。原 Agent 返工仍受并发、费用和返工次数约束。单个计划最多启动 15 项外派。

## 主动提醒

主会话达到独立复核线的 80% 时提前告知。切入精简执行、转入本地核验、恢复精简执行、项目用量达到 70%、85% 或上限，以及首次因在途名额或增派复核而拦下额外派工时也会提醒。以实际工具检查点为准，一次跨过多档时合并提示。已验收的计划和子任务不重复发出提醒。

钩子通过 [Codex 的 systemMessage](https://developers.openai.com/codex/hooks/) 输出警告，宿主可在界面或事件流呈现。同时提示主会话主动在当前对话说明变化。去重状态随计划接续。提醒本身不调用额外模型，不弹出系统窗口，不更改预算或审批结果。

## 安装与自检

适用于 macOS 上支持 MCP 和钩子的 Codex 环境。脚本使用 Python 3.11 或更高版本，建议用独立的 Python 环境。已有同名技能时先备份。

```sh
git clone https://github.com/xhc144/agent-efficiency.git ~/.codex/skills/agent-efficiency
cd ~/.codex/skills/agent-efficiency
python3 -m venv ~/.codex/agent-efficiency-venv
~/.codex/agent-efficiency-venv/bin/python -m pip install PyMuPDF Pillow
~/.codex/agent-efficiency-venv/bin/python -B test_gate.py
```

测试使用临时 HOME 和模拟用量，不启动付费模型。媒体文件校验还需要 `/opt/homebrew/bin/ffprobe`。本项目默认模型清单见 [gate.py](gate.py) 的 `MODELS`。终端派工依赖另行配置的 `lean-worker`，普通主会话不需要该配置。

## 启用本地工具和钩子

仅复制技能目录可供 Codex 读取操作说明。要启用自动记录和执行检查，请先审阅脚本，再将以下配置合并到 `~/.codex/config.toml`。把所有 `/ABS/HOME` 换成实际主目录的绝对路径。避免重复登记同名服务或钩子。

```toml
[mcp_servers.efficiency-context]
command = "/ABS/HOME/.codex/agent-efficiency-venv/bin/python"
args = ["-B", "/ABS/HOME/.codex/skills/agent-efficiency/gate.py", "mcp"]

[[hooks.UserPromptSubmit]]
[[hooks.UserPromptSubmit.hooks]]
type = "command"
command = "/ABS/HOME/.codex/agent-efficiency-venv/bin/python /ABS/HOME/.codex/skills/agent-efficiency/gate.py hook"
timeout = 8

[[hooks.PreToolUse]]
matcher = "^(Bash|apply_patch|Edit|Write|exec_command|shell_command|Agent|spawn_agent|collaboration[.]spawn_agent|mcp__efficiency[-_]context__.*)$"
[[hooks.PreToolUse.hooks]]
type = "command"
command = "/ABS/HOME/.codex/agent-efficiency-venv/bin/python /ABS/HOME/.codex/skills/agent-efficiency/gate.py hook"
timeout = 8
onFailure = "block"

[[hooks.PreToolUse]]
matcher = "^(mcp__.*|web_search.*|web[.]run|view_image|followup_task|send_message|collaboration[.](followup_task|send_message)|write_stdin|browser[.].*|image_gen.*)$"
[[hooks.PreToolUse.hooks]]
type = "command"
command = "/ABS/HOME/.codex/agent-efficiency-venv/bin/python /ABS/HOME/.codex/skills/agent-efficiency/gate.py extra"
timeout = 8
onFailure = "block"

[[hooks.PostToolUse]]
matcher = "^(Agent|spawn_agent|collaboration[.]spawn_agent)$"
[[hooks.PostToolUse.hooks]]
type = "command"
command = "/ABS/HOME/.codex/agent-efficiency-venv/bin/python /ABS/HOME/.codex/skills/agent-efficiency/gate.py hook"
timeout = 8

[[hooks.Stop]]
[[hooks.Stop.hooks]]
type = "command"
command = "/ABS/HOME/.codex/agent-efficiency-venv/bin/python /ABS/HOME/.codex/skills/agent-efficiency/gate.py hook"
timeout = 8
```

重新加载 Codex，核对钩子及信任状态。应能看到 `register_plan`、`plan_status`、`checkpoint`、`complete_task`、`resume_plan` 五个工具。配置中的 `onFailure = "block"` 会在钩子运行失败时拦截对应操作。停用时移除以上配置块，再重新加载 Codex。

## 费用与本地数据

默认按项目费用预算管理进度。请求次数和 token 用量照常记录，登记时省略 `requests` 和 `tokens`。用户明确指定计数上限时，才填写对应字段，在 `strategy` 中用空格隔开写入 `user_limits=true`。旧版调用方误传计数上限时，删除这两个字段即可用原编号重试。未完成的旧计划保留已登记的限制。

费用按可读取的用量记录和代码中的价格快照估算，不能代替账单。钩子在工具调用时检查进度，单次请求可能越过阈值。模型、价格和会话日志格式变化时，请重新核对 [更新记录](CHANGELOG.md) 和回归测试。

计划存储在 `~/.codex/agent-plans/plans.sqlite`。本地脚本读取本机 Codex 会话用量及验收文件。不要把密钥、客户原文或其他敏感信息写入计划、证据或公开仓库。
