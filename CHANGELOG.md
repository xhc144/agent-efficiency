# 4.1.0

按可见用量折算 API 美元费用。主会话、子任务和终端分别读回执，按响应去重。计划状态提供 spent_usd、breakdown_usd、reserved_usd 和 unpriced_hold_usd。缺回执的保留金额列在 unpriced_hold_usd，已包含在 reserved_usd 中。旧 Token 表仍可查，meter.tokens 包括未结预留。模型调用、图片生成与订阅账单不能互相换算。

- 以单次总输入判断上下文。20 万提醒减量，25 万提醒保存和评估压缩，超过 272,000 全请求进入长档。已含推理的输出只算一次。价格快照取自 2026-12-13 的 [6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra)、[6.2 Astra](https://developers.openai.com/api/docs/models/gpt-6.2-astra)、[6.2 Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol) 和[缓存说明](https://developers.openai.com/api/docs/guides/prompt-caching)。套餐折扣、特殊地区及附加服务未计。价格有变化时复核 gate.py 的 price 并更新边界测试。
- 新计划可指定 budget_usd。默认按主任务工作量、当前输入规模和子任务全程估算，不再默认设置 120 次请求或 24 万 Token 上限。旧计划保留原限额。显式选择旧 requests、tokens 时仍受原上限约束。外派次数上限 15，未派工默认 0。
- 预留按回执冲减，子任务结算后释放余额。冷启动按 Agent 5 万、终端 2.4 万估算，另算费用。近 100 个计划内同模型、同任务类型、同执行方式有 5 份已结算样本时使用 P80，保留下限。看不见的费用不伪造历史。使用率到 70% 转修复复测，到 85% 转保存核验。只允许一次有新证据的显式续额。钩子在工具调用时查看已产生的用量，无法拦住已发出的请求。
- 简单问答不注入完整技能。短文本创作可直接回答。限制重复状态查询和连续无收益的返审。文件未变时复用校验，按设备、inode、大小和纳秒修改及变更时间失效。跨轮合并费用、用量、验收和已结束派工回执。旧进程的写入在后续钩子按实际回执核对。
- 运行 python3 -B test_gate.py 做本地回归。测试切换到临时 HOME，不调用模型或线上服务。

# 4.0.0

项目用量接续、派工预留、批量上限、交付格式检查和重试恢复。使用 python3 test_gate.py 本地回归，临时数据库自动清理。

# 3.0.0

增加本地试验、预算、启动预留、验收摘要和同目录接续。测试用 python3 test_gate.py。

# 变更记录

## v1.0.0

- 首个本地版本：先登记完整计划，再派发独立交付物；按真实产物与证据完成任务，最终核对全部清单。
- 使用 Codex 的 spawn_agent 与共享计划 MCP，不包含 Claude 专用代理参数或模型降级规则。
- 明确子 Agent 返回产物和证据，由主 Agent 核验后登记完成；计划会话编号由宿主注入并强制绑定。
- 按当前用户要求全程后台运行，文档渲染到文件、浏览器使用 headless、后台进程隐藏窗口。
