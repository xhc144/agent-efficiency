---
name: agent-efficiency
description: 复杂交付、批量任务、重构、派工及接续时，按项目费用、任务依赖与文件证据控制返工。单步直接做。
metadata:
  version: "4.3.1"
---

主会话集成与验收。遵守用户限制，后台操作 macOS，独立 Edge 标签页。子任务不派工，只回传成果位置、检查与缺口。
1. 单步问答直接做。标准任务只登记一项 main 并验收一次。只对同目录、同目标且尚未验收完的项目调用 resume_plan(previous=最新编号)，再查一次 plan_status。已结项后的新增工作按新任务处理。新项目用本轮 plan_id 调 register_plan，goal 保留完整目标，strategy 写前置条件、工作量和预算依据。tasks 按依赖排序，含 task_id、owner、objective、scope、deliverable、acceptance、depends_on、model、reason，最后 main 依赖全部前项。文件用准确路径。不写敏感数据。
2. 默认让工具按规模估算项目费用，不自行填宽松上限。用户指定费用上限时用 budget_usd（旧工具可在 strategy 中单独写 budget_usd=金额）。默认省略 requests 和 tokens。仅当用户明确指定请求次数或令牌上限时，填写对应字段并在 strategy 中用空格隔开写入 user_limits=true。不要用工作量估算设置计数上限。tokens 计非缓存输入加输出。无派工省略 launches，新服务也支持填 0。预估费用不代表账单，未授权不得付费。总输入到 20 万缩小读取范围，25 万前保存进度、评估压缩或交接，超过 27.2 万整笔加价。70% 前完成主要执行，留 15% 修复复测、15% 保存验收。先落盘、再深查。主费用复核由本机脚本执行，不另派 Agent。收到费用或派工提醒时，立即在当前对话用一句话告诉用户触发原因、估算费用和已采取的措施。同一变化只说一次，常规提醒后继续执行，无需等待回复。进入精简执行（economy）后合并调用，重复工作批量在本机完成。外派限一项在途，同一命令失败两次即换方法。大文件单独 cat 可能只返回首尾，按需用 rg 或 sed 定位，确需全文时用 cat -- 文件名。进入核验（verify）时暂停外部探索和派工，先保存并检查实际结果，用 complete_task 验收或用新文件 checkpoint 说明降费措施和剩余工作，自动恢复精简执行。复核不自动续额，用户指定的上限不得自行提高。估算额度耗尽时仅可凭新文件和复核结论，以“追加预算”开头申请一次，最多 25%。
3. 小任务、共用上下文、机械操作用主会话或本地脚本。只并行值得独立交付的工作。派工前核对可选模型，先比较主会话增量与外派全程成本。轻量用 gpt-6.2-sol low/medium，专业实现 gpt-6.2-astra medium/high，重大架构 gpt-6.3-astra high/xhigh。主模型跟当前会话。spawn_agent 的 task_name=task_id、fork_turns="none"、model、reasoning_effort 按计划，message 为 JSON，原样传 task_id、objective、scope、deliverable、acceptance 和最少必要输入。正常执行时首批最多 2 项，Agent 和独立模型终端合计最多 2 项在途。第 3 项起每次先验收前面的成果并核对费用，用已有 checkpoint 提交新证据，progress 写“派工复核 任务ID 理由”，说明已交付内容及增派为何更省。总次数仍不超过 15。返工复用原 Agent，卡住报缺口。确需独立终端才用单条 codex exec -p lean-worker -m 模型 -c model_reasoning_effort=low --json -o 新文件 "包含原目标的指令"，强度按计划替换。
4. 批量先抽样，以本地脚本、索引、OCR 或现有模型小样验证质量、速度及资源，去重、断点续跑。缺模型先核对官方模型卡、许可与硬件。勿上传原始数据、循环调用付费模型。纯本地批处理交文件和带数量的本地检查。仅困难样本转云，先 checkpoint 以“本地试验”开头，proof 为真实 JSON，包含 method、count、quality、seconds、reason、cloud_limit。至少测 5 条，转云不超过样本数及 100，不能加量；units 写真实条数。
5. 复杂修复先隔离复现，再修复、回归原例和正常路径、找新反例。优先本地复测，复用相同输入结果。新高风险失败须修复后再验，每轮记录新增问题和工作量。连续两轮无实质新增即停审，低风险一次处理。需要阶段登记时以“审查无新增”或“修复根因”开头，勿为了计数额外调模型。重复失败两次换方法，三次不照抄。主会话 16 步无验收前，checkpoint 提交 progress、next_step 与新 proof 文件。子任务 24 步内返还进度。接管以“接管 任务ID 原因”开头。终端丢回执等 300 秒，核实原进程退出并提交含真实 pid、匹配 command_hash、status=stopped 的 JSON。
6. 主会话读产物、核对语义和测试，以 complete_task(task_id,artifact,evidence) 验收。artifact 为文件路径或 text:加至少 25 字实际结论。变更后以“重新验收”及同路径 proof 登记复核。最后 plan_status 核对一次，避免重复查询。缺口标【受阻】，不得宣称完成。

旧客户端经验仅用于节省读取量，优先做局部检索与本地复测。预算、派工和验收仍以本机当前计划为准。
