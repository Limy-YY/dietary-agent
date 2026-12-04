# 膳宝 · Bug 记录（α 冲刺联调）

> 记录联调 / debug 过程中发现的缺陷，逐条追加。
> 状态取值：`未修` / `已修·待部署` / `已修` / `已闭环`。
> 记录日期：2026-11-16 起。
>
> **2026-11-17 实机验证**：本地全栈（后端 8000 / Agent 8001 / 前端 5173，DeepSeek 接通）端到端跑通「建档→生成→换候选→确认→清单→当前规划→报告」，并补测周方案跨日差异化 / 解释 / 周报告 / RAG / 重复固定冲突。BUG-001~028 均已闭环（BUG-027 于 11-19 修复并 LIVE 验收关闭，详见下方该条）。
>
> **2026-11-17 营养咨询复核**：补测「反向营养/症状咨询 + RAG 知识问答」链路，新增 BUG-026（症状咨询检索为空仍追加「由文献库提供参考」假出处）、BUG-027（RRF 混合检索丢 source/source_id）。
>
> **2026-11-23 代码审查修复**：BUG-031/033/034/036/037/038/039/040/042/045/046/047/048/050 已修复；BUG-002 正解已落（`user_id` 改可选）；BUG-049 SQL 已含 DELETE 且运行库已 GRANT（闭环）。BUG-035（已确诊疾病硬过滤）数据侧规则多为 pattern_preference/review_gate、无量化的疾病→食材排除映射，待数据/PM 定口径后再接线，暂未修。
>
> **2026-11-25 档案 v1.3 瘦身（代码对照复核）**：规则引擎整体移除宗教/伦理忌口与厨具硬过滤、疾病硬过滤只留痛风 L0（`疾病硬过滤口径提案.md` 已删）——BUG-035 随之决定「不做其余病种」；`cooking_equipment`/`religious_ethical` 字段下线、`activity_level` 转主字段（能量目标 BMR×1.4 → BMR×PAL）。详见改进项 IMP-072~074。
>
> **2026-12-03 进度同步**：按当前代码与提交（至 `8c0fba8`）刷新总览——补齐 BUG-055~061、066~073 条目；BUG-053/054/057/058 复核闭环，BUG-062 已本地 + 线上复验闭环；BUG-003 的 Mock 整型 id 正解已落。

---

## 总览

| # | 标题 | 层面 | 状态 |
|---|---|---|---|
| BUG-001 | 浏览器跨域被 CORS 拦截 | 前端 | 已闭环 |
| BUG-002 | `/api/agent/chat` 请求体缺 `user_id` 报 400 | 后端 schema | 已闭环（user_id 改可选） |
| BUG-003 | `conversation_id` 字符串导致 int 校验失败 | Mock/真后端契约 | 已闭环（前端过滤非整数 id + Mock 已改整数 id） |
| BUG-004 | `meal_card` 的 `total_kcal` / 候选 `kcal` 恒为 0 | 后端/Agent 契约 | 已闭环 |
| BUG-005 | 餐卡菜名全部显示「未命名菜品」 | 后端序列化 | 已闭环 |
| BUG-006 | 候选解释 `why_text` 被丢弃 | Agent blocks.py | 已闭环 |
| BUG-007 | 生成方案后未写入 `current_plan` 内存态，换候选/确认报「还没有待确认的方案」 | Agent 内存态 | 已闭环 |
| BUG-008 | 真 Agent 的 markdown 回复未渲染，`**`/`##`/列表符原样露出 | 前端渲染 | 已闭环 |
| BUG-009 | 膳食报告面板弹「接口不存在」（后端 HTTP 404 + code 1004 被误报） | 前端错误处理 | 已闭环 |
| BUG-010 | Agent 连库默认账号 `diet_app` 是 NOLOGIN，照抄 `.env.example` 连不上库 | Agent 配置 | 已闭环 |
| BUG-011 | 「当前规划」面板永远空态（`normalizeCurrentPlan` 认不出真后端结构） | 前端 schema | 已闭环 |
| BUG-012 | 系统代理导致 localhost 互调 502（httpx/requests 默认走代理） | 后端/Agent 出站请求 | 已闭环 |
| BUG-013 | 「为什么这样搭」解释请求超时（DeepSeek 慢 + 后端 60s 超时） | 超时配置/模型性能 | 已闭环 |
| BUG-014 | 点早餐餐位「换一换」→ Agent 报「没找到对应的餐位」 | Agent 槽位查找 | 已闭环 |
| BUG-015 | 「选用候选」匹配不上（后端候选无 `name` 字段） | Agent 候选匹配 | 已闭环 |
| BUG-016 | 确认方案后聊天里的食材清单卡片为空（`_shopping_list` 读错结构） | Agent 清单来源 | 已闭环 |
| BUG-017 | 「生成报告」走离线预览 / 报告卡片被丢弃 | Agent 报告链路 | 已闭环 |
| BUG-018 | 同一时间段多次确认/固定不同方案 → 膳食报告重复累计 | 后端/Agent/DB | 已闭环 |
| BUG-019 | 对话 markdown 正文块间空行（pre-wrap 泄漏到 AI 气泡） | 前端渲染 | 已闭环 |
| BUG-020 | 周餐卡 21 个餐位平铺、不按天分组折叠（Agent 丢 `slot_date`） | Agent blocks.py / 前端渲染 | 已闭环 |
| BUG-021 | 「当前规划」点「查看膳食报告」只切到报告面板、无动作 | 前端交互 | 已闭环 |
| BUG-022 | 微量「超标」误判：超过推荐量 100% 即判超标（应对 UL 判） | 后端营养判定 / 前端展示 | 已闭环 |
| BUG-023 | 一餐搭配「选项切换」不灵敏：点候选要等几秒或点多次才切 | 前端交互 / Agent 叙事链路 | 已闭环 |
| BUG-024 | Agent 生成方案后引导「去当前规划面板看餐卡」，但当前规划存的是已固定方案 | Agent 叙事引导文案 | 已闭环 |
| BUG-025 | 点「换一换」右侧工具栏整体刷新（换候选只改草稿却触发四面板重载） | 前端面板刷新触发 | 已闭环 |
| BUG-026 | 症状咨询检索为空仍追加「由文献库提供参考」假出处（违反可溯源铁律） | Agent 叙事 | 已闭环 |
| BUG-027 | RRF 混合检索丢 source/source_id（接口返回 null，可溯源落空） | 后端检索 / DB 函数 | 已闭环（4f6c937，issue #12） |
| BUG-028 | 过敏原「海鲜」「麸质」勾选后不拦截对应菜品（词表映射缺口） | 规则引擎硬过滤（后端） | 已闭环 |
| BUG-029 | 停止生成后消息上方残留「正在生成配餐方案」状态 | 前端 | 已修（2026-11-20） |
| BUG-030 | 确认方案遇同期固定方案冲突只弹裸警告、无「替换/取消」 | Agent/前端 | 已修（2026-11-20） |
| BUG-031 | 早/晚能量占比 25/35 与规范 30/30 不符 | 规则引擎 | 已修（2026-11-23） |
| BUG-032 | 缺钠(null)被当硬排除，候选被静默丢弃（违反 null≠0） | 规则引擎 | 已修（2026-11-21） |
| BUG-033 | 跨日微量平衡查错时间窗口（查自身未来日期） | 规则引擎 | 已修（2026-11-23） |
| BUG-034 | 清真/伊斯兰忌口漏排除猪肉「里脊/肉片/肉末」菜 | 规则引擎 | 已修（2026-11-23） |
| BUG-035 | 已确诊疾病(confirmed_conditions)未参与候选硬过滤 | 规则引擎 | 已闭环（决定只做痛风 L0，其余不做；宗教/厨具过滤一并下线） |
| BUG-036 | 对话建档几乎必然 422 静默失败，宗教忌口/厨具从不落库 | Agent | 已修（2026-11-23） |
| BUG-037 | local_edit_only 误拦截「整份重新生成」请求 | Agent | 已修（2026-11-23） |
| BUG-038 | 报告自定义日期区间字段名不匹配(start/end vs period) | Agent | 已修（2026-11-23） |
| BUG-039 | 单菜替换硬编码 allow_approximate=True，未经同意落库近似结果 | Agent | 已修（2026-11-23，默认不再自动授权近似） |
| BUG-040 | swap_candidate 多日方案无法定位餐位（缺日期参数） | Agent | 已修（2026-11-23） |
| BUG-041 | Agent 直连 /chat 异常只发 error 不发 done | Agent | 已修（2026-11-21） |
| BUG-042 | _parse_date_range 跨年日期区间解析错误 | Agent | 已修（2026-11-23） |
| BUG-043 | 发送与会话历史懒加载竞态，流式消息整组丢失 | 前端 | 已修（2026-11-21） |
| BUG-044 | done 事件无条件覆写 error 状态 | 前端 | 已修（2026-11-21） |
| BUG-045 | 结构化块 __key 从未赋值，就地替换组件实例复用串脏 | 前端 | 已修（2026-11-23） |
| BUG-046 | 「当前规划」面板确认方案未处理 2005 冲突 | 前端 | 已修（2026-11-23） |
| BUG-047 | 食材清单勾选状态跨方案串数据 | 前端 | 已修（2026-11-23） |
| BUG-048 | 档案编辑态可能回显默认值(load 未 await) | 前端 | 已修（2026-11-23） |
| BUG-049 | 应用库账号缺 DELETE 权限，整餐重生成/替换单菜/删会话运行时失败（换一换按钮不受影响） | 数据库权限/后端 | 已闭环（SQL 已含 DELETE + 运行库已 GRANT） |
| BUG-050 | 规则引擎用「添加盐 5g/日」卡「总钠(含天然钠)」且当单餐硬淘汰，普遍钠超标 | 规则引擎 | 已修（2026-11-23，总钠降级软扣分） |
| BUG-051 | 膳食报告钠参考值取 AI=1500mg 当上限，与候选 2000mg 口径冲突 + AI 语义用反 | 后端报告 | 已修（2026-11-21） |
| BUG-052 | 点餐卡「为什么这样搭」解释回答后附「当前规划」卡（后端 current_plan 当聊天卡下发） | 后端 chat.py | 已修（2026-11-24） |
| BUG-053 | 症状咨询回复末尾免责声明重复（LLM 正文 + 确定性后缀各写一遍） | Agent 叙事 | 已闭环（2026-12-02 验收复核） |
| BUG-054 | 知识问答(rag_qa)回复末尾「来源」重复两次（LLM 正文 + 确定性后缀各写一遍） | Agent 叙事 | 已闭环（2026-12-02） |
| BUG-055 | 空库重建链路 initdb 中断（37 号迁移缺失 + 41 号 glob 撞车） | 数据库资产/initdb | 已修（2026-11-25） |
| BUG-056 | 64 号灌库工具用只读账号灌库（permission denied） | 数据库灌库工具 | 已修（2026-12-01） |
| BUG-057 | 后端 chat.py 丢弃 Agent done 里的 sources/sections | 后端事件代理 | 已闭环（2026-12-02 验收复核） |
| BUG-058 | 61 号做法步骤迁移不兼容基线漂移（-LS 集合 + method_text） | 数据库资产 | 已闭环（2026-12-02 验收复核） |
| BUG-059 | 快捷追问与上一轮无关（已建档仍推「现在建档」） | Agent/前端 | 已修（2026-12-02） |
| BUG-060 | unknown/suspected 疾病被当已确诊转述给用户 | Agent 档案摘要 | 已修（2026-12-02） |
| BUG-061 | 正文出现来源列表之外的 [15]（doc_id 冒充引用编号） | Agent/前端 | 已修（2026-12-02） |
| BUG-062 | 早餐同餐重复乳制品（酸奶燕麦片 + 纯牛奶 + 原味酸奶） | 规则引擎早餐组合/校验 | 已闭环（2026-12-03：本地审计 + 线上 39 个早餐候选抽查均无违规） |
| BUG-063 | 游客登录按钮 loading 提前复位 + ChatView 首次懒加载，出现抖动/延迟进入 | 前端登录时序/路由 | 已修（2026-12-02） |
| BUG-064 | 游客无档案时「个人档案」骨架屏常驻（未建档被当成加载中） | 前端 profile store / 档案弹窗 | 已修（2026-12-02） |
| BUG-065 | 刷新页面后当前会话聊天记录消失，点左侧会话才恢复（会话列表并发拉取覆盖已加载会话） | 前端 chat store | 已修（2026-12-02） |
| BUG-066 | 建档表单自动预填默认身体数据，可保存成假档案 | 前端档案弹窗/Mock | 已修（2026-12-02） |
| BUG-067 | 档案「目标」与「健康目标」重复展示 | 前端档案弹窗 | 已修（2026-12-02） |
| BUG-068 | 未填昵称时「小膳」/「游客」展示名不一致 | 前端 store/展示 | 已修（2026-12-02） |
| BUG-069 | 建档非法字符无提示；自定义过敏原不显示 | 前端档案弹窗 | 已修（2026-12-02） |
| BUG-070 | 当前规划底部「看完整食谱」与「确认方案」高度不一致 | 前端样式 | 已修（2026-12-02） |
| BUG-071 | 营养提示名称/状态重复、三要素伪表格未对齐 | 后端提示生成/前端面板 | 已修（2026-12-02） |
| BUG-072 | 营养提示「参考来源」行未与字段正文列对齐 | 前端面板 | 已修（2026-12-02） |
| BUG-073 | 退出登录确认框内边距过窄、四边贴边 | 前端侧边栏/样式 | 已修（2026-12-02） |
| BUG-074 | 「为什么这样搭」done.sections 有值但前端不渲染，正文只剩引导语 | 前端对话渲染 / IMP-021 收口 | 已闭环（2026-12-03 测试复验） |
| BUG-075 | 部署源码目录 `/home/ubuntu/diet-agent-git` 意外消失，容器仍在运行 | 部署/运维 | 已恢复（2026-12-03） |
| BUG-076 | 清理 crontab 时 `set -e` + `grep -v` 返回非零，导致 crontab 被清空 | 部署/运维 | 已修复（2026-12-03） |
| BUG-077 | 服务器从 GitHub clone 仓库超时，阻塞部署 | 部署网络 | 已绕行（裸仓库 + SSH，2026-12-03） |
| BUG-078 | SSH 22 超时（sshd 正常监听），8080 正常 | 网络/云安全组 | 已绕行（SSH 443，2026-12-03） |
| BUG-079 | 旧备份 cron 指向已改名目录，任务会静默失败 | 部署/运维 | 已修复（2026-12-03） |
| BUG-080 | 部署 `.env` 缺 `DEEPSEEK_BASE_URL`（本地有、部署无） | 部署配置 | 已修复（2026-12-03） |
| BUG-081 | 新账号首登 `GET /api/profile` 404 被误认为故障 | 前端/契约口径 | 非缺陷，口径已补充（2026-12-03） |
| BUG-082 | 游客首登问候气泡「现在建档」点击无反应（模板引用了未定义函数） | 前端对话页 | 已修（2026-12-03） |
| BUG-085 | 「换成有牛肉和萝卜的」被答成没有，实际库里有白萝卜炖牛肉 | 后端替换检索 / Agent 叙事 | 已修（2026-12-04） |
| BUG-086 | 换菜追问后回「午餐的番茄炒蛋」未匹配餐卡「少油番茄炒蛋」，掉进通用问答并带「知识库暂未收录」后缀 | Agent 多轮 pending / 菜名匹配 | 已修（2026-12-04） |
| BUG-087 | 同一天多版方案下换菜误报「有几版安排」；问「有哪几版」答成「搭配依据」 | Agent 目标解析 / 方案列表 | 已修（2026-12-04） |
| BUG-088 | pending 追问状态把「查营养素推荐量」当成菜名回答 | Agent 多轮 pending | 已修（2026-12-04） |
| BUG-089 | 「周五的香蕉换成苹果」误报「周五带香蕉的不止一餐」，实际只有一餐有香蕉 | Agent 目标解析 / 换菜餐位定位 | 已修（2026-12-04） |
| BUG-090 | 早餐同餐出现两道水果（燕麦牛奶粥 + 橙子 + 猕猴桃） | 规则引擎早餐组合/校验 | 已修（2026-12-04） |
| BUG-091 | 午/晚同餐可组合两道汤（含「两道汤当一餐」） | 规则引擎正餐组合 | 已修（2026-12-04） |
| BUG-092 | （非缺陷，已回退）单菜替换把水果/牛奶/甜碗换进午/晚正餐 | 用户明确指定，属个人偏好 | 非缺陷（2026-12-04） |
| BUG-093 | 「换掉午餐的白米饭」没给替代选择，自动挑成杂粮饭并只让用户接受/拒绝 | Agent 换菜流程 / 后端替换候选 | 已修（2026-12-04） |
| BUG-094 | 午/晚同餐可组合两道主食（双碳水） | 规则引擎正餐组合 | 已修（2026-12-04） |
| BUG-095 | 未闭合的 `<small>` 把整段正文吞进免责小字 | 前端 Markdown 渲染 | 已修（2026-12-04，PR #42） |
| BUG-096 | 早餐枚举含汤羹组合（小米粥 + 菠菜鸡蛋汤） | 规则引擎早餐组合 | 已修（2026-12-04） |

---

## BUG-001 · 浏览器跨域被 CORS 拦截

- **现象**：浏览器控制台报 `Access to XMLHttpRequest ... blocked by CORS policy: No 'Access-Control-Allow-Origin' header`，所有接口 `net::ERR_FAILED`。
- **层面**：前端请求层。
- **根因**：[frontend/src/api/http.js](github仓库/frontend/src/api/http.js) 的 `apiBase()` 在非 Mock 模式返回**绝对后端地址**（`https://隧道/api`），axios/fetch 直接跨域打后端，绕过了 [vite.config.js](github仓库/frontend/vite.config.js) 里配好的 `/api` 代理。
- **为什么以前没暴露**：真后端验证全用 `curl`（不触发 CORS），浏览器测试全用 Mock 模式。**「浏览器 + 真后端」这条路径是第一次跑。**
- **状态**：已闭环。
- **修复**：`apiBase()` 开发态统一返回相对 `/api`，交给 Vite 代理转发（生产构建行为不变）。

## BUG-002 · `/api/agent/chat` 请求体缺 `user_id` 报 400

- **现象**：`参数校验失败: [{'type':'missing','loc':('body','user_id'),'msg':'Field required'}]`。
- **层面**：后端 schema。
- **根因**：[backend/app/schemas/chat.py](github仓库/backend/app/schemas/chat.py) 的 `ChatRequest.user_id` 是**必填**，但身份本应从 token 取（[chat.py](github仓库/backend/app/routers/chat.py) 里已有 `req.user_id = decode_token(token)` 覆盖逻辑）；前端契约从没发过 `user_id`。
- **状态**：已闭环（2026-11-23，`user_id` 改 `str | None = None`，身份以 token 为准）。
- **修复**：前端 [agent.js](github仓库/frontend/src/api/agent.js) 补 `user_id: ''`；正解见 `backend/app/schemas/chat.py`。

## BUG-003 · `conversation_id` 字符串导致 int 校验失败

- **现象**：`int_parsing ... unable to parse string as an integer, input: 'conv_1794669469471'`。
- **层面**：Mock 与真后端契约不一致。
- **根因**：Mock 用 `conv_<时间戳>` 字符串 id，真后端 `conversation_id` 是 int；从 Mock 切到真后端后，localStorage 里残留的 Mock 会话把字符串 id 发给了真后端。
- **状态**：已闭环（前端只发整数 id；Mock 的 `conversation_id` 已改整数，与真后端一致）。
- **修复**：前端 [agent.js](github仓库/frontend/src/api/agent.js) 过滤非整数 `conversation_id`。

## BUG-004 · `meal_card` 的 `total_kcal` / 候选 `kcal` 恒为 0

- **现象**：餐卡 artifact 里 `total_kcal: 0`、`slot.kcal: 0`、`candidate.kcal: 0`、副标题「全天约 0 kcal」；真值只存在于 `macro_estimate.kcal`。
- **层面**：后端 / Agent 输出契约。
- **根因**：后端只填 `macro_estimate.kcal`，[agent/blocks.py](github仓库/agent/blocks.py) 的 `_slot_view` 却读 `c.get("kcal")`（→0）、汇总字段也没填。
- **状态**：已闭环（[agent/blocks.py](github仓库/agent/blocks.py) 改为从契约字段 `macro_estimate.kcal` 取候选热量，并透传 `meal_plan_id` / `plan_type` / `goal_energy_kcal` 等契约字段）。

## BUG-005 · 餐卡菜名全部显示「未命名菜品」

- **现象**：餐卡每道菜名都显示「未命名菜品」。
- **层面**：后端序列化。
- **根因**：[backend/app/routers/mealplan.py](github仓库/backend/app/routers/mealplan.py) 的 `_serialize_candidate` 每道菜只吐 `dish_id`，没吐 `name`（菜名在 `core.dish` 表，`meal_candidate_dish` 关联表没存，序列化时也没去查）。
- **状态**：已闭环。
- **修复**：`mealplan.py` 新增 `_dish_names()` 批量查 `core.dish.name`，`_serialize_candidate/_serialize_slot/_serialize_plan` 注入 `name` 字段；同时补 `chat.py` 的 `_serialize_plan(plan, db)`（原调用漏传 `db`，会导致 `current_plan` 刷新时 `TypeError`）。

## BUG-006 · 候选解释 `why_text` 被丢弃

- **现象**：候选的「为什么这样搭」说明为空。
- **层面**：Agent blocks.py 字段映射。
- **根因**：[agent/blocks.py](github仓库/agent/blocks.py) 的 `_slot_view` 读 `c.get("desc")`，而后端 `_serialize_candidate` 给的是 `why_text`，字段名对不上。
- **状态**：已闭环（`_slot_view` 候选新增 `why_text` / `reason_codes` / `oil_salt_estimate` / `eating_order_advice` / `rank` 透传）。

## BUG-007 · 生成方案后未写入 current_plan 内存态

- **现象**：生成方案后点「换候选」或「确认」，Agent 报「还没有待确认的方案」。
- **层面**：Agent 内存态。
- **根因**：[agent/agent.py](github仓库/agent/agent.py) 生成分支里 `bc.generate_meal_plan()` 拿到 plan 后没写回 `_user_state(user_id)["current_plan"]`（重构漏写），而「换候选 / 确认」从 `_user_state` 读当前方案。
- **状态**：已闭环（补 `_user_state(user_id)["current_plan"] = plan`）。

## BUG-008 · 真 Agent 的 markdown 回复未渲染

- **现象**：真模型回复（如「为什么这样搭」的解释）里 `**加粗**`、`## 标题`、`- 列表`、数字列表原样显示，markdown 语法没渲染成格式。
- **层面**：前端渲染。
- **根因**：[frontend/src/components/chat/ChatMessage.vue](github仓库/frontend/src/components/chat/ChatMessage.vue) 用 `{{ message.text }}` 纯文本插值渲染助手正文，没做 markdown 解析。Mock 回复是纯文本，故「浏览器 + Mock」阶段没暴露。
- **状态**：已闭环。
- **修复**：引入 markdown-it（`html:false` 转义防 XSS、`linkify` + `breaks`），新增 [frontend/src/utils/markdown.js](github仓库/frontend/src/utils/markdown.js)，`ChatMessage.vue` 助手正文改 `v-html` 渲染并加配套 markdown 样式。

## BUG-009 · 膳食报告面板弹「接口不存在」

- **现象**：点「膳食报告」面板，浏览器弹「接口不存在，请检查后端服务」。
- **层面**：前端错误处理。
- **根因**：后端 `GET /nutrition/report` 用 `BizError(NOT_FOUND, http_status=404)` 表示「暂无报告」（body 里 `code=1004`），而前端 http.js 的错误处理器只看 HTTP 状态、404 一律弹「接口不存在」，没识别 body 里的业务码 1004（应渲染空态）。
- **状态**：已闭环。
- **修复**：[frontend/src/api/http.js](github仓库/frontend/src/api/http.js) 错误处理器优先按响应体业务码处理（1004→null 空态、2005/1002/其余业务码同成功分支）。

## BUG-010 · Agent 连库默认账号 `diet_app` 是 NOLOGIN，照抄 `.env.example` 连不上库

- **现象**：新环境（或本地重新起 Agent）时，Agent 服务（8001）的 rule_engine 连不上数据库，配餐 / 生成链路直接失败。
- **层面**：Agent 配置。
- **根因**：[agent/.env.example](github仓库/agent/.env.example) 与 [agent/config.py](github仓库/agent/config.py) 默认 `DATABASE_URL=postgresql+psycopg://diet_app:diet_app_dev@localhost:5432/diet_agent`；但 `diet_app` 是 [database/03_应用账号与权限.sql](github仓库/database/03_应用账号与权限.sql) 建的 **NOLOGIN 权限组**（不能登录），后端/rule_engine 必须用 `diet_backend` 登录账号（见 [backend/scripts/grant_backend_login.sql](github仓库/backend/scripts/grant_backend_login.sql)）。`docs/联调环境说明.md` 第 151 行也明确写了要用 `diet_backend`，但模板与代码默认值没跟着改。
- **状态**：已闭环（`agent/.env.example` 与 `agent/config.py` 默认 `DATABASE_URL` 已改为 `diet_backend:diet_backend_dev`）。

## BUG-011 · 「当前规划」面板永远空态（`normalizeCurrentPlan` 认不出真后端结构）

- **现象**：点「确认方案」后，侧边栏「当前规划」无任何返回，一直显示空态。
- **层面**：前端 schema 适配。
- **根因**：[frontend/src/utils/schema.js](github仓库/frontend/src/utils/schema.js) 的 `normalizeCurrentPlan` 用 `has_plan` 字段判断有无方案；但真后端 `GET /meal-plan/current` 返回的 `_serialize_plan` **没有 `has_plan`**（只有 `meal_plan_id`），故 `hasPlan` 恒 false。且槽位结构不一致：Mock 是扁平 `dish_names/dish_ids/kcal`，真后端是 `slots[].candidates[]`。
- **状态**：已闭环。
- **修复**：`normalizeCurrentPlan` 改为以 `meal_plan_id` 判有无方案；槽位优先走标准 `normalizeSlot`（candidates 结构，含菜名/热量），Mock 扁平结构保留兼容分支（待 Mock 对齐后端结构后删除）。

## BUG-012 · 系统代理导致 localhost 互调 502

- **现象**：后端调 Agent、Agent 调后端时返回 HTTP 502（「Agent 服务返回 HTTP 502」），但 Agent 健康检查正常、curl 直连 200。
- **层面**：后端 / Agent 出站请求。
- **根因**：httpx / requests 默认 `trust_env=True`，会读 Windows 系统代理（如 Clash/V2Ray 的 `127.0.0.1:7897`），把 `127.0.0.1:8001` 这类本机地址也路由到代理 → 502。curl 对 localhost 默认绕过代理，所以单测没暴露。`trust_env=False` 后直接 200。
- **状态**：已闭环。
- **修复**：后端 [chat.py](github仓库/backend/app/routers/chat.py) 调 Agent 用 `httpx.Client(trust_env=False)`；Agent [backend_client.py](github仓库/agent/backend_client.py) 改 `requests.Session()` 并 `trust_env=False`。只影响本机互调，外呼 DeepSeek/embedding 仍走代理。

## BUG-013 · 「为什么这样搭」解释请求超时

- **现象**：问「为什么这样搭」时后端返回「Agent 服务不可达（ReadTimeout）」兜底，看不到解释。
- **层面**：超时配置 / 模型性能。
- **根因**：解释分支要让 DeepSeek（`deepseek-v4-pro`）生成大段带依据的正文，实测耗时约 60s，正好顶到后端 `AGENT_TIMEOUT_S=60`。
- **状态**：已闭环（`backend/.env` 的 `AGENT_TIMEOUT_S` 调大到 120）。
- **备注**：模型响应偏慢值得观察，后续可考虑换更快模型或精简解释 prompt。

---

## BUG-014 · 点早餐餐位「换一换」→ Agent 报「没找到对应的餐位」

- **现象**：餐卡里点早餐餐位的「换一换」，前端自动发 `更换早餐候选`，Agent 回复「没找到对应的餐位」。
- **层面**：Agent 槽位查找。
- **根因**：[agent/agent.py](github仓库/agent/agent.py) 的 `_find_slot` 仍按旧 `rule_engine_bridge` 结构找槽位——遍历 `plan["days"][]["slots"]`，用 `label`（「早餐」）或 `meal_type`（英文 `breakfast`）匹配；但真后端 `_serialize_plan`（v1.2）返回的是**顶层 `slots`（无 `days` 包装）**，且 `meal_type` 是**单字中文「早/午/晚」**、没有 `label`。于是 `plan["days"]` 恒为空 → 找不到 → 返回「没找到对应的餐位」。
- **附带缺陷**：换候选分支把 `bc.swap_candidate` 的**部分返回**（只有 `candidate` + `macro_delta`，没有 `slots`）直接 `st["current_plan"] = updated_plan`，会覆盖掉完整方案，后续餐卡/再换候选都拿不到槽位。
- **状态**：已闭环。
- **修复**：
  1. `_find_slot` 重写为遍历「顶层 `slots` + `days[].slots`」两种结构，餐次先归一成单字「早/午/晚」再比对（`早餐/breakfast/早` → `早`）。
  2. 换候选先调 `bc.swap_candidate`（只落库），再按 id 走 `bc.get_meal_plan()`（新增，GET `/meal-plan/{id}`）拉完整方案刷新内存态；回执菜名/热量从 `selected_candidate.dishes` / `macro_estimate.kcal` 取。

## BUG-015 · 「选用候选」匹配不上（后端候选无 `name` 字段）

- **现象**：单餐卡片点某个候选，Agent 报「我没听清是哪个候选」（或选错候选）。
- **层面**：Agent 候选匹配。
- **根因**：[agent/agent.py](github仓库/agent/agent.py) 的「选用」分支用 `c["name"] in message` 匹配候选；但后端 `_serialize_candidate` **没有 `name` 字段**（菜名在 `dishes[].name`），`c["name"]` 直接 KeyError。且 `name` 是消息全文、候选名是菜名串，本就不是同一口径。
- **状态**：已闭环（与 BUG-014 同批，共享其 `_find_slot` 与「换完再按 id 拉完整方案」两处修复）。
- **修复**：新增 `_candidate_name()` 用 `dishes[].name` 拼菜名串（与前端 `candidateView.name` 同构），匹配逻辑改为「菜名串完整出现在消息里、取最长命中」——避免单菜子集（如「米饭」）抢走「米饭 + 清炒西兰花」；选定后同样多传 `candidate_id` 调 `swap_candidate` 再 `get_meal_plan` 拉完整方案。

## BUG-016 · 确认方案后聊天里的食材清单卡片为空（`_shopping_list` 读错结构）

- **现象**：点「确认方案」后，聊天里弹的食材清单卡片显示「共 0 项 / 清单还是空的」。
- **层面**：Agent 清单来源。
- **根因**：[agent/agent.py](github仓库/agent/agent.py) 的 `_shopping_list` 遍历 `plan["days"]`、读 `slot["dishes"]`（旧 rule_engine_bridge 结构）；但真后端 `_serialize_plan` 是**顶层 `slots`**，且真实食材清单本就在 `fix` 时由后端 `_shopping_items` 按食材级算好、写进 `app.shopping_list`。Agent 本地重算拿不到任何 day → 空清单。
- **状态**：已闭环。
- **修复**：`_shopping_list` 改为直接调后端 `GET /api/shopping-list?meal_plan_id=`（新增 `backend_client.get_shopping_list`），Agent 不再本地重算；`shopping_list_block` 透传 `total_items` / `meal_plan_id`。顺手修正了新增 `get_meal_plan` 漏 `/api` 前缀的问题（后端所有路由都挂 `/api`）。

## BUG-017 · 「生成报告」走离线预览 / 报告卡片被丢弃

- **现象**：点「生成周/月膳食报告」，聊天里看不到报告卡片（或只见离线预览文案）。
- **层面**：Agent 报告链路。
- **根因**（三处）：
  1. [agent/agent.py](github仓库/agent/agent.py) 用 `plan.get("plan_id")` 取方案 id，但后端字段是 `meal_plan_id`，恒取到空串 → `str(plan_id).isdigit()` 恒 false → 永远走「离线预览」分支，调不到真 `nutrition_analysis`。
  2. [agent/blocks.py](github仓库/agent/blocks.py) 的 `report_block` 发 `type:"nutrition_report"`，但后端 [chat.py](github仓库/backend/app/routers/chat.py) 的 `_ARTIFACT_TYPE_MAP` 只认 `"report"→"nutrition_report"`，未知 type 被直接丢弃。
  3. Agent 侧 `_report_dict` 把后端完整报告转成残缺「视图」（`macro.segments` 空、无 `completeness`/`daily_trend` 等），和前端 `normalizeReport` 期望的原始结构对不上。
- **状态**：已闭环。
- **修复**：报告分支改取 `meal_plan_id` 调 `bc.nutrition_analysis`，把后端 `/nutrition/analysis` 的完整方案级报告**原样透传**给 `report_block`；`report_block` 改为 `type:"report"`（映射成契约 `nutrition_report`），删除废弃的 `_report_dict`，渲染交给前端 `normalizeReport`。

## BUG-018 · 同一时间段多次确认/固定不同方案 → 膳食报告重复累计

- **现象**：用户在同一个日期段内多次「确认/固定」不同方案（如 11-17 固定一份一日三餐后，又生成并固定另一份 11-17 的方案），周/月膳食报告把这几份的摄入叠加起来，热量/微量翻倍、`daily_trend` 同一天出现多份餐位。
- **层面**：后端报告聚合 + 固定接口 + 数据库函数 + Agent 确认流。
- **根因**（三处叠加）：
  1. [backend/app/routers/mealplan.py](github仓库/backend/app/routers/mealplan.py) 的 `fix_plan` 只挡「同一份方案重复固定」，**不检查用户是否已有另一份覆盖同日期段的 fixed 方案**，于是同日期段多份 `status='fixed'` 方案并存。
  2. [backend/app/routers/nutrition.py](github仓库/backend/app/routers/nutrition.py) 的 `_load_selected_window` 把窗口内**所有** fixed 方案的餐位无脑求和，不去重。
  3. 库函数 `app.recent_micro_balance`（[database/02_数据库结构…合并版.sql](github仓库/database/02_数据库结构_diet_agent_v1.2r2_合并版.sql)）同样对窗口内全部 fixed 方案求和，供 `_rebuild_hints` 回溯判断，也跟着叠加。
- **状态**：已闭环（代码 + 迁移已应用并重启后端/Agent，待浏览器复验）。
- **修复**（三层：止血 → 源头 → 前端标签）：
  1. **止血（报告去重）**：`_load_selected_window` 与 `app.recent_micro_balance` 改为对同一餐位 `(slot_date, meal_type, display_order)` 只取 `fixed_at` 最新一份（`DISTINCT ON … ORDER BY … fixed_at DESC`）。
  2. **源头（固定冲突检测 + 取代）**：`fix_plan` 新增 `replace` 入参；固定前用 `_overlapping_fixed_plans` 按「同一天同一餐次」检测重叠的 fixed 方案，并区分「完全覆盖 / 部分重叠」——无 `replace` 时返回 `2005/409`，提示里如实说明「整份作废」或「部分重叠、其余日期一并失效」，带 `replace=true` 时把旧方案标记为 `superseded`。Agent 确认流遇到 2005 追问「回复『替换』覆盖 / 回复『取消』保留」，并新增 `cancel` 意图。
  3. **数据模型**：迁移 [database/71_方案取代与报告聚合去重_v1.2r8.sql](github仓库/database/71_方案取代与报告聚合去重_v1.2r8.sql) 新增 `meal_plan.superseded_at / superseded_by_plan_id`、状态枚举加 `superseded`、放行 `fixed → superseded` 守卫流转（原记录引用的 `39_方案取代与报告聚合去重_v1.2r3.sql` 实际从未入库，见 BUG-083）。
  4. **前端**：`STATUS_LABELS` 补 `superseded: '已取代'`，`.status-tag.superseded` 样式；后端 `list_plans` 的 status 过滤枚举补 `superseded`。
- **备注**：旧方案 `shopping_list` 行仍留在库内（不影响展示，当前规划只读最新 fixed）；如需清理可后续加「取代时同步失效旧清单」。

## BUG-019 · 对话 markdown 正文块间空行（pre-wrap 泄漏到 AI 气泡）

- **现象**：AI 回复的 markdown 正文里，每个段落 / 小节标题之间都多出一行空行，标题上下尤其明显，整体稀疏、观感差。
- **层面**：前端渲染（CSS）。
- **根因**：[base.css](github仓库/frontend/src/styles/base.css) 给 `.msg.ai .bubble` 设了 `white-space: pre-wrap`（本意是给**用户**纯文本气泡保留换行），但 AI 气泡里是 `v-html` 渲染的 markdown HTML。markdown-it 输出的每个块（`<p>` / `<h3>`）之间夹着一个 `\n` 文本节点，正常 `white-space: normal` 下会被折叠，`pre-wrap` 却把它保留成可见空行 → 块与块之间凭空多一行。
- **状态**：已闭环。
- **修复**：
  1. [ChatMessage.vue](github仓库/frontend/src/components/chat/ChatMessage.vue) 给 `.md` 加 `white-space: normal`，折叠块间换行；
  2. 补段落间距：`.bubble .md :deep(p) { margin: 0 0 8px }`（提升优先级，压过 base.css 的 `.msg.ai .bubble p{margin:0}`），标题间距 `12px 0 4px`；
  3. 兜底：[markdown.js](github仓库/frontend/src/utils/markdown.js) 新增 `normalizeSpacing`（裸小节标题「能量/蛋白…」提升为 `##`/`###`、连续 3+ 空行压成 1 段、去行尾空格）。

## BUG-020 · 周餐卡 21 个餐位平铺、不按天分组（Agent 丢 slot_date）

- **现象**：发「生成一周食谱」后，对话里的餐卡把 7 天 × 早/午/晚共 21 个餐位连续平铺输出，分不清对应哪一天，长文本观感差；前端本已写好的「按天折叠」周餐卡（`week-list`）一直没被触发。
- **层面**：Agent blocks.py（字段丢失）→ 前端分组退化。
- **根因**：[agent/blocks.py](github仓库/agent/blocks.py) 的 `_slot_view` 转 `meal_card` 时**丢掉了 `slot_date` / `display_order`**，且 `meal_card_block` 硬写 `days: []`。前端 [schema.js](github仓库/frontend/src/utils/schema.js) 的 `groupDays` 按 `slot_date` 分组时全部落到空日期 → 21 餐位归成「1 天」→ `isMultiDay=false` → 走「一日三餐」平铺分支。
- **状态**：已闭环。
- **修复**：
  1. `_slot_view` 补齐 `slot_date` / `display_order` / `target_macro` 透传，前端 `groupDays` 得以按天分组、触发折叠列表；
  2. [MealCardBlock.vue](github仓库/frontend/src/components/renderer/blocks/MealCardBlock.vue) 折叠默认展开「今天」（找不到回退第一天）；
  3. [schema.js](github仓库/frontend/src/utils/schema.js) `groupDays.is_today` 由 `new Date().toISOString()`（UTC）改为本地 `todayIso()`，修正 UTC+8 凌晨「今天」判定偏移。

## BUG-021 · 「当前规划」点「查看膳食报告」只切面板、无动作

- **现象**：「当前规划」面板点「📊 查看这份方案的膳食报告 →」，右侧只切到「膳食报告」面板，什么都没发生——已有方案级复盘不会弹出，没有复盘也不会触发对话生成。
- **层面**：前端交互。
- **根因**：[CurrentPlanPanel.vue](github仓库/frontend/src/components/tools/panels/CurrentPlanPanel.vue) 的 `openReport()` 只有一句 `panel.open('report')`，把面板切成「膳食报告」；但该面板的 `/nutrition/report/list` 只返回 week/month/custom 周期报告（[nutrition.py](github仓库/backend/app/routers/nutrition.py) `report_type IN ('week','month','custom')`），**不含方案级复盘**（`report_type='plan'`），所以跳过去匹配不到任何东西。
- **状态**：已闭环。
- **修复**：`openReport()` 改为：先用 `fetchReport({ mealPlanId })` 读方案级复盘 → 有则直接 `ui.reportPayload + ui.reportOpen` 弹报告弹窗；无且方案未固定则提示「先确认方案」（draft/candidates 无已选候选，无法分析）；无且已固定则 `chat.send(PHRASE.report)`（「生成方案膳食报告」，对话为唯一入口）走 Agent 生成并落库。按钮加「正在查看…」loading/禁用态。

## BUG-022 · 微量「超标」误判：超过推荐量 100% 即判超标（应对 UL 判）

- **现象**：膳食报告里某微量只要摄入超过推荐量（RNI/AI）的 100% 就被标「超标」。例如钙成人 RNI 800mg，吃到 900mg 就红字「超标」——但 UL 是 2000mg，900mg 完全在安全范围。
- **层面**：后端营养判定 + 前端展示。
- **根因**：[nutrition.py](github仓库/backend/app/routers/nutrition.py) 的 `_micro_summary` 用 `covered > 100`（占推荐量百分比 >100%）判「超标」；而「超标」的正确口径是超过**可耐受最高摄入量（UL）**。且 `_load_reference` 的 SELECT 把库里的 `ul_value` 字段丢了（[core.nutrient_reference](github仓库/database/02_数据库结构_diet_agent_v1.2r2_合并版.sql) 本来就存了 DRIs 2023 的 UL）。前端 `microView` 的备注「已超 X」也是拿 `gap = intake - target`（对推荐量）算的，语义同样错。
- **状态**：已闭环。
- **修复**：
  1. `_load_reference` 补选 `ul_value`；
  2. `_micro_summary` 判定改为：`intake > ul`（且 `ul` 非空）才判「超标」，`covered>=80` 判「达标」，否则「不足」；输出补 `ul` 字段。B1/B2 等无 UL 的微量因此不再可能被误判超标；
  3. 前端 [schema.js](github仓库/frontend/src/utils/schema.js) `microView` 的备注改为由 `status` 驱动：超标显示「超过每日上限 X」，不足显示「还差 X」，其余「已达标」，并把 `ul` 透传；
  4. `_achievement`（报告达标率环）的单日「达标」由 `v >= target`（≥100%）统一为 `v >= 0.8*target 且未超 UL`，与 `_micro_summary` 口径一致。

## BUG-023 · 一餐搭配「选项切换」不灵敏：点候选要等几秒或点多次才切

- **现象**：单餐搭配卡片里点 2~3 个候选之间的切换，总要过一会才真正切换，或者要点好几下才有反应。
- **层面**：前端交互 + Agent 叙事链路（跨三层）。
- **根因**（两点叠加）：
  1. **叙事 LLM 白等**：点候选走 [MealCardBlock.vue](github仓库/frontend/src/components/renderer/blocks/MealCardBlock.vue) 的 `pickCandidate` → `chat.silentAction` → 同一套 `/api/agent/chat` SSE 流。[agent/main.py](github仓库/agent/main.py) 的 `_stream` **永远先让 DeepSeek 流式生成一段叙事正文**（`stream_reply` 真调 LLM，数秒），之后才发 `meal_card`、最后 `done`。而前端 `silentAction` 只消费 `meal_card`、正文被直接丢弃，却仍要**等正文流完才收到 `done`**、才把 `sending` 置回 false——真正的切换被叙事拖慢数秒。
  2. **等待期点击被静默吞掉**：等待期间 `chat.sending=true`，[pickCandidate 的守卫](github仓库/frontend/src/components/renderer/blocks/MealCardBlock.vue#L200) 直接 return，无任何反馈，表现为「点好多次才切」。
- **状态**：已闭环。
- **修复**：给静默按钮动作（换一换 / 选用 / 确认）加 `silent` 标记，一路透传 `前端 → 后端 → Agent`，让 Agent 跳过 LLM 叙事、直接落卡 + done，把数秒压到几十毫秒；同时前端对「点已选中候选」做无操作兜底，避免误弹「选用失败」。
  1. 前端 [agent.js](github仓库/frontend/src/api/agent.js) `streamChat` 支持 `silent`，请求体带 `silent:true`；
  2. 前端 [chat.js](github仓库/frontend/src/stores/chat.js) `silentAction` 传 `silent:true`；
  3. 后端 [chat.py schema](github仓库/backend/app/schemas/chat.py) `ChatRequest` 增 `silent: bool = False`，[chat.py 路由](github仓库/backend/app/routers/chat.py) 透传给 Agent；
  4. Agent [main.py](github仓库/agent/main.py) `AgentChatRequest` 增 `silent`，`_stream` 在 `silent` 时跳过叙事段，直接发 block + done；
  5. 前端 [MealCardBlock.vue](github仓库/frontend/src/components/renderer/blocks/MealCardBlock.vue) `pickCandidate` 对已选中候选直接 return。
- **备注**：普通对话（打字/固定话术走 `send`）不传 `silent`，叙事照旧，不受影响；`silent` 缺省 false，对既有调用方向后兼容。

## BUG-024 · Agent 生成方案后引导「去当前规划面板看餐卡」，但当前规划存的是已固定方案

- **现象**：生成一日三餐/单餐后，Agent 正文会写「你可以到右侧『当前规划』面板看看餐卡」；但「当前规划」面板语义是**已固定（fixed）的方案**，刚生成的候选（candidates/draft）只在对话里的餐卡呈现，不在「当前规划」面板——引导与实际不符。
- **层面**：Agent 叙事引导文案。
- **根因**：[agent.py](github仓库/agent/agent.py) 生成分支的 `context` 引导行写死「右侧「当前规划」面板可查看」；换候选分支的 `fallback` 也带「(可在面板中查看当前规划)」。这两句把「待确认候选」误指到「当前规划」面板，LLM 照抄进正文。
- **状态**：已闭环。
- **修复**（改 [agent.py](github仓库/agent/agent.py) 三处文案，让 LLM 引导与真实闭环一致）：
  1. 生成分支引导改为「餐卡已在对话里展示，可直接点「换一换」换候选；点「确认方案」固定后，才会同步到右侧「当前规划」面板并生成食材清单」；
  2. 换候选兜底改为「餐卡已更新，可以继续换，或点「确认方案」固定」（去掉「可在面板中查看当前规划」）；
  3. 闲聊兜底「功能面板可在左下角菜单中找到」→「右侧工具栏可打开食材清单、当前规划、膳食报告等面板」（面板本就在右侧图标栏）。
- **备注**：仅改叙事文案，不涉及后端 `current_plan` 返回逻辑。若后续想进一步收紧语义（`/meal-plan/current` 只回 fixed、不回 candidates），可作为独立项处理，与本次 Agent 引导修复解耦。

## BUG-025 · 点「换一换」右侧工具栏整体刷新（换候选只改草稿却触发四面板重载）

- **现象**：在餐卡点「换一换」或「选用候选」后，右侧工具栏四个面板（食材清单/当前规划/历史方案/膳食报告）一起刷新（骨架屏闪一下）。
- **层面**：前端面板刷新触发。
- **根因**：[chat.js](github仓库/frontend/src/stores/chat.js) 的 `silentAction`（换候选/选用专用）在结束时调用 `panel.bump()` → `revision++`；四个面板都 `watch(() => panel.revision, load)`（[CurrentPlanPanel.vue](github仓库/frontend/src/components/tools/panels/CurrentPlanPanel.vue#L255) 等），于是每次换候选都整体重载。但换候选只改**草稿候选的选中项**，不改固定方案、食材清单、历史方案列表、膳食报告，没必要刷新这四块。
- **状态**：已闭环。
- **修复**：
  1. [chat.js](github仓库/frontend/src/stores/chat.js) `silentAction` 去掉 `panel.bump()`（换候选/选用不再触发全局刷新）；
  2. [CurrentPlanPanel.vue](github仓库/frontend/src/components/tools/panels/CurrentPlanPanel.vue) 面板自己的「换一换」按钮，换完后本地 `load()` 刷新自身（因为它可能正在展示这份「待确认」草稿，需要看到新候选）。
- **备注**：`send()`（生成/确认/报告）仍保留 `panel.bump()`，这些动作确实改了固定方案/清单/历史/报告，需要刷新。若后续把 `/meal-plan/current` 收紧成只回 fixed，面板里「待确认」草稿与换一换按钮都会消失，本项语义将彻底一致。

## BUG-026 · 症状咨询检索为空仍追加「由文献库提供参考」假出处

- **现象**：用户问症状（如「乏力 掉发」），Agent 回复末尾固定带「(注：以上信息由文献库提供参考，不可替代专业医疗诊断…)」；但后端 `reverse-nutrition` 实际返回 `items:[]`（未检索到任何文献）。用户追问「你的知识库检索干嘛用」，LLM 只能自曝「我这边没有文献检索这回事」——「文献库提供参考」成了无中生有的假出处。
- **层面**：Agent 叙事（反向营养分支）。
- **根因**：[agent.py](github仓库/agent/agent.py#L1152-L1171) `reverse_nutrition` 分支把 `suffix` 写死成「由文献库提供参考」，无论 `content` 是否为空都追加；而后端 [agent.py](github仓库/backend/app/routers/agent.py#L160-L175) 的反向营养只走 `_search_knowledge` 关键词兜底、未接 `symptom_nutrient_map`，对「乏力 掉发」这类症状命中为空。于是「声称有出处」与「实际无检索」矛盾，直接违反「可溯源 / 零编造」铁律。
- **状态**：已闭环。
- **修复**：`reverse_nutrition` 分支按 `content` 是否为空分流 `suffix`——有检索线索才写「以上营养线索来自知识库检索」；为空写「未检索到具体文献，以上为通用营养学常识」；两者都保留「仅供参考、不构成诊断、建议就医」。
- **备注**：根治还需 IMP-036（`symptom_nutrient_map` 接线）——接线后症状咨询能真正命中映射、拿到真实来源，本项的后缀分流才不会「永远走空分支」。

## BUG-027 · RRF 混合检索丢 source/source_id（可溯源落空）

- **现象**：`POST /api/agent/rag-query` 返回的每条 `RagItem` 的 `source`/`source_id` 均为 `null`，而库内 `knowledge.knowledge_doc` 43/43 都有 `source`（如 `营养素知识库/nutrients.json`）。知识问答拿不到出处，前端 / LLM 无法「标注来源」。
- **层面**：后端检索 + DB 检索函数。
- **根因**：[14_RAG向量化_v1.2r1.sql](github仓库/database/14_RAG向量化_v1.2r1.sql#L149-L158) 的 `knowledge.search_documents` 返回列只有 `knowledge_doc_id/title/category/content/score/vector_rank/text_rank/vector_similarity`，**不含 `source`/`source_id`**；[agent.py](github仓库/backend/app/routers/agent.py#L104-L150) `_search_hybrid` 构造 `RagItem` 时也未映射这两列。关键词兜底 `_search_knowledge` 有 source，但实际走的是混合路径，于是来源被丢。
- **状态**：已闭环（11-19 Anna 修复 `4f6c937`，测试 LIVE L-05 PASS 后关闭 issue #12）。
- **修复**：采用应用层回查方案——`_search_hybrid` 拿到 `knowledge_doc_id` 列表后，一次 `SELECT source, source_id FROM knowledge.knowledge_doc WHERE knowledge_doc_id IN (...)` 补齐，不 DROP/CREATE 函数、不动权限、无需随部署批迁移；回查异常只置空 source 并打 warning，不拖挂检索主链路。keyword_fallback 分支本就带 source，两路行为一致。
- **验收**：`4f6c937` 代码验收 PASS；新域名 `retail-sixth-beauty-illustration.trycloudflare.com` 上 `verify_gd3_live.py` 的 L-05（query 换「主食」、missing 按 `kind=="doc"` 过滤）doc=5、source 缺失 0；G-D3 LIVE 7/7、G-D 15/15、G-D2 4/4。

## BUG-028 · 过敏原「海鲜」「麸质」勾选后不拦截对应菜品（词表映射缺口）

- **现象**：档案页过敏原选项只有 6 个——`['花生','牛奶','海鲜','鸡蛋','麸质','无']`（[ProfileModal.vue](github仓库/frontend/src/components/profile/ProfileModal.vue#L231)），但数据侧 `core.ingredient.allergens` 用的是细标签（`鱼类 / 软体贝类 / 甲壳类水产 / 小麦 / 麸质 / 大豆 / 芝麻 / 牛奶 / 鸡蛋`）。结果是：
  - 勾「**海鲜**」→ 鱼类、软体贝类、甲壳类水产三类菜**全部放行**（清蒸黄花鱼、白灼鱿鱼、白灼虾都能进方案）；
  - 勾「**麸质**」→ 标签写作「小麦」的菜（白馒头 / 切片面包 / 清汤面 / 疙瘩汤）放行；
  - 勾「花生 / 牛奶 / 鸡蛋」正常。
- **实测**（离线纯函数，零 DB）：9 组「勾选 × 菜品标签」对照，**5 组不拦截**——海鲜→鱼类、海鲜→软体贝类、海鲜→甲壳类水产、麸质→小麦、小麦→麸质（前三条是真实用户路径，「小麦」不在前端选项里）。
- **层面**：规则引擎硬过滤（后端）。
- **根因**：[candidates.py](github仓库/backend/app/services/rule_engine/candidates.py#L77-L85) 的 `aliases` 是**函数内硬编码字典**，只有 11 条：`鱼→鱼类、牛奶→牛奶、乳制品→牛奶、奶→牛奶、蛋→鸡蛋、虾→甲壳类水产、蟹→甲壳类水产、贝类→软体贝类、大豆→大豆、黄豆→大豆、花生→花生`。
  - 缺「海鲜」这一**一对多**映射（一个用户选项对应三个数据标签）；
  - 缺「麸质 ↔ 小麦」双向映射，而两种写法在库内并存（DB 食材表用「麸质」，`meal_templates` 主食模板 055/062/063/065 标「小麦」）。
  - 兜底的 `allergen in name_blob`（菜名/配料名命中）救不了：菜名里不会出现「海鲜」「麸质」这两个词。
- **状态**：已修（2026-11-19）。
- **修复**（采纳建议 A）：`candidates.py` 内联 `aliases` 字典升级为模块常量 `ALLERGEN_ALIASES: dict[str, set[str]]`（一对多），`hard_filter_reasons` 匹配改为「用户选项 canonical 集合 ∩ 菜品 strict_allergens 展开集合」交集非空即命中；`海鲜 → {鱼类,软体贝类,甲壳类水产}`，`麸质 ↔ 小麦` 双向。测试 [test_rule_engine_unit.py](github仓库/backend/tests/test_rule_engine_unit.py) 两组 xfail 已摘除、转正式回归用例。9 组对照全部拦截通过。
- **备注**：**P1（过敏安全）**。前端 6 个选项里原 1 个（海鲜）完全失效、1 个（麸质）部分失效，用户是海鲜/麸质过敏时会被推上致敏菜。后续数据侧若新增过敏原写法（如「含麸质的谷物」），须同步维护 `ALLERGEN_ALIASES` 这张表。与 BUG-026/027 无耦合。

## 附：元问题（非单个 bug）

本轮 6 个缺陷几乎同一病根——**后端/Agent 实际吐出的字段与「输出契约 v1.2」约定对不上**（字段缺失、字段名不一致、类型不一致）。建议 Agent 岗 + 后端岗按契约逐字段对一遍，否则还会继续冒出「食材清单缺名」「报告字段错位」等同款问题。

## BUG-029 · 停止生成后消息上方残留「正在生成配餐方案」状态

- **现象**：对话流式生成中，点输入框的「停止生成」后，AI 气泡上方仍保留带脉冲圆点的「正在生成配餐方案」思考步骤条，与下方的「已停止生成」提示矛盾，看起来像还在生成。
- **层面**：前端（对话流渲染）。
- **根因**：[chat.js](github仓库/frontend/src/stores/chat.js) 的 `send()` 在 `AbortError`/`CANCELED` 分支只把 `aiMsg.status` 置为 `'stopped'`，未清空 `aiMsg.thinking`；而 [ChatMessage.vue](github仓库/frontend/src/components/chat/ChatMessage.vue#L14-L16) 的思考步骤条只判断 `message.thinking` 是否有值，不看 `status`，导致停止后仍显示上次 `status` 事件写入的阶段文字。
- **状态**：已修（2026-11-20）。
- **修复**：`AbortError`/`CANCELED` 分支补 `aiMsg.thinking = ''`；另在流正常结束但未收到 `done` 事件的兜底分支同样清空 `thinking`，杜绝同类残留。

## BUG-030 · 确认方案遇同期固定方案冲突时，只弹裸警告、无「替换/取消」按钮

- **现象**：已有同期 fixed 方案时，点餐卡「确认方案」按钮 → 只弹一条 ElMessage toast「已有覆盖同期的已固定方案（id=85）…」，没有可点的「替换/取消」，用户看起来像「被卡住、无法修改」。
- **层面**：Agent 静默路径 + 前端卡片确认 + 后端文案。
- **根因**：餐卡「确认方案」走 `chat.silentAction`（静默动作）。Agent [main.py](github仓库/agent/main.py) 的静默守卫只认 `meal_card`，而 confirm 遇到 2005 冲突时 Agent 返回的是 `quick_actions`（替换/取消）块，被守卫判 `matched=False` 后降级成 `error(2003)`，只透传 `text`、把 `quick_actions` 块丢弃；前端 `silentAction` 收到 error → throw → `onConfirm` 用 ElMessage 弹裸文案。同时文案泄露内部主键 id（IMP-031 已记）。
- **状态**：已修（2026-11-20）。
- **修复**：
  1. [main.py](github仓库/agent/main.py) 静默守卫：confirm 冲突（结果含 `quick_actions`）时保留 2005 码而非 2003，供前端区分。
  2. [chat.js](github仓库/frontend/src/stores/chat.js) `silentAction` 透出 `errorCode`，抛错时挂到 `err.code`。
  3. [MealCardBlock.vue](github仓库/frontend/src/components/renderer/blocks/MealCardBlock.vue) `onConfirm`：捕获 `code===2005` 时退回对话路径 `chat.send('确认当前方案')`（不带 context，避免后端把 `current_plan` 当聊天卡下发），并加 `confirming` 状态让按钮在确认/追问期间禁用，避免重复点。
  4. [mealplan.py](github仓库/backend/app/routers/mealplan.py) 冲突文案去掉内部 id，改用户向表述（对应 IMP-031）。
  5. [agent.py](github仓库/agent/agent.py) 冲突追问定位：confirm 遇 2005 时把目标方案 id 记进会话态 `_pending_confirm_plan_id`，`_operation_plan` 在多方案且无 context 时用它兜底定位；「替换/取消」命中后清除。这样裸话术「替换」在多方案场景也能定位。
  6. [ActionsBlock.vue](github仓库/frontend/src/components/renderer/blocks/ActionsBlock.vue) 「替换/取消」改一次性按钮：点过一次即禁用，避免重复点出第二次追问。
  7. [agent.py](github仓库/agent/agent.py) 「替换」成功后的回复改**确定性文案**（`text` 而非 LLM `narration`）：此前「替换」这个裸词交给 LLM 叙事，会被误读成「待确认替换范围」再追问一次，反而诱导用户继续输入「替换午餐」撞上「已固定不可改」。现在直接回「已确认，方案已生效。已取代同期的旧方案。」+ 固定后的餐卡。
- **备注**：能力本身一直都在（`replace=true` → 旧方案标 `superseded`），只是按钮路径先把选择入口吞了、再把方案定位丢了、最后把成功文案交给了容易跑偏的 LLM。修复后链路为：卡上「确认方案」→ 冲突 → 气泡出现「替换/取消」→ 点「替换」携带 Agent 记住的目标方案 id 完成取代并给出确定文案。

---

## BUG-031 · 早/晚能量占比 25/35 与规范 30/30 不符

- **现象**：默认三餐方案的早餐能量按日能量 25% 算、晚餐按 35%，而规范口径是「早 30% / 午 40% / 晚 30%」。早餐整体低估、晚餐高估 5 个百分点日能量。
- **层面**：规则引擎。
- **根因**：`backend/app/services/rule_engine/models.py:23` 写死 `DEFAULT_MEAL_RATIOS = {"早": 0.25, "午": 0.4, "晚": 0.35}`，与 `backend/app/services/rule_engine/targets.py:6` 的 docstring 及 CLAUDE.md §5「早 30%/午 40%/晚 30%」矛盾；`targets.py` 用该 ratio 推导各餐 kcal/蛋白/脂肪/碳水/油盐上限。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：改为 `{"早": 0.30, "午": 0.40, "晚": 0.30}`；确认 `targets.py` 与 `nutrition.py` 引用的是同一常量，避免再出现「注释一个口径、常量另一个口径」。

## BUG-032 · 缺钠(null)被当硬排除，候选被静默丢弃（违反 null≠0）

- **现象**：只要一道菜任一食材缺钠（`sodium_mg=NULL`），这道菜及其组合就被当硬失败整组丢弃，候选池缩小，极端时正餐/早餐出现「无合法候选」；同时 `_score` 里的 `oil_salt_unknown` 告警分支永远不可达（死代码）。
- **层面**：规则引擎（候选生成）。
- **根因**：`backend/app/services/rule_engine/candidates.py:213-220` 的 `hard_budget_failures` 对「任一 `sodium_mg` 为 None」直接返回 `total_sodium_unknown` 硬失败；`candidates.py:452` 与 `:541` 在打分前 `if hard: continue` 整体淘汰。SQL 层对钠做 NULL 传播（一道菜一个食材缺钠→整道菜 `sodium_mg=None`），所以命中面很大。这与函数自身 docstring「Missing values stay unknown. Reject only if known values already exceed the limit」直接矛盾，也违反铁律「null≠0（未知不是 0，更不是可安全排除）」。
- **状态**：已修（2026-11-21 代码审查发现并修复）。
- **修复建议**：钠缺失不产生硬失败，改为进入 `_score` 的 `oil_salt_unknown` 告警分支（提示「钠数据不完整」）；仅当**已知**钠折算的盐当量超过油盐上限时才硬拒。同源问题也波及 `local_edit.py`（换一换对缺钠菜抛硬约束错误）。
- **修复（2026-11-21）**：四处「缺钠当硬排除」全部改为「仅已知钠超盐当量上限才硬拒」，缺钠走 `oil_salt_unknown` 告警——
  1. `candidates.py` `hard_budget_failures`：`any(sodium is None)` 分支删除，改为 `all(... is not None)` 时才判超限；
  2. `candidates.py` `_within`：`salt_equivalent is None` 不再追加 `total_sodium_unknown`；
  3. `meal_templates.py` `shortlist_combos`：`any(sodium is None) or 超限` 改为 `all(... is not None) and 超限` 才拒绝；
  4. `local_edit.py` `evaluate_portions`：硬拒元组删除已死产的 `total_sodium_unknown`。
  同步改 `test_v21_foundation.py`：删掉「缺钠→空候选」的旧断言，补「缺钠→非空候选 + `oil_salt_unknown` 标记」断言（对齐油缺失的既有行为）。全量后端测试 87 passed、无回归。**注**：实测当前 213 道菜钠数据已补齐（`44_确定不含营养素补零` 已覆盖），故本 bug 在现库为「潜伏」——但代码与 docstring/铁律一致化后，未来补录缺钠菜式不再被静默丢弃。

## BUG-033 · 跨日微量平衡查错时间窗口（查自身未来日期）

- **现象**：生成未来 1~7 天的方案时，`recent_micro_balance` 在新方案自身的（未来）日期上基本没有已固定餐 → 窗口总量≈0 → 7 种关键微量全被误判「不足」，并按 `window_days`（默认 7 天）目标放大缺口，触发无谓「补位」与误导性「低补」提示。
- **层面**：规则引擎（跨日微量平衡）。
- **根因**：`backend/app/services/rule_engine/pipeline.py:332-340` 把 `request.start_date / end_date` 直接当回溯窗口查；正确口径见 `backend/app/routers/nutrition.py:653`：`window_start = plan["start_date"] - timedelta(days=window_days - 1)`，即**往前回溯**而非查方案自身区间。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：`pipeline.py` 改按 `start_date - (window_days - 1)` 到 `end_date` 的回溯窗口查询；并核对 `window_days` 默认值与 `compute_balance` 的日目标乘数一致。

## BUG-034 · 清真/伊斯兰忌口漏排除猪肉「里脊/肉片/肉末」菜

- **现象**：宗教忌口含「清真/伊斯兰」的用户，仍会被推荐「彩椒里脊丝」「木耳炒肉片」「肉末豆腐」等以猪肉为原料的菜。
- **层面**：规则引擎（硬约束过滤）。
- **根因**：`backend/app/services/rule_engine/models.py:56-61` 的清真/伊斯兰关键词为 `("猪","五花","培根","火腿","香肠","腊肉","排骨","肉肠")`，刻意不含「肉」以免误伤牛羊，但因此漏掉以「里脊/肉片/肉末」命名的猪肉菜；`backend/app/services/rule_engine/candidates.py:109-114` 的 `hard_filter_reasons` 只对 `name_blob`（菜名+食材名）做子串命中，完全不看 DB 侧结构化的 `family` 字段。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：宗教过滤增加结构化兜底——优先用 DB 的 `family`/猪肉标签判断，或对「里脊/肉片/肉末」这类词结合食材成分做更细判定，避免「宁可漏杀猪肉、不可误杀牛羊」的现状反过来漏掉猪肉菜。

## BUG-035 · 已确诊疾病(confirmed_conditions)未参与候选硬过滤

- **现象**：档案 `conditions` 里有已确诊疾病（如糖尿病/痛风，status=confirmed）时，候选生成不受任何影响——疾病这条「硬排除」铁律在确定性层没有落地。
- **层面**：规则引擎（硬约束）。
- **根因**：`backend/app/services/rule_engine/targets.py:370/390` 只把 `confirmed_conditions` 写进 `Targets` 与 `condition_note`（文案），`candidates.py:92-135` 的 `hard_filter_reasons` 从未引用它；`repository.py` 也未加载 `v_production_condition_rules`（`routers/conditions.py` 暴露的疾病→营养素/食材规则）。
- **状态**：已闭环（2026-11-25 决定只做痛风 L0，其余病种不做）。痛风 L0 硬排除仍保留——`repository._DISH_SQL` 聚合 `ingredient.purine_level` 到 `DishFacts`，`candidates.CONDITION_HARD_FILTER` 对「gout + 高嘌呤」硬排除；`疾病硬过滤口径提案.md` 与硬约束画像回归测试已删，宗教/厨具硬过滤一并下线（见 IMP-072~074）。
- **修复建议**：确认「疾病规则」是否在本轮范围；若是，接入疾病→营养素/食材排除规则到候选硬过滤。
- **数据口径提醒（待数据岗复核）**：现库 `purine_level=高` 的食材含 `鸡胸肉`（8 道生成池菜被其驱动排除，占生成池 15/100 道）。鸡胸肉嘌呤约 140mg/100g 属「较高」而非「高」，若数据岗下调为「较高」，痛风 L0 排除会从 15 道降到约 8 道、且不误杀鸡胸肉这类优质蛋白；请数据岗定夺。

## BUG-036 · 对话建档几乎必然 422 静默失败，宗教忌口/厨具从不落库

- **现象**：无档案用户说「我是男的，想减脂」这类不全信息 → LLM 对缺失字段填 0 → 后端 422 → `except: pass` 静默吞掉 → 用户只得到笼统追问「我还不太了解你的身体情况…」，而非按铁律 7 追问具体缺项；即使用户在对话里说了清真忌口/厨具，也不会入库。
- **层面**：Agent（对话建档）。
- **根因**：`agent/agent.py:1015-1038` 的 `_INTENT_SYSTEM` 让 LLM 对未提供字段填 `{"age":0,"height_cm":0,"weight_kg":0}`；`backend/app/schemas/profile.py:13-34` 的 `ProfileUpsertRequest` 要求 `gender(男/女)、age(10~100)、height_cm(120~220)、weight_kg(30~200)、goal_code` 全必填合法，填 0 必 422。同时 `upsert_profile` 从不传 `religious_ethical / cooking_equipment`，且 `_INTENT_SYSTEM` 的 profile 结构里根本没有这两项 → 硬约束信息丢失。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：① 建档缺项走 `needs_clarification` 追问具体缺项（铁律 7），不要静默吞 422；② `_INTENT_SYSTEM` 的 profile 结构补 `religious_ethical / cooking_equipment` 并透传后端；③ 后端 `except Exception: pass` 至少打日志、不吞错。

## BUG-037 · local_edit_only 误拦截「整份重新生成」请求

- **现象**：用户已有方案时说「重新生成一周食谱」或「重新安排今天三餐」→ 被错误拒绝为「你指定的是局部修改…我不会重新生成整份方案」。
- **层面**：Agent（意图路由）。
- **根因**：`agent/agent.py:876-878` 的 `local_edit_only` 只要消息含「重新(安排|生成|排)|重排|换成…」且对话里已有方案（`le.registry(state)`）就置 True，未排除「整份重新生成」这类全新方案请求；`regenerate_flow.py` 的 `is_new_plan_request` 已正确识别 `fresh=True`，但 `_tool_exec` 用的是重算的 `local_edit_only`，仍拦截。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：`local_edit_only` 排除 `is_new_plan_request`（fresh）的情况；或先判 fresh 再判 local_edit_only。

## BUG-038 · 报告自定义日期区间字段名不匹配（start/end vs period）

- **现象**：消息未命中正则报告关键词、由 LLM 归类 `report` 且 `scope="custom"` 时，`period_start=None` → 后端抛「custom 报告需提供 period_start 与 period_end」→ 用户看到「膳食报告生成失败」。
- **层面**：Agent（报告链路）。
- **根因**：`agent/agent.py:66-67` 的 `_INTENT_SYSTEM` 规定报告日期用 `start_date/end_date`，但 `agent.py:1241-1245` 的 report 分支读的是 `intent.get("period_start")/("period_end")`。正则路径返回 `period_start/period_end`，LLM 路径返回 `start_date/end_date`，两路径字段名不一致。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：统一字段名（正则路径与 LLM 路径对齐后再进 `period_analysis`）。

## BUG-039 · 单菜替换硬编码 allow_approximate=True，未经同意落库近似结果

- **现象**：用户点名换一道菜、唯一可行解是「营养近似」结果时，Agent 不经追问直接落库，违反「可明确同意近似结果后再试」与 data_quality 三态语义。
- **层面**：Agent（局部修改）。
- **根因**：`agent/local_edits.py:112-114` 无条件 `payload['allow_approximate'] = True`，与紧邻注释「Do not auto-authorize nutrition relaxation」矛盾；后端 `replace_dish` 只有在 `allow_approximate=True` 时才放过 `macro_range_relaxed` 近似候选。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：近似结果需先追问用户同意再落库（与 `regenerate_slot` 的「近似需同意」口径一致）。

## BUG-040 · swap_candidate 多日方案无法定位餐位（缺日期参数）

- **现象**：一周方案下用户说「把早餐换成清淡的」，LLM 调 `swap_candidate(meal_type=早餐)`，`_find_slot` 命中 7 个早餐 → 返回 None → 「没找到对应的餐位」。
- **层面**：Agent（槽位定位）。
- **根因**：`agent/agent.py:807-809` 的 `swap_candidate` 工具只带 `meal_type/prefer`，无日期或「第几天」参数；`agent.py:351-354` 的 `_find_slot` 在 `matches` 数 ≠1 时返回 None。同意图下 `regenerate_slot` 有 `day_index/slot_date` 定位，`swap_candidate` 缺失，定位能力不一致。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：`swap_candidate` 增加 `day_index/slot_date` 定位，与 `regenerate_slot` 对齐。

## BUG-041 · Agent 直连 /chat 异常只发 error 不发 done

- **现象**：直接消费 Agent 8001 `/chat` 的客户端若依赖 `done` 结束流，会在异常后挂起。当前前端经后端 `chat.py` 代理时被后端的 `finally` 补发 `done` 掩盖，故只在直连 Agent 时暴露。
- **层面**：Agent（SSE 协议）。
- **根因**：`agent/main.py:83-85` 的 `agent_task.result()` 抛异常时只 `yield error` 后 `return`，没有终止性 `done`；而同文件静默动作失败路径（`main.py:113-115`）是 `error+done` 成对下发，两处不一致。
- **状态**：已修（2026-11-21 代码审查发现并修复）。
- **修复建议**：异常路径补发 `done`，保持「任何流都以 done 收尾」的契约。
- **修复（2026-11-21）**：`agent/main.py` `_stream` 的 `agent_task.result()` 异常分支在 `yield error` 后补 `yield done({"finish_reason":"error"})`，与同文件静默失败路径（error+done 成对）对齐。至此 Agent 三条收尾路径（正常 / 静默失败 / 异常）均以 `done` 结束。

## BUG-042 · _parse_date_range 跨年日期区间解析错误

- **现象**：「复盘 12月30日 到 1月2日」被解析成同年 1月2日~12月30日（跨整年），报告窗口完全错误。
- **层面**：Agent（日期解析）。
- **根因**：`agent/agent.py:127-141` 的 `_parse_date_range` 一律用 `date.today().year`，且 `end < start` 时直接交换（把「12-30 → 次年 1-2」当成「1-2 → 12-30」）。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：当 `end` 月 < `start` 月时视为次年；跨年区间不要简单交换。

## BUG-043 · 发送与会话历史懒加载竞态，流式消息整组丢失

- **现象**：切到某个会话（触发历史懒加载）后立刻输入并发送 → 历史返回时整组覆盖 `session.messages`，刚 push 的用户消息连同正在流式渲染的 AI 消息一起脱离渲染树；且 `_hydrated` 已置 true 不再重拉，消息**永久丢失**，需整页刷新才能恢复。
- **层面**：前端（chat store）。
- **根因**：`frontend/src/stores/chat.js:125-137` 的 `hydrateSession` 异步返回后 `session.messages = items.map(toMessage)` **整数组覆盖**；`send` 既不 `await` 也完全不感知 `session._loading`。
- **状态**：已修（2026-11-21 代码审查发现并修复）。
- **修复建议**：`send` 前 `await hydrateSession`；或在 `hydrateSession` 覆盖时保留本地尚未落库的消息（按临时 id 过滤）。
- **修复（2026-11-21）**：`hydrateSession` 改为「已在加载时返回在途 Promise」——`session._hydratePromise` 记录在途加载，`_loading=true` 时直接 `return session._hydratePromise`，保证调用方能等到同一趟加载而非立即返回；`send` 在 push 本轮 user/ai 消息前先 `if (conversationId != null && !_hydrated) await hydrateSession(session)`，历史先就位、再追加本轮消息，杜绝整组覆盖。三个场景走查：切会话立刻发（等待在途加载）、已加载会话（跳过）、新草稿 conversationId=null（跳过）均正确。

## BUG-044 · done 事件无条件覆写 error 状态

- **现象**：任何业务错误（2002/2006/3001…）后消息最终 `status='done'`；若错误发生前已收到 `status` 思考步骤，`ChatMessage.vue` 的思考折叠记录（要求 `status==='done'`）会把「已生成方案…」显示在错误气泡旁，看起来像成功。
- **层面**：前端（SSE 状态机）。
- **根因**：后端 `chat.py:378-385` 在 `finally` 中总在 error 事件之后补发 `done`；`frontend/src/stores/chat.js:343-349` 的 done 分支无条件 `aiMsg.status='done'`，把刚设置的 `status='error'` 覆盖。
- **状态**：已修（2026-11-21 代码审查发现并修复）。
- **修复建议**：done 分支尊重已有 error 态（仅当非 error 时才置 done）。
- **修复（2026-11-21）**：`frontend/src/stores/chat.js` done 分支改为 `if (aiMsg.status !== 'error') aiMsg.status = 'done'`，加注释说明「done 是流结束信号、不是成功信号」。**与 BUG-041 互补不冲突**：后端/Agent 永远发 done（流必须收尾），前端收到 done 时保留 error 态（错误不被伪装成成功）。

## BUG-045 · 结构化块 __key 从未赋值，就地替换组件实例复用串脏

- **现象**：「换一换/选用候选/确认方案」就地替换餐卡后，`MealCardBlock` 的选中候选高亮、展开天数、`swapping/confirming` 等局部 `ref` 全部残留：新卡候选集变了但选中 id 指向旧 candidate_id → 无候选高亮；天数变少时旧展开下标失效。
- **层面**：前端（渲染 key）。
- **根因**：`frontend/src/components/chat/ChatMessage.vue:29` 使用 `:key="block.__key"`，但全仓库 grep 确认 `__key` **从未被赋值**（仅此一处引用）→ `v-for` 退化为按下标 patch；`chat.js` 的 `replaceMealCardInPlace` 用 `splice` 在原下标就地替换新块对象，Vue 复用同一组件实例，setup 内 `ref`（非 props）不重建。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：给每个结构化块生成稳定唯一 `__key`（如 `type + raw_id + 版本`），替换时换 key 强制重建组件。

## BUG-046 · 「当前规划」面板确认方案未处理 2005 冲突

- **现象**：用户已有固定方案，再从右侧「当前规划」面板点「确认方案」→ 只弹一句「已有覆盖同期的已固定方案…」，没有「替换/取消」的继续路径。
- **层面**：前端（面板交互）。
- **根因**：`frontend/src/components/tools/panels/CurrentPlanPanel.vue:235-246` 的 `confirmPlan` 遇到 2005 只 `ElMessage(e.message)`；而 `MealCardBlock.vue:264-281` 的 `onConfirm` 捕获 2005 后会退回对话路径 `chat.send(...)` 让 Agent 走「替换/取消」追问，两处降级不一致。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：`confirmPlan` 复用 MealCardBlock 的 2005 降级（退回对话发起「替换/取消」）。

## BUG-047 · 食材清单勾选状态跨方案串数据

- **现象**：在方案 A 里勾掉「番茄@2026-11-20」，随后（面板仍挂载时）切到方案 B，B 同一天也有番茄 → 该条目进来就是已勾选，「已买 N 项」统计错误。
- **层面**：前端（清单面板）。
- **根因**：`frontend/src/components/tools/panels/GroceryPanel.vue:99` 的 `checkedMap` 以 `ingredient_id@day_date` 为键，`load()` 换方案时只替换 `groups`、不清空 `checkedMap`。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：`load()` 时重置 `checkedMap`，或按方案 id 隔离勾选态。

## BUG-048 · 档案编辑态可能回显默认值（load 未 await）

- **现象**：应用刚启动（`profile.load()` 未完成）就打开「个人档案」并点「编辑档案」→ 表单显示默认的 26 岁/158cm/58kg 等，而非用户真实档案；此时直接保存会把默认值写回。
- **层面**：前端（档案弹窗）。
- **根因**：`frontend/src/components/profile/ProfileModal.vue:351-355` 的 `onOpen` 里 `if (!profile.profile) profile.load()` **未 await**，随后 `fillForm`（`:313-338`）读 `profile.profile || {}` 用空对象填充全默认值；档案加载完成后也无 watcher 重新回填。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**：`await profile.load()` 后再 `fillForm`，或加 watcher 在档案就绪后重填表单。

## BUG-049 · 应用库账号缺 DELETE 权限，整餐重生成/替换单菜/删会话运行时失败

- **现象**：真实库跑 `backend/tests/check_v21_local_edits_db.py`，走到 `POST /slot/regenerate`（整餐重生成）在 `db.flush()` 时抛 `psycopg.errors.InsufficientPrivilege: permission denied for table meal_candidate_dish`，SQL 为 `DELETE FROM app.meal_candidate_dish WHERE candidate_id=… AND dish_id IN (…)`，接口吞异常后返回「餐位修改失败，原方案保留」。同理 `dish/replace`（替换单菜）与删除会话也会命中。
- **层面**：数据库权限 + 后端写路径。
- **根因**：[03_应用账号与权限.sql](github仓库/database/03_应用账号与权限.sql#L18) 给 `app` schema 只授 `SELECT, INSERT, UPDATE`（第 18 行，`ALTER DEFAULT PRIVILEGES` 第 27 行同），**漏了 `DELETE`**；但业务代码需要硬删——[mealplan.py:593](github仓库/backend/app/routers/mealplan.py#L593) 的 `row.dishes.clear()` 配 [meal_plan.py:193](github仓库/backend/app/models/meal_plan.py#L193) 的 `cascade="all, delete-orphan"` 会对 `meal_candidate_dish` 发 DELETE；[conversations.py:181-182](github仓库/backend/app/routers/conversations.py#L181-L182) 删会话也显式 `DELETE FROM app.message / app.conversation`。库里已为 `meal_candidate_dish` 建 `trg_guard_fixed_plan_candidate_dish`（BEFORE DELETE 保护固定方案子行），说明「允许 DELETE、但受触发器保护」才是设计意图——是授权 SQL 漏了 DELETE，而非代码不该删。
- **为何「换一换」按钮不受影响**：前端卡片上的「换一换」按钮走的是 `candidate/swap`（[mealplan.py:854](github仓库/backend/app/routers/mealplan.py#L854) 的 `swap_candidate`），它只 `UPDATE slot.selected_candidate_id` + `INSERT plan_adjustment`，**全程无 DELETE**，故能正常切换已有备选候选。受影响的是需要「清空旧菜行再插新菜行」的 `regenerate_slot`（整餐重生成）与 `replace_dish`（替换单菜）两条路径。
- **状态**：已闭环（2026-11-23 复核：`03_应用账号与权限.sql` 已含 `DELETE`，运行库已 GRANT）。
- **修复**：`03_应用账号与权限.sql` 第 18 行与 `ALTER DEFAULT PRIVILEGES` 第 27 行补 `DELETE`，并对运行中的库 `docker exec` 执行 `GRANT DELETE ON ALL TABLES IN SCHEMA app TO diet_app;` + `ALTER DEFAULT PRIVILEGES IN SCHEMA app GRANT DELETE ON TABLES TO diet_app;`（无需重启，见「数据库灌库坑」）。根因细节：`backend/scripts/grant_diet_app.sql` 本就含 `DELETE`，仅 docker 初始化用的 `03` 漏了，两份授权脚本不一致。
- **验证**：`diet_backend` 对 `app.meal_candidate_dish / app.message / app.conversation` 的 DELETE 实测通过（`has_table_privilege`=t，且 `DELETE … WHERE false` 无权限报错）；`check_v21_local_edits_db.py` 已越过原权限错误，`regenerate_slot` 成功换出不同菜品（签名变化、其余餐位不变、2~3 候选均通过）。该脚本另有两处旧断言（第 42/43 行，期望旧候选被删除归档）与当前「复用候选行、原地更新」设计不符，属待更新的旧测试，与本 bug 无关。

## BUG-050 · 规则引擎用「添加盐 5g/日」卡「总钠(含天然钠)」且当单餐硬淘汰，普遍钠超标

- **现象**：生成的候选方案几乎每餐都提示「钠超标」/「总钠折算盐超过区间」，极端时正餐/晚餐出现大量合法组合被淘汰，候选池收窄，观感「随随便便一餐都钠超标」。
- **层面**：规则引擎（候选生成 / 油盐限额）。
- **根因**：`backend/app/services/rule_engine/models.py:30` 的 `DEFAULT_DAILY_LIMITS["salt_g"]=5.0` 取自《中国居民膳食指南 2022》「食盐<5g/日」——这是**添加盐（食盐）**口径；但 `backend/app/services/rule_engine/candidates.py:178-181` 把 `sodium_mg×2.54/1000` 折算成「总盐当量」（**全食物总钠**，含肉/菜/主食里的天然钠），`candidates.py:206-218` 又拿**同一个** `target.salt_limit_g` 去卡这个总钠，`candidates.py:449` `if hard: continue` 当**单餐硬淘汰**。总钠 = 添加盐 + 天然钠，恒 ≥ 添加盐，所以「总钠折算盐 > 5g×ratio」几乎必命中。数值上 5g 盐 ≈ 1965mg ≈ WHO 2000mg 总钠目标，但被按餐切成 1.5/2.0/1.5g 后做单餐硬淘汰：两道菜（各 1g 盐 ≈ 890mg 钠 ≈ 2.26g 盐当量）就超过晚餐 1.5g 上限。天然钠被当成"盐"多算了一层。
- **状态**：已修（2026-11-23，代码审查修复）。
- **修复建议**（需与数据/Agent 岗对齐口径，关联 CLAUDE.md §十 P2「油盐糖量级口径未定」与 `42_疾病规则口径审核_v1.2r4.sql`「2000mg 唯一生产默认钠目标」）：
  - **方案 A（推荐）**：盐只卡「添加盐」一次——`default_salt_g` vs `5g×ratio`；总钠单独立「总钠 2000mg/日」参考，且降级为软扣分/提示，**不参与单餐硬淘汰**。
  - **方案 B**：若产品坚持控总钠，给 `total_salt_equivalent_g` 单独立参考（daily 2000mg → 每餐 600/800/600mg），标签明确叫「总钠」而非「盐」，与添加盐不叠加、单餐不硬淘汰。

## BUG-051 · 膳食报告钠参考值取 AI=1500mg 当上限，与候选 2000mg 口径冲突 + AI 语义用反

- **现象**：膳食报告里钠的参考值显示「AI 1500mg」，用户实际摄入一旦 >1500mg 即被标「偏高」；而候选生成时钠的约束线是 2000mg（5g 盐），同一营养素在同一产品里两条不同的「超标」判定线，用户看到会困惑。
- **层面**：后端（营养报告 `nutrition.py`）。
- **根因**：`backend/app/routers/nutrition.py:422` `sodium_ref = _ref_val("sodium")` 取 DRIs 2023 钠的 **AI（适宜摄入量）= 1500mg**（18–64 岁；65+ 为 1400mg，见 `database/29_rni_reference说明_铁源单行修订.md`）；`nutrition.py:428-439` 的 `_ctrl` 对钠 `pct > 100 → "high"`，把 AI 当成「别超」上限用。两处错：
  1. **参考类型用反**：AI = 适宜摄入量，是「够不够」的**下限**参考，不是「别超」上限；钠真正的「别超」参考是 **PI-NCD = 2000mg**（预防慢性病建议量）或《膳食指南》食盐<5g（≈2000mg 钠）。
  2. **口径不一致**：报告用 1500mg，规则引擎/疾病规则默认 2000mg（WHO/NHC），系统内「钠」同时存在 1500 / 2000 / ~1965 三个阈值。
- **状态**：已修（2026-11-21）。
- **修复建议**：① 报告钠参考值改用 **PI-NCD 2000mg**（与规则引擎/疾病规则同一阈值），`sodium_status` 按 2000mg 判偏高；② 或保留 AI=1500 但明确其语义为「适宜摄入量、非上限」，不把 >100% AI 判为偏高，上限改由 2000mg 判；③ 1500 / 2000 / 5g 三处口径需统一落定一处，避免同一「钠」多个阈值（与 BUG-050 同根，可一并定调）。
- **修复（2026-11-21）**：① `backend/app/routers/nutrition.py` 新增常量 `SODIUM_LIMIT_MG_DAILY=2000.0`，`_macro_summary` 的 `sodium_ref` 从 `_ref_val("sodium")`（AI=1500）改为该常量；② 前端 `frontend/src/utils/schema.js` 钠的 `ref_label` 由 `AI` 改为 `上限`（与烹调油一致）；③ 新增回归测试 `test_sodium_reference_uses_2000mg_ceiling_not_ai_1500`。`sodium_status` 随之只在 >2000mg 才判「偏高」。测试：`test_v22_rag_and_report.py` 3 passed；全量后端 5 failed 均为 `test_v21_culinary_first`/`test_v21_meal_templates` 的菜式目录脱节（IMP-045）遗留，与本 bug 无关。**口径就此定调**：钠的 1500mg 只作「适宜摄入量(AI)」参考、不参与超标判定；超标上限统一用 2000mg（与规则引擎/疾病规则一致，BUG-050 同源）。

## BUG-052 · 点餐卡「为什么这样搭」解释回答后附「当前规划」卡（后端 current_plan 当聊天卡下发）

- **现象**：点餐卡左下角「💡 为什么这样搭？」，Agent 的解释正文正常输出，但回答末尾又跟着一张「📋 当前规划」卡（样式同餐卡，一眼看去像又发了一次餐卡）。
- **层面**：后端 `chat.py`（Agent 代理）→ 前端渲染。
- **根因**：[chat.py](github仓库/backend/app/routers/chat.py) `agent_chat` 里 `if raw_plan_id:` 分支**无条件**下发 `current_plan` artifact（原本意图是「卡片变更后刷新右侧当前规划面板」）。但「为什么这样搭」按钮走的是普通 `send`（非静默），`actionContext('explain')` 带了 `meal_plan_id`，于是这条 `current_plan` 被前端 [chat.js](github仓库/frontend/src/stores/chat.js) 的 artifact 处理 push 进 AI 气泡、由 `RendererHost` 的 `current_plan → CurrentPlanBlock` 渲染成卡。而真正的解释正文来自 Agent `explain` 分支，它本来就 `blocks: []`（不发卡）——多出来的卡是后端代理层强塞的，不是 Agent 发的。右侧「当前规划」面板实际靠 `panel.bump()` + REST 拉取刷新，并不消费这条 artifact，故它对换/选/确认（静默通道）是无用下发，对解释（普通通道）是有害下发。
- **状态**：已修（2026-11-24）。
- **修复**：`chat.py` 的 current_plan 下发改为**按 action 门控**，仅卡片变更动作 `swap_candidate / choose_candidate / confirm` 下发，`explain` 等只读动作不再下发；`_load_plan_payload` 的归属校验与 `done.meal_plan_id` 回填保留（解释仍需据此在 Agent 侧定位具体餐卡）。测试：`test_v21_chat_card_context.py` 3 passed（三个变更动作仍断言双 artifact，行为不变）。
- **备注**：换/选/确认的 current_plan 下发当前仍是无用下发（前端静默通道丢弃），若要彻底清理可在课程后作为独立项移除（连带更新 `test_v21_chat_card_context` 的 `['artifact','artifact','done']` 断言为单 artifact）。

## BUG-053 · 症状咨询回复末尾免责声明重复（LLM 正文 + 确定性后缀各写一遍）

- **现象**：问「我最近容易腿抽筋，为什么」，反向营养回复末尾的「仅供参考、不构成诊断，建议就医」声明出现两次——一次在正文里（LLM 自己写的「以上为营养线索，仅供参考，不构成诊断…」），一次在「来源」之后（代码追加的「> 以上营养线索仅供参考、不构成医学诊断…」）；同一条来源也被重复：正文写「出处：NIH ODS Calcium Fact Sheet（source_id: 661）」，末尾又出现「### 来源 / [1] NIH ODS Calcium Fact Sheet（661）」。
- **层面**：Agent 叙事（反向营养分支）。
- **根因**：[agent.py](github仓库/agent/agent.py#L1769-L1778) `reverse_nutrition` 分支里两套互不知情的机制各写了一遍：
  1. 指令明确要求 LLM 在正文里写免责（[agent.py:1770](github仓库/agent/agent.py#L1770)「…并注明仅供参考、不构成诊断、建议就医」），于是模型在正文末尾自己补了一句；同时检索材料（含「来源编号」）喂给了模型做溯源，模型又写了「出处…」。
  2. 流式正文结束后，代码又确定性追加 `suffix`（[agent.py:1777-1778](github仓库/agent/agent.py#L1777-L1778)）＝ `source_footer`（「### 来源 / [1] …」）＋「> 以上营养线索仅供参考、不构成医学诊断…」，[main.py:151-153](github仓库/agent/main.py#L151-L153) 把 suffix 接着 narration 直接 yield。
  → 免责声明、来源各重复一次。与 BUG-026 同分支但不同向：BUG-026 是「检索为空仍声称有文献来源」的假出处，本项是「检索有结果时来源与免责各写两遍」的重复。
- **状态**：已闭环（2026-12-02 验收复核）。
- **修复建议**：让「来源 + 免责」的唯一事实来源落在确定性 suffix，正文不再写。改 [agent.py:1770](github仓库/agent/agent.py#L1770) 指令去掉「并注明仅供参考、不构成诊断、建议就医」，改为「正文不要写免责声明、也不要重复列出处/来源编号/来源，文末由系统统一附来源与免责声明」；保留 [agent.py:1777-1778](github仓库/agent/agent.py#L1777-L1778) 的 suffix 作为唯一来源页脚 + 免责。参照 `rag_qa` 分支（[agent.py:1829-1831](github仓库/agent/agent.py#L1829-L1831)）已做到「正文只标 [1][2] 引用、来源页脚代码统一附」的写法。
- **修复（2026-12-02）**：`reverse_nutrition` 提示词已改为「正文不要输出免责声明或『来源』小节（系统会统一附加）」，suffix 只保留一次免责声明。实测「我最近容易腿抽筋，为什么」：正文无「来源」小节、免责声明仅文末一次。

## BUG-054 · 知识问答(rag_qa)回复末尾「来源」重复两次（LLM 正文 + 确定性后缀各写一遍）

- **现象**：知识问答（如「铁每天吃多少合适」）回复末尾「来源」出现两次——第 6 节是 LLM 正文自己生成的来源列表（格式不统一，`/` 与 `（）` 混用，如「中国居民膳食指南（2022）/DG-2022」），第 7 节是代码确定性追加的来源页脚（格式统一 `来源（source_id）`）。同一批 5 条来源各列两遍。
- **层面**：Agent 叙事（rag_qa 分支）。
- **根因**：与 BUG-053 同源。`rag_qa` 分支返回 `{narration, suffix: source_footer}`（[agent.py:1837](github仓库/agent/agent.py#L1837)），`source_footer` 是 [_rag_material](github仓库/agent/agent.py#L484-L504) 确定性拼的「### 来源」列表；但喂给 LLM 的每条资料带 `来源：X / 来源编号：Y`，而提示词（[agent.py:1828-1831](github仓库/agent/agent.py#L1828-L1831)）只要求「结论后标注 [1][2] 引用」，**没禁止 LLM 再列一份来源清单** → LLM 照训练习惯在正文里又生成一份「来源」。两条渲染路径互不知情，各写一遍。
- **状态**：已闭环（2026-12-02 验收复核）。
- **修复建议**：提示词加一句硬约束——「**不要在正文生成『来源 / 参考文献』小节，来源会由系统自动附在文末；你只需在结论后标注 [1][2]**」。与 BUG-053 同根（「来源 + 免责」的唯一事实来源落在确定性 suffix），可一并修。
- **备注更正**：BUG-053 末尾「参照 rag_qa 分支已做到」的写法实为误判——rag_qa 同样存在来源重复（本 bug 即证据），两分支都需把「正文不写来源」写进提示词。
- **修复（2026-12-02）**：`rag_qa` 提示词已加「结论后标 [n] 即可，不要自己写来源/参考文献小节」；来源改为结构化 `sources` 数组随 `done` 下发。实测「铁每天吃多少合适」：正文不再列来源，`done.sources` 返回 5 条（含 id/title/source/source_id/url/snippet）。透传链路的连带缺陷另见 BUG-057。

## BUG-055 · 空库重建链路 initdb 中断：58 步引用不存在的 37 号迁移（is_executed 缺失）+ 59 步 41 号 glob 撞车

- **现象**：按 `database/08_空库恢复与复跑说明.md` 空库重建，`docker/initdb/58_executed.sh` 执行 `psql -f /delivery/37_*.sql`，但 `database/` 没有任何 `37_*.sql`，`set -euo pipefail` 下整条 initdb 在第 58 步终止；即便跳过，首次 `POST /api/meal-plan/week/generate` 也必 400（`code=2006`，`column "is_executed" of relation "meal_plan" does not exist`）。此外 `59_rag_sources.sh`、`59_review_activation.sh` 都写 `-f /delivery/41_*.sql`，而 `database/` 有两个 `41_*`（RAG 真实来源 / 反向营养激活），glob 展开成两个参数、第二个被 psql 当数据库名 → 连接失败，同样在 `set -e` 下中断。
- **层面**：数据库交付资产（`database/`）+ initdb 脚本（`docker/initdb/`）。
- **根因**：① `is_executed` 列在 ORM `backend/app/models/meal_plan.py:79` 已定义、`routers/{mealplan,nutrition}.py` 均读写，但 v1.2r2 基线（01 dump / 02 结构）与全部迁移脚本都没落库，且 58 步引用的「迁移 37」文件从未提交（`database/` 只有同号的 `37_21号反向营养映射审核修订说明.md`）。② 两个互不相关的迁移都被编为 41 号，两个 initdb 脚本用宽 glob `41_*.sql` 各匹配到两个文件。
- **状态**：已修（2026-11-25）。
- **修复**：① 新增 `database/37_meal_plan_is_executed_v1.2r3.sql`（`ALTER TABLE app.meal_plan ADD COLUMN IF NOT EXISTS is_executed boolean NOT NULL DEFAULT false`，幂等，被 58 步 glob 命中，无需改脚本）；② `59_rag_sources.sh` → 精确 `41_RAG真实来源链接_v1.2r4.sql`、`59_review_activation.sh` → 精确 `41_反向营养映射审核激活_v1.2r4.sql`；③ `00_preflight.sh` 资产预检补 `37_*.sql`；④ `02_数据库结构...sql` 的 meal_plan 表补 `is_executed` 列；⑤ `09_文件校验值.sha256` 补 37/47~60 条目并更新改动文件 hash；⑥ 对齐 `docker/README.md` 与 `08_空库恢复与复跑说明.md` 的 initdb 步骤描述。

## BUG-056 · 64 号灌库工具用只读账号灌库（permission denied for table knowledge_doc），backlog=0 空跑成功掩盖

- **现象**：知识库存在事实待灌文档时（如 65 号冲刺收尾改文档后 backlog=26），`database/64_知识库向量灌库.py --run` 的 15 脚本逐条报 `[失败] 写回 … permission denied for table knowledge_doc`，26 篇全失败；后端接口不报错，`/rag-query` 的 `method` 静默退化。此前 backlog=0 时 `--run` 一路显示“成功”（实际没写任何东西），把缺陷掩盖。测试岗复验 issue 时定位到「向量没灌→检索退化」现象，逐层排查到本工具。
- **层面**：数据库资产 `database/64_知识库向量灌库.py`（灌库工具）。
- **根因**：15 脚本经 `knowledge.apply_document_embedding`（调用者权限）写 `knowledge.knowledge_doc`，需 UPDATE 权限；而 64 号把 `.env` 的 `DATABASE_URL`（app 账号 `diet_backend`，按架构对 core/knowledge 只读）直接当 `PGDSN` 灌库，读写账号没区分。16 号对齐说明已写明「15 要写 knowledge，得用 postgres 或有 UPDATE 权限的账号，diet_app 跑不了——有意为之」。
- **状态**：已修（2026-12-01）。
- **修复**：① 新增可选配置 `EMBEDDING_PGDSN`（灌库专用 DSN，需 knowledge 写权限，通常 postgres 账号），`seed_dsn()` 优先用它、否则回落 `DATABASE_URL`；② 灌库前 `probe_write()` 预检 `has_table_privilege('knowledge.knowledge_doc','UPDATE')`，只读账号直接拦下并提示「把 EMBEDDING_PGDSN 设为 postgres/有 UPDATE 权限账号」，避免白调一轮 API 才在写库时全失败；③ 灌完自检 backlog 不归零即非零退出；④ 新增 `database/67_知识库向量验收.sql` 硬验收门（backlog=0 且 with_emb=未删除文档数，否则 RAISE）；⑤ `60_verify.sh` 建库期只提示、`REQUIRE_EMBEDDINGS=1` 时可作交付门硬断言。
- **备注**：65 号冲刺收尾会改文档正文并主动清空 26 篇主检索文档的向量（`CASE WHEN content 变了 THEN NULL`，设计行为），故每次跑完 65 必须重灌；已写进 07/08 重建 SOP（验收前显式 `64号 --run` + `67` 验收）。

## BUG-057 · 后端 chat.py 丢弃 Agent done 里的 sources/sections，结构化引用与分节到不了前端

- **现象**：知识问答正文已有 `[1][2]…[15]` 引用标注，但前端拿不到来源列表，无法渲染 F5 的引用胶囊/来源卡；A12「为什么这样搭」的结构化分节同样缺失。查 SSE 原始帧，`done` 里只有 `suggestions`，没有 `sources` / `sections`。
- **层面**：后端 `backend/app/routers/chat.py`（Agent 事件代理层）。
- **根因**：Agent `main.py` 的 `done` 已按 A10/A12 下发 `sources` 与 `sections`，但 `_agent_events` 的 `done` 分支只 `yield "suggestions"`，其余字段被忽略；后端自建的最终 `done` 也未带这两个字段。另 `_save_message` 的 `structured_output` 只存 `blocks`，历史会话回看也会丢引用。
- **状态**：已闭环（2026-12-02 验收复核）。
- **修复**：① `_agent_events` 的 `done` 分支透传 `sources` / `sections`；② `_stream` 捕获后随后端最终 `done` 下发（`done.sources` / `done.sections`）；③ `_save_message` 将 `sources` / `sections` 一并写入 `app.message.structured_output`，历史回看可还原。实测「铁每天吃多少合适」：`done.sources` 返回 5 条，字段 `id/title/source/source_id/url/snippet` 齐全；`done.sections` 有值。
- **关联**：Agent A10 / F5（引用交互化）、A12（结构化分节）、BUG-053 / BUG-054（来源去重后依赖结构化 sources 展示）。
- **口径补充（2026-12-02）**：本条验收只覆盖「透传 → 落库 → 历史回看」的 HTTP 层；`sections` 在页面上未渲染的缺陷另记 BUG-074。跨层字段验收需同时检查页面渲染结果。

## BUG-058 · 61 号做法步骤迁移不兼容基线漂移：-LS 集合不同 + method_text 未归一，直接执行断言失败回滚

- **现象**：对当前 222 道库执行 `database/61_做法步骤补录_v1.2r5.sql`，前置校验直接 `RAISE EXCEPTION`：`DISH-081-LS … DISH-108-LS` 不在 `core.dish`；即便跳过该步，收尾断言也会因 86 道 `method_text` 仍是「1. … 2. … 3. …」分步文本而失败。结果库里 `steps` 222 行全空，D1「完整食谱显示做法步骤」无法验收。
- **层面**：数据库资产 `database/61_做法步骤补录_v1.2r5.sql`。
- **根因**：① 61 的 `_dish_steps` 写死 43 个 -LS 变体（DISH-081..108 段），当前库的 43 个 -LS 是 DISH-141..168 段，两批不是同一集合；② 61 第 7 步只归一 DISH-179 的 `method_text`，没有把旧基线 86 道塞在 `method_text` 的分步文本收成做法名，而第 8 步断言要求 `method_text` 不含「。」且长度 ≤30。
- **状态**：已闭环（2026-12-02 验收复核）。
- **修复**：① 前置校验只强制「基础菜必须存在」，缺失的 -LS 改为 `NOTICE` 并按基础菜派生；② 新增第 6b 步：库内存在但脚本未覆盖的 -LS，按基础菜复制步骤并把「精盐 基础菜克数」替换为本菜克数；③ 第 7 步改为按 `source_row ->> 'method'` 全量归一 `method_text`，DISH-179 仍固定「开袋即食」。实测：222/222 有步骤、每道 2~3 条、`method_text` 长文本 0、-LS 与基础菜一致，断言通过并 `COMMIT`（步骤 204 + 派生 18 + method_text 86）。
- **关联**：任务书 D1 / IMP-011；`database/61_做法步骤验收结果.txt` 为旧 222 基线（-LS 集合不同）的记录。

## BUG-059 · 快捷追问与上一轮无关：已建档用户仍被推荐「现在建档」

- **现象**：完成「现在建档 → 先排今天的三餐 → 我需要哪些营养素」几轮后，气泡下方仍出现 `现在建档 / 先排今天的三餐 / 我需要哪些营养素` 三枚 chip。用户已建档、正问营养素，chip 却回到建档，和上一轮内容脱节。
- **层面**：Agent 快捷追问生成（`agent/agent.py`）+ 前端展示范围。
- **根因**：
  1. [_suggestions](github仓库/agent/agent.py#L2015) 直接对回复正文做关键词子串匹配：`if "档案" in text`。营养问答的约束提示里本身就有「用户档案硬约束」，模型也常写「结合你的档案来看」，于是**只要正文提到档案就推「现在建档」**，与用户是否已建档无关。
  2. 其余分支同样是文本猜测（`"报告" in text` / `"营养素" in text`），无法区分「刚生成报告」「建档追问缺项」「RAG 回答」等状态。
  3. 前端每条历史 AI 消息都保留自己的 chip（[ChatMessage.vue](github仓库/frontend/src/components/chat/ChatMessage.vue#L110)），旧回复的过期 chip 不会随新一轮收起。
- **状态**：已修（2026-12-02）。
- **修复**：
  1. **改看结构化事实**：`_run` 在解析出 intent / profile 后把 `{kind, has_profile}` 写入本轮快照 `_last_turn`（建档成功后刷新为 `True`）；`run()` 把它传给 `_suggestions`，不再猜正文。每轮开头清空快照，早退分支不会读到陈旧的上一轮值。
  2. **按状态分支**：先看结构化产物（meal_card / report / shopping_list / quick_actions），再按 intent 给下一步；`profile_build` 且 `has_profile=False` 时只给「先排今天的三餐 / 查营养素推荐量」，不再推「现在建档」原地打转；只有 `has_profile is False` 的兜底才出现建档 chip；`quick_actions` 已自带动作时不再叠加重复 chip。
  3. **前端只挂最新一条**：`ChatPane.vue` 计算 `lastAiId` 并传 `is-last`，`ChatMessage.vue` 的 `showSuggestions` 增加 `props.isLast`；新一轮发送后旧 chip 立即收起。
- **验证**：新增 `agent/test_v22_suggestions.py`（10 例：含「正文出现档案但不推建档」「建档成功刷新 has_profile」「无方案时不推营养分析」「fixed 不推确认」「quick_actions 不重复」）；Agent 全量 73 例通过；`npm run build` 通过。

## BUG-060 · 档案里 unknown/suspected 疾病被当成已确诊转述给用户

- **现象**：`demo-user` 档案里高血压、糖尿病、痛风状态均为 `unknown`，但营养问答回复写「你有高血压」，配餐叙事写「你有痛风史」，把未确认的疾病当成既成事实。
- **层面**：Agent 档案摘要（`agent/agent.py` 的 `_profile_brief` / `_profile_constraints`）。
- **根因**：两处都用 `list((profile.get("conditions") or {}).keys())`，不区分 `status`，`unknown / suspected` 与 `confirmed` 一起进入提示词；违反三态语义（仅 confirmed 参与规则，见 `backend/app/services/rule_engine/models.py` 的 `confirmed_conditions`）。
- **状态**：已修（2026-12-02）。
- **修复**：新增 `_confirmed_conditions(profile)`，只保留 `status == "confirmed"` 的疾病；`_profile_brief` 的「疾病」与 `_profile_constraints` 的硬约束摘要均改用它。unknown/suspected 不再出现在提示词里。
- **验证**：`demo-user` 重跑「生成一日三餐」不再出现痛风提醒（海产建议改为通用表述）；「钙每天补多少」不再出现「你有高血压」。`py_compile` 通过。

## BUG-061 · 铁咨询正文出现来源列表之外的 [15]（模型把 doc_id 当引用编号）

- **现象**：回答「铁的每日推荐量…」正文末尾出现 `[15]`，但文末来源列表只有 5 条、没有第 15 条；前端把 `[15]` 原样露给用户，看起来像坏引用。
- **层面**：Agent `_rag_material` + 前端 markdown 引用规则。
- **根因**：
  1. `_rag_material` 用 `source_id or doc_id` 填「来源编号」；NIH 铁营养知识的 `source_id` 为空、`doc_id=15`，于是喂给 LLM 的资料写成「来源编号：15」，模型把它当成引用编号，输出 `[15]`。
  2. 前端 `citation_ref` 规则只把 `n <= 来源数` 的 `[n]` 转上标，`[15]` 超出范围后保持纯文本，没有做无效引用清理。
- **状态**：已修（2026-12-02）。
- **修复**：
  1. `_rag_material` 不再用 `doc_id` 冒充 `source_id`；material 只在真实 `source_id` 存在时输出「来源编号」，结构化 `sources` 新增 `doc_id` 仅作内部溯源。
  2. rag_qa / reverse_nutrition 提示词加硬约束：只能使用资料前的 `[1]~[N]` 编号，不得使用「来源编号」、文档 ID 或列表外编号（如 `[15]`）。
  3. 前端 `markdown.js` 新增 `citation_invalid` 规则：本轮有来源时，`n > citeMax` 的 `[n]` 直接吞掉，不再以纯文本暴露；无来源时保持原文。
- **验证**：`_rag_material` 对铁查询输出不再含「来源编号：15」（item 3 的 `source_id=None`、`doc_id=15` 仅留在结构化字段）；`renderMarkdown("两餐之间 [15]。", {citeMax:5})` 输出 `两餐之间 。`；`renderMarkdown(..., {citeMax:0})` 保留 `[15]`；`npm run build` / `py_compile` 通过。
- **关联**：IMP-063（引用交互化 / 可溯源）。

## BUG-062 · 早餐同餐重复乳制品（酸奶燕麦片 + 纯牛奶 + 原味酸奶）

- **现象**：网页验收时早餐候选出现「酸奶燕麦片 + 纯牛奶 + 原味酸奶」，同一餐里酸奶/奶类重复，餐卡按 3 道菜展示。
- **层面**：规则引擎早餐组合与硬校验（`backend/app/services/rule_engine/meal_templates.py`、`portion_policy.py`）。
- **根因**：
  1. 早餐枚举的「干/甜主食 + 任意两道配菜」路径会把 `DISH-059 酸奶燕麦片`（甜味主食，主料含酸奶）与 `DISH-129 纯牛奶`、`DISH-130 原味酸奶`（均为 M 饮品）组合到一起。
  2. `breakfast_shape` 的 `staple == 'sweet'` 分支提前 `return`，短路了后面的 `breakfast_coherent`；而 `breakfast_coherent` 本身也只拦「饮品 ↔ 湿主食」，没有「饮品 ≤ 1」。
  3. 硬去重只有 `base_dish_id` 级（同一道菜不重复），食材重合只由 `structure_penalty` 按主料 Jaccard 扣 0.28 软分，压不过宏量匹配。
  4. 数据事实：059 的 `dish_meta.roles=["S","D"]` 且主料含「酸奶」；129/130 的 `roles=["D"]`，主料分别为「牛奶」「酸奶」。按角色 D 全部算奶类会误伤 `059+129`，因此按**主料身份**判定。
- **状态**：已闭环（2026-12-03：单元回归 21 例、本地真实配餐审计 PASS；线上游客生成 3 次共 39 个早餐候选，0 违规）。
- **修复**：
  1. `meal_templates.py` 新增 `breakfast_single_drink`（饮品 ≤ 1）、`dairy_main_tokens` / `breakfast_dairy_unique`（同一种乳制主料 ≤ 1；优先主料权重，无剂量时退回 `ingredient_names`）、`breakfast_dedupe_ok`；`template_for` 在 `meal_type == '早'` 时调用，覆盖枚举/构建/余额调整/换一换/重新生成。
  2. `portion_policy.breakfast_shape` 把 `breakfast_coherent` 与 `breakfast_dedupe_ok` 移到甜碗分支之前，修复短路。
  3. 结果：拦截 `酸奶燕麦片 + 原味酸奶` 与 `纯牛奶 + 原味酸奶`；保留 `酸奶燕麦片 + 纯牛奶`（不同乳制主料）；午/晚/加餐不受影响。
- **验证**：新增 `test_v21_meal_templates.py` / `test_v21_practical_p0.py` 回归用例；真实生成池连续 3 天早餐候选无重复乳制主料/双饮品；原问题组合 `template_for` 返回 `None`，`059+129` 仍合法。
- **复验方法（2026-12-03）**：
  1. 离线回归：`cd github仓库 && .\.venv\Scripts\python.exe -m pytest backend\tests\test_v21_meal_templates.py backend\tests\test_v21_practical_p0.py -q`，预期 `21 passed`。
  2. 真实配餐审计（需本地库）：`cd github仓库\backend && ..\.venv\Scripts\python.exe tests\check_v21_meal_quality_db.py`。脚本对每个餐位**每个候选**断言 `is_breakfast_drink` 合计 ≤1、`breakfast_dairy_unique` 为真，失败会抛 `(日期, '双饮品'/'同乳制主料', dish_ids)`；末尾出现 `PASS all candidate template and safety checks` 即通过。
  3. 网页抽查：生成一周方案，逐个看早餐卡片及其「换一换」备选——`酸奶燕麦片 + 原味酸奶`、`纯牛奶 + 原味酸奶` 不应出现；`酸奶燕麦片 + 纯牛奶` 合法；午/晚双乳制不受影响。
  4. 线上抽查（2026-12-03 已做）：`http://43.138.237.225:8080` 游客账号生成 3/3/7 天方案，共 39 个早餐候选（20 个含乳制）——关键违规组合 0 次、双饮品 0 次；部署提交 `d4456ad` 已包含修复 `853cfc1`。
- **关联**：IMP-061（饮品 ↔ 湿主食互斥）。

## BUG-063 · 游客登录按钮 loading 提前复位 + ChatView 首次懒加载，出现抖动/延迟进入

- **现象**：点击「游客体验（免注册）」后，页面先抖两下、延迟才进入聊天页；仅在刚启动 dev 后首次出现。
- **层面**：前端登录时序与路由懒加载（`frontend/src/views/LoginView.vue`、`frontend/src/router/index.js`）。
- **根因**：
  1. `enterAsGuest()` 里 `router.replace(...)` 未 `await`，`finally` 立即把 `guestLoading` 置回 false —— 路由尚未提交、登录页仍在，按钮却先退出了 loading；叠加 `ElMessage.success` 与整页切换，表现为两次视觉跳动。
  2. `/` 的 ChatView 是 `() => import(...)` 懒加载，Vite dev 首次进入才现场编译整棵组件树，导航被推迟 → 「延迟进入」。
- **状态**：已修（2026-12-02）。
- **修复**：
  1. `enterAsGuest()` 改为 `await router.replace()` 成功后再 toast；成功路径不复位 `guestLoading`（随组件卸载），仅在 `catch` 里复位。`submit()` 同步改为 `await router.replace` 后再提示，保持一致。
  2. `LoginView` 挂载后在 DEV 下预加载 `@/views/ChatView.vue`（与路由懒加载同一模块，不会重复加载），消除首次编译等待。
- **验证**：`npm run build` 通过；DEV 首次点击游客按钮，loading 持续到页面切走、只切换一次；连点第二次被 `guestLoading` 挡住。

## BUG-064 · 游客无档案时「个人档案」骨架屏常驻（未建档被当成加载中）

- **现象**：游客登录后打开「个人档案」一直显示骨架屏、加载不出来；但同一弹窗切到「编辑档案」正常。
- **层面**：前端 `profile` store 与档案弹窗（`frontend/src/stores/profile.js`、`frontend/src/components/profile/ProfileModal.vue`）。
- **根因**：
  1. 游客登录只创建 `app.user_account`、不建 `app.profile`（注册用户同理，档案由首次 `PUT /api/profile` 建立），因此 `GET /api/profile` 返回 HTTP 404 + code 1004。
  2. `http.js` 把 1004 静默转成 `null`；`ProfileModal` 查看态用 `v-if="!profile.profile"` 当加载指示器，把「无档案 / 加载失败」全部误判为「加载中」→ 骨架屏永不结束。
  3. `hasProfile` / `loading` / `error` 从未被 UI 消费；`load()` 在 `loading` 时直接 `return profile.value`，让 BUG-048 的 `await` 等不到结果。
  4. 编辑态用 `fillForm()` 填默认值渲染，保存时 `PUT /api/profile` upsert 建档，所以看起来「正常」。
- **状态**：已修（2026-12-02）。
- **修复**：
  1. `stores/profile.js` 新增 `loaded` 三态与单一 in-flight Promise：并发调用共享同一次请求；`reset()` 清 `loaded/inflight` 并递增 `epoch`；错误不置 `loaded`。
  2. `ProfileModal` 查看态改四态：加载中（骨架）/ 加载失败（可重试）/ 未建档（空态 + 「现在建档」）/ 有档案（原视图）；新增 `enterEdit` / `retryLoad`；footer「编辑档案」仅在有档案时显示。
  3. `save()` 增加保护：`profile.error && !hasProfile` 时拒绝保存，避免把默认值写回真实档案（BUG-048 变体）。
- **验证**：新游客打开档案显示空态而非骨架；点「现在建档」填写保存后 `PUT /api/profile` 200 并回显；`npm run build` 通过。

## BUG-065 · 刷新页面后当前会话聊天记录消失，点左侧会话才恢复（会话列表并发拉取覆盖已加载会话）

- **现象**：以游客（或其他账号）登录后在 `/` 按 F5，聊天区只剩问候语，当前会话历史不显示；点击左侧同一个会话后历史才恢复。发送一条消息时历史也会先「突然出现」再追加本轮回复。
- **层面**：前端 chat store 会话初始化（`frontend/src/stores/chat.js`、`frontend/src/views/ChatView.vue`）。
- **根因**：
  1. 会话列表有两个拉取入口：`chat.js` store 初始化时调用 `refreshSessions()`，`ChatView.vue` 的 `onMounted` 又调用一次（后者用于「登录页实例化 store 时无 token、初始化被跳过」的场景）。硬刷新 `/` 时 token 已存在，两次请求几乎同时发出。
  2. `refreshSessions()` 每次返回都执行 `sessions.value = items.map(toSession)`，把整个会话数组换成一批**全新的、`messages: []`、`_hydrated: false`** 的对象。
  3. 只有 `!activeId.value || 列表里找不到 activeId` 时才 `hydrateSession(first)`。先返回的请求已设好 `activeId`，后返回的请求因此**跳过 hydrate**；而先返回请求的 `hydrateSession` 写入的是已被替换掉的旧对象，不在 `sessions` 里。
  4. 结果：当前 active 会话对象始终未加载消息 → 聊天区为空。点击侧栏走 `switchSession()` → `hydrateSession(当前对象)`，所以恢复。
- **状态**：已修（2026-12-02）。
- **修复**：
  1. `refreshSessions()` 增加在途 Promise 去重（`refreshPromise`），并发调用复用同一次请求，store 初始化与 ChatView 挂载不再各发一次。
  2. 列表返回后按 `conversation_id` 复用已有 session 对象（只更新 title/updatedAt/messageCount 等摘要字段），保留已加载的 `messages` / `_hydrated`；未落库的本地草稿（`conversationId == null`）保留不丢。
  3. 去掉「仅 activeId 为空才 hydrate」的条件：拉完列表后总是对当前会话（没有则列表首个）调用 `hydrateSession`，已有 `activeId` 也会补加载。
  4. 新增「最后停留会话」记忆（`localStorage` 键 `sz_active_conversation`）：切换会话、采纳新会话、删除当前会话时写入；刷新时恢复顺序为「当前 activeId → 记忆的会话 → 列表最新一条」，不再无脑跳最新。「开启新对话」/登出清除记忆。
- **验证**：`npm run build` 通过；硬刷新 `/` 后**停留在刷新前的那个会话**（即使它不是列表最新一条），历史直接展示、无需点击侧栏；登录页 → 游客进入路径不受影响。

## BUG-066 · 建档表单自动预填默认身体数据（女/26岁/158cm/58kg/减脂），可直接保存成假档案

- **现象**：打开「个人档案 → 现在建档 / 编辑档案」，表单已预填女 / 26 岁 / 158cm / 58kg / 减脂 / 久坐少动；无档案用户直接点保存，这组假数据会被写入 `app.profile`。
- **层面**：前端档案弹窗与 Mock（`frontend/src/components/profile/ProfileModal.vue`、`frontend/src/stores/profile.js`、`frontend/mock/store.js`、`frontend/mock/index.js`）。
- **根因**：
  1. `form` 的 reactive 初始值直接写死为上述默认值；`fillForm()` 对缺失字段再用 `Number(x) || 26/158/58`、非「男」即「女」等 `||` 兜底，把「未知」渲染成具体值。
  2. 新用户无档案时点「现在建档」直接进入编辑态，表单已满；保存前没有必填校验，默认值被当作真实数据提交。
  3. Mock `GET /profile` 恒返回 `DEFAULT_PROFILE`，本地看不到空档案，掩盖首次建档流程。
  4. 后端 PUT 要求五个核心字段必填（与 DB 可空不一致），前端为凑契约而使用默认值。
- **状态**：已修（2026-12-02）。
- **修复**：
  1. `ProfileModal` 表单初始值全部置空（`null`/`''`），新增 `resetForm()` 与统一入口 `hydrateForm()`；`fillForm()` 改用 `??` / `numOrNull`，只回填合法真实值（性别仅男/女，0 不再被吞）。
  2. 五个核心字段（性别/年龄/身高/体重/健康目标）保存前校验，缺失时高亮并阻止提交；活动水平不预选，未选时省略该键由后端默认「久坐少动」，UI 明示。
  3. 查看态缺项口径：文本类「未填写」、数值类「—」、能量目标「未计算」；昵称/头像仅作展示兜底，保存空值写 `null`。
  4. Mock 支持 `POST /api/__reset?profile=empty` 清空档案，`GET /profile` 空档案返回 404/1004；`PUT /profile` 与后端一致校验五个必填字段。
  5. `stores/profile.js` 的 `load()` 支持 `{ force: true }`，打开弹窗强制回源，避免 Agent 对话中更新档案后被缓存挡住。
  6. 年龄/身高/体重改用 `el-input`（`inputmode` 数字键盘）+ 全角数字转半角净化，避免 `el-input-number` 的 `type=number` 在中文输入法/全角数字下吞键，并恢复与其他输入框一致的左对齐；身高/体重纯数字占位在 1x/1.25x 缩放下比中文占位高 1px，按设备像素比在占位态做 1px 视觉补偿（填入数字后保持几何居中，1.5x 及以上不补偿以免过冲）。
  7. e2e 增加「空档案 → 1004 → 部分 PUT 1001 → 完整 PUT 成功且 activity 默认久坐少动」；UI 冒烟增加「空档案 → 空白表单 → 保存被 5 项高亮拦截 + 输入框左对齐/全角可输入」。
- **验证**：`npm run build` 通过；mock 模式 e2e 17 项全过；空档案临时脚本验证空表单与 5 项高亮拦截；现有档案编辑回填真实值。

## BUG-067 · 个人档案顶部「目标」与列表「健康目标」重复展示

- **现象**：个人档案查看态，顶部 hero 卡片显示「目标：维持」，下方字段列表又出现一行「健康目标：维持」，同一个值重复展示。
- **层面**：前端档案弹窗（`frontend/src/components/profile/ProfileModal.vue`）。
- **根因**：hero 的 `目标：{{ goalLabel }}`（原第 42 行）与列表「健康目标」行（原第 67-72 行）绑定同一个 computed `goalLabel`，纯展示冗余；该结构继承自 HTML 原型（`原型演示/main.html:2881/2890`）。
- **状态**：已修（2026-12-02）。
- **修复**：删除列表中的「健康目标」行，保留顶部 hero 的「目标：…」摘要；`goalLabel` 仍供 hero 使用。
- **验证**：查看态列表不再出现「健康目标」行，hero 目标正常显示；`npm run build` 通过。

## BUG-068 · 未填档案昵称时弹窗显示「小膳」、左下角显示「游客」（展示名兜底链不一致）

- **现象**：未填写档案昵称时，个人档案弹窗 hero 自动补「小膳」，但对话界面左下角用户区显示「游客」，同一用户两处名字不一致。
- **层面**：前端 store 与两处展示（`frontend/src/stores/profile.js`、`frontend/src/components/profile/ProfileModal.vue`、`frontend/src/components/sidebar/SessionSidebar.vue`）。
- **根因**：展示名有两个数据源、两条不一致的兜底链——档案昵称 `app.profile.name`（可空，未填保存为 `null`）与账号昵称 `app.user_account.nickname`（游客后端硬编码为「游客」，`backend/app/routers/auth.py:159`）。弹窗用 `p.name || '小膳'` 完全不看账号昵称；左下角用 `profile?.name || auth.user?.nickname || …`，游客落到「游客」。
- **状态**：已修（2026-12-02）。
- **修复**：`stores/profile.js` 新增唯一 `displayName` computed（档案昵称 → 账号昵称 → 用户名 → 小膳），弹窗 hero 与左下角用户区统一读取该值，删除各自重复的兜底链。
- **验证**：游客未填昵称时两处均显示「游客」；填写档案昵称后两处同步更新；`npm run build` 通过。

## BUG-069 · 建档输入非法字符无任何提示；自定义过敏原写进数据却不显示

- **现象**：
  1. 年龄/身高/体重输入字母、符号时被静默删除，框里没反应也没说明；昵称到 10 字静默截断，无字数计数；过敏原自定义项空白/重复/超长静默丢弃。
  2. 范围错误（如年龄 300）保存时统一提示「请先补全」，把「填错」说成「没填」。
  3. 自定义过敏原添加成功后数据已写入，但胶囊列表只渲染预设 `options`，自定义项不显示，用户以为没添加成功。
  4. 输入框有错误时点「保存/取消」，失焦校验先插入错误文案把按钮顶走，本次点击可能丢失。
- **层面**：前端档案弹窗（`frontend/src/components/profile/ProfileModal.vue`、`frontend/src/components/profile/PillGroup.vue`）。
- **根因**：
  1. `sanitizeNumber` 只做过滤、不返回「是否过滤过」；`maxlength` 与 `PillGroup.confirmCustom` 均为静默丢弃。
  2. `fieldInvalid` 同时表达空值与越界，保存时无法区分两类错误。
  3. `PillGroup` 模板 `v-for="opt in options"` 只遍历预设项，自定义项只存在于 `modelValue`。
  4. 字段错误文案在 `el-form-item` 内动态插入，改变表单高度；点击 footer 按钮时 blur 先触发，按钮在 mousedown 与 mouseup 之间位移。
- **状态**：已修（2026-12-02）。
- **修复**：
  1. `sanitizeNumber` 返回 `{ value, rejected }`；数字框输入时即时过滤并显示「年龄只能输入整数」/「只能输入数字（最多一位小数）」，合法后自动清除；身高/体重限制最多 1 位小数（年龄仅整数），失焦时去掉尾部孤立的「.」。
  2. 新增 `fieldEmpty` / `fieldIssue` / `fieldErrorText` 单一规则源；失焦时校验范围（年龄 10–100 整数、身高 120–220、体重 30–200），保存时区分「请先补全」与「请检查」。
  3. 昵称增加 `show-word-limit` 字数计数；过敏原自定义项增加 12 字/10 项上限与重复/预设项提示，并修复自定义胶囊不渲染（`pillOptions = 预设 + 自定义`）。
  4. 自定义过敏原输入框占位改为「输入过敏原」（原「回车确认（最多 12 字）」在 104px 内被截断，改为短占位又太空）；输入框宽度收窄到 91px，使占位文字左右留白各 13px；输入框与 `0/12` 计数器包成 `.pill-input-group` 不换行组，避免计数器单独折到下一行左侧；胶囊/输入框/添加按钮统一 31px 高并用 flex 垂直居中，输入框 `padding-top:2px` 让中文占位与胶囊文字中心对齐（实测均为 16.5px），修复胶囊文字偏下、输入框占位偏上。
  5. 自定义过敏原输入框加原生 `maxlength=12` 硬上限（兼容中文输入法），到上限计数器变琥珀色；确认时的超长校验仅作粘贴/程序化输入的兜底。
  6. footer 按钮加 `@mousedown.prevent`，避免失焦校验插入文案把按钮顶走导致点击丢失。
  7. 错误块加 `role="alert"`、输入框加 `aria-invalid`/`aria-describedby`。
- **验证**：`npm run build` 通过；mock 17 项 e2e 全过；浏览器脚本验证：字母输入被过滤且提示、300 失焦提示范围、修正后清除、昵称 10/10 计数、过敏原重复/超长/成功添加、保存同时出现「请先补全」与「请检查：年龄」、清空后 5 项高亮。

## BUG-070 · 当前规划面板底部「看完整食谱」与「确认方案」高度不一致

- **现象**：当前规划面板「食谱概览」下方两个并排按钮，左侧「看完整食谱」明显高于右侧「确认方案」，顶部基本齐、底边不齐。
- **层面**：前端全局样式（`frontend/src/styles/base.css` 的 `.plan-actions button` 与 `.fix-btn`）。
- **根因**：两个按钮高度来源不同——`.plan-actions button` 只给 `padding: 10px`、无 `height`，左按钮靠「13px 行高 + 上下 padding + 边框」撑到约 37.6px；右按钮 `.fix-btn` 写死 `height: 32px`。`.plan-actions` 默认 `align-items: stretch`，左侧被拉高至内容高度，右侧因显式高度保持 32px 并对齐交叉轴起点，于是底边相差约 5.6px。另：`ui-spec.md:157` 原设计左侧为 13px 灰色文字链，实现漂移为等宽描边按钮，也是两套盒模型的来源。
- **状态**：已修（2026-12-02）。
- **修复**：`.plan-actions button` 统一改为 `height: 32px; padding: 0 12px; line-height: 1; display: inline-flex; align-items: center; justify-content: center`；加 `.plan-actions .fix-btn { width: auto }` 收敛 `.fix-btn` 自身的 `width: 100%`。改动只作用于 `.plan-actions` 作用域，不影响对话餐卡/食材卡中的 `.fix-btn`。
- **验证**：在 5173 真实页面注入同结构按钮实测：两按钮高度均 32px，底边差 0。

## BUG-071 · 营养提示名称/状态重复、三要素伪表格未对齐

- **现象**：
  1. 「维生素C」与「低于参考量」在卡片头和摘要句里各出现一次。
  2. 「作用 / 缺乏后果 / 富含来源」用行内标签模拟两列，标签列宽不一致，正文换行后回到容器最左，和上一行正文不对齐；来源 chip 换行同样不齐。
- **层面**：后端营养提示生成/读取（`backend/app/routers/mealplan.py`）+ 前端面板（`frontend/src/components/tools/panels/CurrentPlanPanel.vue`）。
- **根因**：
  1. `_build_nutrition_tips` 生成 `headline = "{name_zh}：{body}"`，body 末尾又拼了 `status`；前端模板同时渲染 `title`、`status` 胶囊和 `headline`，同一信息表达三次。存量方案已按旧格式落库。
  2. 三要素只是普通 `div`，`.pt-label` 为 `inline-block; min-width: 44px`，而「缺乏后果」4 个 12px 汉字实际约 48px，标签列 44/48px 不统一；正文不是独立列，换行后不缩进。
- **状态**：已修（2026-12-02）。
- **修复**：
  1. `_build_nutrition_tips` 的 headline 只保留数值摘要，不再拼名称与状态；`_normalize_tips_for_ui` 读取时剥离存量 headline 的「名称：」前缀与「，状态」后缀，旧方案免重新生成。
  2. 前端三要素改为 `<dl>/<dt>/<dd>` + `display: grid; grid-template-columns: 60px 1fr`，正文与来源 chip 都放进右列，换行自动对齐；mock 数据的 headline 同步为新格式。
- **验证**：`py_compile` 通过；`npm run build` 通过；mock 模式真实渲染当前规划面板，实测 headline 为「方案日均约 456mg，18 岁以上 RNI 800mg」，三行字段 grid 列为 `60px / 208px`，长文本与 chip 换行均对齐到右列；后端单测三种输入（旧格式、部分覆盖、新格式）清洗结果正确。

## BUG-072 · 营养提示「参考来源」行未与字段正文列对齐

- **现象**：参考来源标签与上方字段左边缘对齐，但后面的来源 chip 起点明显比「作用 / 缺乏后果 / 富含来源」的正文列更靠左；chip 换行时也会回到容器最左。
- **层面**：前端面板（`frontend/src/components/tools/panels/CurrentPlanPanel.vue`）。
- **根因**：「参考来源」行在 `<dl class="pt-fields">` 之外，另用 `.pt-refs { display: flex; gap: 6px }`；chip 起点由标签文字宽度（11px × 4 ≈ 44px）+ 6px 决定，约 50px，而字段行正文列固定为 `60px + 8px = 68px`。标签字号 11px 也与字段标签 12px 不一致。
- **状态**：已修（2026-12-02）。
- **修复**：参考来源行复用 `.pt-field`（同一 `grid-template-columns: 60px 1fr`），标签改用 `.pt-label`，chip 包进 `.pt-value.pt-ref-list`；`.pt-refs` 只保留 `margin-top`，删除独立的 flex 与 `.pt-refs-label`。
- **验证**：mock 模式真实渲染实测四行标签 left 均为 1069px、正文列 left 均为 1137px，grid 为 `60px / 208px`；`npm run build` 通过。

## BUG-073 · 退出登录确认框内边距过窄、四边贴边

- **现象**：侧边栏「退出登录」确认框标题、正文、按钮几乎贴着边框，标题与正文之间、正文与按钮之间间距局促，圆角 4px 偏生硬，与系统其他弹窗的留白差异明显。
- **层面**：前端侧边栏（`frontend/src/components/sidebar/SessionSidebar.vue`）+ 全局样式（`frontend/src/styles/base.css`）。
- **根因**：用的是 Element Plus `ElMessageBox`，其默认 `--el-messagebox-padding-primary: 12px`、`border-radius: 4px`；项目此前只给 `el-dialog` 定制过 26/32px 内边距与 16px 圆角，MessageBox 未纳入统一规范。
- **状态**：已修（2026-12-02）。
- **修复**：调用处加 `customClass: 'app-confirm-box'`；`base.css` 全局覆盖（MessageBox teleport 到 body，scoped 样式无效）：内边距 24/28px、圆角 16px、阴影对齐 `el-dialog`，标题 17px/600，标题下间距 14px，关闭按钮 28×28 内移，按钮区上间距 22px、按钮间距 10px、按钮 36px 高 / 最小宽 84px。
- **验证**：`npm run build` 通过；浏览器刷新后目测验收。

## BUG-074 · 「为什么这样搭」done.sections 有值但前端不渲染，正文只剩引导语

- **现象**：已建档账号先发「今天吃什么三餐」排出一套方案，同一会话再发「为什么这样搭配」，助手正文只有一句「搭配依据已经整理好了，分节如下。」，后面什么都没有；SSE `done.sections` 有 1 条（真实 LLM 下为多节），`app.message.structured_output.sections` 也已落库，但页面一处未渲染。
- **层面**：前端对话渲染（`frontend/src/stores/chat.js` + `ChatMessage.vue`）+ 契约验收口径。
- **根因**：不是 BUG-057 回退——`chat.py` 的透传、落库、历史回看三项均正常。缺陷在 IMP-021 的第三环「前端分节 renderer」从未启动：`grep -rn "sections" frontend/src` 为 0，`ChatMessage` 只渲染 `text` / `sources` / `blocks`。三处口径叠加导致「功能不通而无人报错」：① `改进项.md` 的 IMP-021 仍标「未开始」且现状描述停留在自由 Markdown 方案；② BUG-057 验收标准只写「`done.sections` 有值」，是 HTTP 层证据、不含渲染层；③ `agent-output-contract.md` 把 `sections` 标为「可选」，未写「一旦非空必须渲染」。
- **状态**：已闭环（2026-12-03 测试复验）。
- **修复**：
  1. [schema.js](github仓库/frontend/src/utils/schema.js) 新增 `normalizeSections`：`{title, points[]}` 归一化，兼容 points 元素为 `{text|content|label}`，空节丢弃；
  2. [chat.js](github仓库/frontend/src/stores/chat.js) `done` 消费 `payload.sections`；`toMessage` 从 `structured_output.sections` 还原，历史会话可回看；
  3. 新增 [ExplainSections.vue](github仓库/frontend/src/components/chat/ExplainSections.vue)：按 `title` / `points[]` 渲染，逐节折叠、`#` 锚点；[ChatMessage.vue](github仓库/frontend/src/components/chat/ChatMessage.vue) 在正文下渲染，与 `RendererHost` 餐卡并存；[ChatPane.vue](github仓库/frontend/src/components/chat/ChatPane.vue) 滚动观察加入 `sections.length`，流末到达即跟随滚动；
  4. 契约改为「可选事件字段，但一旦非空必须渲染」；IMP-021 台账同步更新。
- **验证（2026-12-02 真实浏览器）**：游客建档 →「今天吃什么三餐」→「为什么这样搭配」，页面渲染 3 节 / 9 条要点；折叠/展开正常，锚点 hash `#sec-msg_...-0`；`structured_output.sections` 落库 3 节；刷新后从历史还原 3 节；`npm run build` 通过。
- **测试复验（2026-12-03，基线 master `cbd4a14`，修复 `a3dda30`）**：测试岗逐条复验四条建议均落地；同一 `grep -rn "sections" frontend/src` 由 0 处变为 16 处（6 个文件）；历史回看已补（`stores/chat.js:58` 从 `item.sections || item.structured_output.sections` 经 `normalizeSections` 还原）；`normalizeSections` 单测覆盖空节丢弃、纯字符串节、`{text}` 元素、非数组降级、`undefined/[]` 输入；`npm run build` 通过；锚点 id `sec-${messageId}-${i}` 在多轮对话中不冲突（`ChatMessage` 已传 `:message-id="message.id"`）。ui-smoke 的分节断言已加，并已在真实后端下随完整脚本跑通（2026-12-03，21/21）；脚本稳定性修复见 IMP-107。
- **口径补充**：A10/A12 这类跨层字段，验收必须落到「页面上看得见」，不能停在「`done` 里有值」；`sources` 当初也补过渲染层，本次 `sections` 是同型反例。
- **关联**：BUG-057（透传/落库已修，渲染层由本条承接）、IMP-021。

## BUG-075 · 部署源码目录意外消失，容器仍在运行

- **现象**：2026-12-03 发现 `/home/ubuntu/diet-agent-git` 不存在；`docker compose ls` 仍指向该目录的 `docker-compose.yml`，但文件已没了；站点 8080 仍健康（容器基于已构建镜像继续运行）；`update.sh` 与每日备份 cron 的路径失效。
- **层面**：部署/运维。
- **根因**：未确认（可能误删、清理脚本或人为操作）。裸仓库 `/home/ubuntu/diet-agent.git` 与旧目录 `/home/ubuntu/diet-agent-old` 尚在。
- **状态**：已恢复（2026-12-03）。
- **处理**：从裸仓库本地 clone 恢复目录 → 从 `diet-agent-old` 复制 `deploy/.env`/`backups` → 从 GitHub 增量 fetch 3 个新提交 → `git push origin` 同步裸仓库 → `docker compose up -d --build`；重建 `update.sh`。
- **改进**：见 IMP-098（健康检查）、IMP-102（回滚 tag）。

## BUG-076 · 清理 crontab 时 `set -e` + `grep -v` 返回非零，导致 crontab 被清空

- **现象**：手工合并 cron 后 `crontab -l` 为空，每日备份任务丢失。
- **层面**：部署/运维。
- **根因**：`crontab -l | grep -v ...` 在无匹配行时 `grep` 退出码为 1；外层 `set -e` 使子 shell 在 `echo` 新条目前退出，`crontab -` 收到空输入。
- **状态**：已修复（2026-12-03）。
- **处理**：改用 `crontab /tmp/diet-cron` 直接写入单条任务；`backup-db.sh` 已实际运行成功。
- **改进**：见 IMP-099（cron 单入口）、IMP-105（监控）。

## BUG-077 · 服务器从 GitHub clone 仓库超时，阻塞部署

- **现象**：`git clone` 与 `git clone --depth 1` 都在 `Cloning into...` 后长时间无进展；`git ls-remote` 正常。
- **层面**：部署网络。
- **根因**：腾讯云到 GitHub 的大对象传输慢/不稳定；浅克隆也未能完成。
- **状态**：已绕行（2026-12-03）。
- **处理**：服务器 `git init --bare /home/ubuntu/diet-agent.git`，本地通过 SSH `git push deploy` 直推；工作目录从裸仓库本地 clone；GitHub 仅作代码托管/增量备份。
- **改进**：见 IMP-097。

## BUG-078 · SSH 22 超时（sshd 正常监听），8080 正常

- **现象**：本地 `ssh 43.138.237.225:22` 超时；`ss` 显示 `sshd` 监听 `0.0.0.0:22`；公网 8080 健康。
- **层面**：网络/云安全组。
- **根因**：云安全组或本地网络阻断 22（未最终确认）。
- **状态**：已绕行（2026-12-03）。
- **处理**：`/etc/ssh/sshd_config.d/443.conf` 增加 `Port 443`，安全组放行 443；本地 `deploy` remote 改为 `ssh://...:443/...`；22 保留备用。
- **改进**：见 IMP-104。

## BUG-079 · 旧备份 cron 指向已改名目录，任务会静默失败

- **现象**：crontab 仍为 `cd /home/ubuntu/diet-agent/deploy && ... backup-db.sh`，但目录已改名为 `diet-agent-git`；任务每天会失败且无告警。
- **层面**：部署/运维。
- **根因**：目录重命名后未同步 cron；同时存在 `backup-daily.sh` 重复任务。
- **状态**：已修复（2026-12-03）。
- **处理**：cron 改为 `/home/ubuntu/diet-agent-git/deploy` + `BACKUP_DIR=/home/ubuntu/diet-backups`；删除重复任务；手动跑一次并做恢复演练（43 张表）。
- **改进**：见 IMP-099。

## BUG-080 · 部署 `.env` 缺 `DEEPSEEK_BASE_URL`

- **现象**：本地 `agent/.env` 有 `DEEPSEEK_BASE_URL`，但 `deploy/.env` 与 compose 未带；容器回落到默认 `https://api.deepseek.com`。
- **层面**：部署配置。
- **根因**：从本地 `.env` 生成 deploy env 时只拷贝了 key/model，未做键集合对齐。
- **状态**：已修复（2026-12-03）。
- **处理**：compose 增加 `DEEPSEEK_BASE_URL: ${DEEPSEEK_BASE_URL:-https://api.deepseek.com}`，`.env.example` 补键；本次默认值与本地一致，无需重启。
- **改进**：见 IMP-100。

## BUG-081 · 新账号首登 `GET /api/profile` 404 被误认为故障

- **现象**：登录/游客进入后控制台报 `:8080/api/profile 404`，用户以为部署坏了。
- **层面**：前端/契约口径。
- **根因**：后端按契约用 `1004`/404 表示「档案不存在」，前端按空态处理并显示「现在建档」；浏览器仍会记录网络 404；部署说明未提前说明。
- **状态**：非缺陷，口径已补充（2026-12-03）。
- **处理**：部署说明/验收清单注明「首次登录需建档，404 属预期」；前端空态已有「现在建档」按钮。
- **改进**：见 IMP-103。

## BUG-082 · 游客首登问候气泡「现在建档」点击无反应（模板引用了未定义函数）

- **现象**：游客登录进入首页后，问候语「你好，我是膳宝」气泡里的「现在建档」按钮点击无反应，控制台也无报错；同页「开启新对话」后的欢迎页「现在建档」按钮正常。
- **层面**：前端对话页（[ChatPane.vue](github仓库/frontend/src/components/chat/ChatPane.vue)）。
- **根因**：`05b3f55` 增加首登建档提示时，模板写了 `@click="openProfile"` 并引入 `useUi`，但 `<script setup>` 里没有定义 `openProfile`（该函数只存在于 WelcomeScreen）。Vue 将未知标识符编译为 `_ctx.openProfile`，运行时为 `undefined`；事件绑定值为 falsy 时 Vue 不挂监听器，因此**点击静默丢失且不抛异常**。
- **状态**：已修（2026-12-03）。
- **修复**：ChatPane 补 `openProfile()`，并统一 ChatPane / WelcomeScreen 两个「现在建档」入口都设置 `ui.profileMode = 'edit'`、`ui.profileOpen = true` 直开编辑态，不再先展示一次空档案视图（与 ClarifyBlock 一致）。
- **验证**：游客登录后点击问候区「现在建档」以及「开启新对话」后点欢迎页「现在建档」，均直接打开「编辑档案」弹窗（`.profile-empty` 为 0）；`npm run build` 通过。另用 SFC 编译器扫描全部组件，模板引用未定义绑定仅此一处。

## BUG-083 · 固定方案后点「替换」报 500（superseded_at 列不存在）

- **现象**：用户已有一份 fixed 方案，再确认另一份覆盖同期的方案时，对话里出现「替换 / 取消」；点「替换」后回复「确认方案失败：服务器内部错误: (psycopg.errors.UndefinedColumn) column "superseded_at" of relation "meal_plan" does not exist」，新方案没有固定成功。
- **层面**：数据库迁移缺失（后端固定接口 + 库结构）。
- **根因**：BUG-018 的「方案取代」修复只把代码和文档写进了仓库，落库迁移文件从未入库也不曾应用。BUG-018 引用 `database/39_方案取代与报告聚合去重_v1.2r3.sql`，但仓库里 39 前缀被过敏原修订占用，该文件不存在，`migrations.manifest` 也没有登记。运行库仍是 v1.2r2 基线，三处都不满足：
  1. `app.meal_plan` 没有 `superseded_at` / `superseded_by_plan_id` 列 —— `fix_plan` 的单条 UPDATE 在解析期就报 `UndefinedColumn`（本次直接报错点）；
  2. `meal_plan_status_check` 只允许 `draft/candidates/fixed`，写 `status='superseded'` 会被拒绝；
  3. `guard_meal_plan_update` 把 `fixed` 方案视为全字段只读，且状态流转表不含 `fixed → superseded`，会抛 `55000/23514`。
- **状态**：已修（2026-12-04，迁移文件已补，待应用到运行库后复验）。
- **修复**：
  1. 新增幂等迁移 [database/71_方案取代与报告聚合去重_v1.2r8.sql](github仓库/database/71_方案取代与报告聚合去重_v1.2r8.sql)：补两列 + 自引用外键、状态枚举放行 `superseded`、守卫放行且仅放行 `fixed → superseded`（自动清空 `fixed_at`、补 `superseded_at`）、`app.recent_micro_balance` 按餐位去重（同口径于 `nutrition.py::_load_selected_window`）。
  2. 登记 [database/migrations.manifest](github仓库/database/migrations.manifest)（`2026-12-04-plan-supersede`），`deploy/migrate.sh --check` 可发现遗漏。
  3. 空库重建链路补上：[docker/initdb/59zzz_supersede.sh](github仓库/docker/initdb/59zzz_supersede.sh) 自动应用 71 号，`00_preflight.sh` 要求该文件在交付包内，`60_verify.sh` 断言 `superseded_at` 列存在。
- **复验**：应用迁移后生成一份方案 → 固定 → 再生成同日期段方案 → 固定 → 点「替换」，应返回「已确认，方案已生效。已取代同期的旧方案。」；旧方案状态变 `superseded`、`fixed_at` 为空、`superseded_at`/`superseded_by_plan_id` 有值；周/月膳食报告不再重复累计。
- **备注**：这是第二次「代码先用了列、迁移没入库」（前一次是 37 号 `is_executed`）。新增列 / 枚举 / 触发器行为时必须同时改 `database/` 与 `migrations.manifest`，并在空库重建里验证。

## BUG-084 · 「排明天的一日三餐」正文说明天、餐卡却是今天

- **现象**：输入「生成明日的一日三餐」或「帮我配明天的三餐」，Agent 正文按用户话术回复「明天」，但下方餐卡标题仍显示「今日三餐」，且卡片内容实际是今天的方案；正文与卡片日期不一致。
- **层面**：Agent 意图/日期解析（[agent.py](github仓库/agent/agent.py)、[target_resolver.py](github仓库/agent/target_resolver.py)）+ 前端卡片标题（[schema.js](github仓库/frontend/src/utils/schema.js)、[MealCardBlock.vue](github仓库/frontend/src/components/renderer/blocks/MealCardBlock.vue)）。
- **根因**（两层独立缺陷叠加）：
  1. **快路径丢日期**：`_regex_intent` 命中「三餐」后只返回 `plan_day`，`_fast_generate` 直接调用 `_resolve_gen_params`；后者对 `plan_day` 硬编码 `start_date = end_date = 今天`，完全不看用户原话。于是方案实际生成在今天，正文却顺着用户话术说「明天」。
  2. **日期词表缺「明日」**：`target_resolver` 只认「今天/明天/后天」，不认「明日/次日/今日」，连确定性兜底也解析不出。
  3. **单日标题写死**：前端 `PLAN_TITLES['日'] = '今日三餐'`，`normalizeMealCard` 又用 `planTypeTitle(planType)` 覆盖后端标题，`start_date` 明明有值却不用；单日视图本身也不显示日期。即使方案真排到明天，卡片仍写「今日」。
- **状态**：已修（2026-12-04）。
- **修复**：
  - `target_resolver` 新增统一相对日期词表 `REL_DAYS`（大后天/后天/明日/次日/明天/今日/今天）与 `relative_date()`，`generation_scope`、`scope_dates`、`local_edits.explicit_target` 共用；`regenerate_flow` 的日期判定同步补「明日/今日」。
  - `agent` 新增 `_apply_explicit_scope(kind, gp, message)`：快路径与离线兜底都用用户原话覆盖生成范围；`plan_day/plan_meal` 取单日，`plan_week` 以该日为起点排满 7 天。
  - Agent 输出 `date_label`，`blocks.meal_card_block` 按真实 `start_date` 生成标题（如「🗓️ 明天三餐 · 12-05」），不再写死「今日食谱」。
  - 前端新增 `planDateLabel()` / `planTitleFor()`，`normalizeMealCard`、`normalizeCurrentPlan` 优先用 Agent 标题、缺省按 `start_date` 推导；单日卡片副标题显式展示方案日期。
  - 叙事锚定：`_plan_brief` 首行输出「方案日期：YYYY-MM-DD（明天）」，`_NARRATE_SYSTEM` / `_REVIEW_SYSTEM` 要求正文日期必须与方案数据一致。
- **验证**：新增 `test_plan_flow` 三条快路径用例（明天/明日/明天开始一周）与 `test_v21_target_resolver` 明日/次日用例；全量 138 条 Agent 单测全部通过；`npm run build` 通过。直接调用 `meal_card_block`，明日单日方案输出 `title=🗓️ 明天三餐 · 12-05`、`date_label=明天 · 12-05`，`_plan_brief` 首行为「方案日期：2026-12-05（明天）」。本地全栈经 `/api/agent/chat` 实测「帮我配明天的三餐」与「生成明日的一日三餐」：正文均为「明天（12月5日）…」，餐卡 `title=🗓️ 明天三餐 · 12-05`、`start_date/end_date/slot_date=2026-12-05`，正文无「今天」。

## BUG-085 · 「换成有牛肉和萝卜的」被答成「没有这样的菜」，实际库里有白萝卜炖牛肉

- **现象**：用户先说「换一道菜」，Agent 追问换哪道；用户答「青椒洋葱炒猪肉」后，Agent 回复「本餐暂时没有既照顾到忌口、又能顶住结构的牛肉萝卜菜可选」。实际库里存在 `DISH-032 白萝卜炖牛肉`（牛肉 + 白萝卜，`is_generation_enabled=true`），且换进一份真实午餐时营养/结构可通过。
- **层面**：后端单菜替换检索（[local_edit.py](github仓库/backend/app/services/rule_engine/local_edit.py)）+ Agent 失败叙事（[agent.py](github仓库/agent/agent.py)）。
- **根因**：
  1. `replace_dish_candidates` 把 `replacement_query` 当成**整串子串**匹配菜名/食材名：`牛肉和萝卜` / `牛肉萝卜` / `牛肉炖萝卜` 都匹配不上 `白萝卜炖牛肉`；也没有「萝卜 → 白萝卜/胡萝卜」别名。
  2. 池空后后端只返回一句「没有符合安全约束及本餐推荐结构的替代菜」，把「没匹配到」「营养不满足」「过敏冲突」混在一起。
  3. Agent 叙事提示词又强制从「主食冲突 / 餐次适配 / 忌口或结构」三选一解释，模型只能编出「忌口」——违反零编造铁律。
- **状态**：已修（2026-12-04）。
- **修复**：
  - `local_edit.py` 新增 `parse_dish_query()`：按和/与/及/、/空格分词，剥离「有/的/换掉」等填充词，识别无分隔词里的已知食材，支持 `萝卜 → 白萝卜/胡萝卜` 别名；`replace_dish_candidates_detailed()` 全命中优先、无全命中时退化为至少命中一半概念的部分匹配，并标注 `partial_match`。
  - `mealplan.py` 的 `/dish/replace` 改为返回结构化 `data.reason`（`no_matching_dish` / `partial_match` / `allergen` / `nutrition_infeasible` / `structure_infeasible` / `budget_infeasible` / `data_incomplete`）及 `terms` / `partial`。
  - `agent.py` 新增 `_edit_failure_reply()` / `_edit_failure_context()`，按真实 reason 说话；删除「必须从三种规则原因里选一个」的强制提示，明确禁止编造忌口/疾病/结构原因。
- **验证**：新增 `backend/tests/test_v22_replace_query.py`（分词、全命中优先、部分匹配、无匹配）与 `agent/test_edit_failure_reply.py`（reason → 文案、`_tool_exec` 集成）；后端 18 条、Agent 5 条相关单测通过。真实库复现：`牛肉和萝卜` / `牛肉萝卜` / `牛肉炖萝卜` 均把「白萝卜炖牛肉」排到第一；`/dish/replace` 实测 `replacement_query=牛肉和萝卜` + `allow_approximate=true` 成功换入「白萝卜炖牛肉」，`replacement_query=榴莲` 返回 `data.reason=no_matching_dish`。

## BUG-086 · 换菜追问后回「午餐的番茄炒蛋」未匹配「少油番茄炒蛋（少盐）」，掉进通用问答并带知识库后缀

- **现象**：用户点「换一道菜」，Agent 追问哪一道；用户回「午餐的番茄炒蛋」。Agent 没有执行换菜，而是当成营养问答，回复「午餐的番茄炒蛋可以换…」并输出「知识库暂未收录该主题，以上为通用营养常识，未引用资料。」和医疗免责声明。
- **层面**：Agent 多轮 pending / 菜名匹配（[agent.py](github仓库/agent/agent.py)、[local_edits.py](github仓库/agent/local_edits.py)）。
- **根因**：
  1. 餐卡里的菜叫「少油番茄炒蛋（少盐）」，用户自然简写成「番茄炒蛋」并带餐次前缀「午餐的」；`_pending_target_from_dish()` / `resolve_dish()` 只做整串包含，匹配不上。
  2. 匹配不上后 pending 分支没有兜底，消息落到通用问答，才触发了 `_GENERAL_ADVICE_SUFFIX`。
  3. 追问提示词还举例「午餐的番茄炒蛋」，引导 LLM 使用了不完整菜名。
- **修复**：
  - 新增 `dish_name_matches()`：先整串包含，再剥离餐次前缀（今天/午餐的）、括号后缀（少盐）和少油/少盐/清蒸等修饰词后比较；`resolve_dish()` 与 `_pending_target_from_dish()` 共用。
  - pending 状态下「像菜名但餐卡里匹配不到」时，直接回复餐卡现有菜名让用户对齐，不再落入通用营养问答；pending 保留，可继续回答。
  - 提示词要求追问时使用餐卡中的完整菜名，不要把「少油番茄炒蛋」简写成「番茄炒蛋」。
- **状态**：已修（2026-12-04）。
- **验证**：单测覆盖「午餐的番茄炒蛋」匹配「少油番茄炒蛋（少盐）」、短名匹配、无命中澄清不带知识库后缀；本地全站实测「午餐的番茄炒蛋」→ 列出餐卡菜名且无后缀；「午餐的蘑菇豆腐」→ 正确匹配「蘑菇豆腐快炒」并换成「肉末豆腐」；正常「生成今天午餐」不含知识库后缀。Agent 167 条、后端 110 条单测全过。

## BUG-087 · 同一天多版方案下换菜误报「有几版安排」；问「有哪几版」答成「搭配依据」

- **现象**：用户先生成一版一日三餐并固定，再生成第二版（待确认），然后「换一道菜 → 换掉四季豆炒胡萝卜」。Agent 回复「现在同一天有几版安排里都有四季豆炒胡萝卜，我不确定你指的是哪一餐」；用户追问「现在是有哪几版安排」，Agent 却答「搭配依据已经整理好了」。
- **层面**：Agent 目标解析（[target_resolver.py](github仓库/agent/target_resolver.py)）+ 方案列表回答（[agent.py](github仓库/agent/agent.py)）。
- **根因**：
  1. `_pending_target_from_dish()` 已按菜名反查出方案序号并写入 `args.plan_index`，但 `target_resolver.resolve()` 只看用户原话里的「第几份方案」，**忽略 args.plan_index**；状态里有第 1 版（已固定）和第 2 版（待确认）时，`tr.resolve` 遍历两份方案的同餐位，误报多方案歧义。
  2. 第二版换菜失败后 pending 被清掉；用户问「有哪几版安排」时没有确定性回答分支，被意图分类成 `explain`，输出了「搭配依据」。
- **修复**：
  - `target_resolver.resolve()` 在原话没有方案序号时采信 `args.plan_index`（并校验范围）；pending 反查出的方案序号真正生效。
  - `_run()` 新增「哪几版/几份方案」确定性分支：直接列出当前 `v21_plans` 的版本号、日期范围、状态（待确认/已固定）。
- **状态**：已修（2026-12-04）。
- **验证**：单测覆盖 `args.plan_index` 选中第 2 版、越界报错、「有哪几版」列表；本地全栈实测「第 1 版已固定 + 第 2 版待确认」下「换掉葱爆羊肉」正确改第 2 版晚餐，问「现在是有哪几版安排」返回 2 版及固定/待确认状态。Agent 169 条、后端 110 条单测全过。

## BUG-088 · pending 追问状态把「查营养素推荐量」当成菜名回答

- **现象**：用户「换一道菜」后 Agent 追问哪一道；用户改问「查营养素推荐量」，Agent 却回复「我这边没在餐卡里定位到「查营养素推荐量」。餐卡里目前是…你想换哪一道？」，把知识问题劫持成换菜追问。
- **层面**：Agent 多轮 pending（[agent.py](github仓库/agent/agent.py) `_looks_like_dish_answer` / pending 兜底）。
- **根因**：`_looks_like_dish_answer()` 只看长度、数字和少量动作词；「查营养素推荐量」不含这些词，被误判成菜名回答；随后 pending 无命中分支返回了菜名对齐提示。
- **修复**：`_looks_like_dish_answer()` 增加知识/方案类问题词表（查/推荐量/营养素/维生素/矿物质/补钙/蛋白质/热量/多少/怎么/为什么/哪几/几版/几份/问号等），命中则不按菜名回答；pending 保留，交给正常知识问答/方案列表分支。
- **状态**：已修（2026-12-04）。
- **验证**：单测覆盖「查营养素推荐量」「现在是有哪几版安排」不被判为菜名；本地全栈实测待换菜状态下问「查营养素推荐量」正常走营养问答，不再出现「没在餐卡里定位到」。

## BUG-089 · 「周五的香蕉换成苹果」误报「周五带香蕉的不止一餐」，实际只有一餐有香蕉

- **现象**：用户「换一道菜」后回「周五的香蕉换成苹果」。Agent 回复「周五带香蕉的不止一餐，我还没法确定你要改哪一份」，要求用户再说早餐/午餐/加餐；实际该方案周五只有早餐带香蕉。
- **层面**：Agent 目标解析（[target_resolver.py](github仓库/agent/target_resolver.py)）+ 换菜餐位定位（[local_edits.py](github仓库/agent/local_edits.py)）。
- **根因**：
  1. `scope_dates()` 不认「周五/星期五/礼拜五」，只认「第几天/今天/明天/后天/日期」。用户说的周五被忽略。
  2. `target_resolver.resolve()` 只按日期 + 餐次筛餐位，**不用旧菜名缩小范围**。周五有早/午/晚三餐，于是匹配到 3 个餐位，报多目标歧义。
  3. LLM 把「多餐位歧义」叙述成了「周五带香蕉的不止一餐」，但它并没有真的核对哪几餐有香蕉。
- **修复**：
  - `scope_dates()` 新增周几解析：`周X/星期X/礼拜X` 映射到方案内同星期日期；不在方案内则返回空。
  - `target_resolver.resolve()` 新增 `slot_filter`；`local_edits.execute()` 在用户点名旧菜名时，先用 `_slot_has_dish()` 把候选餐位缩到真正含这道菜的那一餐，再按日期/餐次解析。只有至少一个餐位含该菜时才启用过滤，避免误伤。
- **状态**：已修（2026-12-04）。
- **验证**：单测覆盖「周五」日期解析、按菜名过滤餐位、「周五的香蕉换成苹果」只命中早餐；本地全栈实测一天三餐方案中「周四的香蕉换成苹果」正确只改周四早餐，午餐/晚餐不变，不再报「不止一餐」。Agent 172 条、后端 110 条单测全过。

## BUG-090 · 早餐同餐出现两道水果（燕麦牛奶粥 + 橙子 + 猕猴桃）

- **现象**：网页验收时早餐候选出现「燕麦牛奶粥 + 橙子 + 猕猴桃」，同一餐两道独立水果。
- **层面**：规则引擎早餐组合与硬校验（[meal_templates.py](github仓库/backend/app/services/rule_engine/meal_templates.py)、[portion_policy.py](github仓库/backend/app/services/rule_engine/portion_policy.py)）。
- **根因**：早餐枚举的「1 主食 + 2 非蛋白配菜」路径（湿主食/干主食各一条）把 8 种水果和牛奶/酸奶放进同一个配菜桶，只按 `template_for` 去重；而 BUG-062 的去重只拦「双饮品」和「同一种乳制主料」，从未限制水果数量。橙子（133）与猕猴桃（138）互不重复，于是被合法枚举出来；打分侧也没有水果数量惩罚，排到前排后进入餐卡。
- **修复**：新增 `breakfast_single_fruit()`：早餐同餐「独立水果菜」最多 1 道，并入 `breakfast_dedupe_ok()` 这一唯一事实来源，`template_for`（生成/替换/局部编辑）与 `breakfast_shape`（份量校验）同时生效。含水果的复合甜碗（如燕麦香蕉酸奶碗，roles 兼含主食+水果）算一道主食，不占水果位，「甜碗 + 1 种水果」仍合法；午/晚/加餐不受影响。
- **状态**：已修（2026-12-04）。
- **验证**：新增 `test_breakfast_single_fruit_rule` / `test_breakfast_enumeration_blocks_two_fruits` / `test_breakfast_rejects_two_fruits`：`117+133+138` 早返回 `None`，`117+133`、`122+129+131`、`030+133` 仍合法，加餐 `133+138` 不受影响；枚举结果不再产出双水果组合。相关规则引擎单测 24 条 + 关联模块 15 条全过。

## BUG-093 · 「换掉午餐的白米饭」没给替代选择，自动挑成杂粮饭并只让用户接受/拒绝

- **现象**：用户「换一道菜」后回「换掉午餐的白米饭」。Agent 直接说「把白米饭换成杂粮饭这个方向可以，不过只换这一道菜时营养上只能近似匹配…你要是能接受这个近似结果，我就按这个换法再试一次」，只给了一个杂粮饭，没有其他主食可选。
- **层面**：Agent 换菜流程（[agent.py](github仓库/agent/agent.py)、[local_edits.py](github仓库/agent/local_edits.py)）+ 后端替换候选（[mealplan.py](github仓库/backend/app/routers/mealplan.py)）。
- **根因**：
  1. 用户没指定替代菜时，`replace_dish` 走同角色替换；后端只在候选池里取 `pool[0]`（打分最优），不返回其他可行菜。
  2. Agent 的回复只描述最终选中的那一道，没有替代方向可展示。
  3. 营养近似被拒时，提示也只围绕 `best`，用户只能二选一：接受这一个近似，或整餐重生成。
- **修复**：
  - 后端新增只读接口 `/dish/replace/options`：不落库，返回前 3 个不同替代菜及是否近似；`approximate_required` 的错误 data 也附带 `options`。
  - Agent 新增 `preview_replace_dish` 工具和 `local_edits.preview_replace()`；用户只说「换掉X」、没说换成什么时，先预览 2~3 个方向，不再自动挑一个。
  - 用户选定后把方向存入 `_pending_replace_options`，下一轮直接按所选方向调用 `replace_dish`；用户说「都行/你定」时取第一个。
- **状态**：已修（2026-12-04）。
- **验证**：本地全栈实测「换一道菜 → 白米饭」→ Agent 列出「杂粮饭、山药米饭、二米饭」；回「杂粮饭」→ 午餐白米饭换成杂粮饭，早/晚餐不变。直接说「换掉午餐的X」也会先出选项。Agent 177 条、后端 113 条单测全过。

## BUG-091 · 午/晚同餐可组合两道汤（含「两道汤当一餐」）

- **现象**：配餐枚举能产出「米饭 + 番茄鳕鱼汤 + 紫菜蛋花汤」这类双汤组合，甚至「番茄鳕鱼汤 + 鲜蘑青菜汤」两道汤直接当一餐，没有主食或实菜。
- **层面**：规则引擎正餐组合（[meal_templates.py](github仓库/backend/app/services/rule_engine/meal_templates.py) `template_for`）。
- **根因**：`proteins` 桶与 `veg_soups` 桶都包含带「汤羹」角色的菜（如冬瓜排骨玉米汤、紫菜蛋花汤），两条 3 菜路径与「蛋白 + 蔬菜/汤」2 菜路径交叉后自然产生两道汤；`template_for` 只查重复菜和道数，未限制汤羹数量，`quality.structure_penalty` 对第二道汤只有 0.14 软惩罚，压不住。
- **修复**：`template_for` 对午/晚新增「同餐汤羹 ≤ 1」硬规则，生成枚举、单菜替换、微量回溯共用同一口径；早餐的汤羹另由 BUG-096 的规则直接排除。
- **状态**：已修（2026-12-04）。
- **验证**：新增 `test_lunch_dinner_single_soup`；全目录枚举午/晚组合各从 92,277 降到 88,905（各移除 3,372 个双汤组合）；4 组画像 × 2 天真实生成 72 个候选，双汤 0 个，且每个餐位仍有 ≥2 个候选；后端 116 条单测全过。

## BUG-092 · （非缺陷，已回退）单菜替换把水果/牛奶/甜碗换进午/晚正餐

- **原判断**：午餐「杂粮饭 + 西兰花鸡胸肉快炒 + 清炒莲藕」，用户指定「换成苹果/牛奶」时，后端接受并把午餐变成「杂粮饭 + 苹果/纯牛奶 + 清炒莲藕」，与生成枚举排除加餐类食材的口径不一致，曾按缺陷处理并加了硬拦截。
- **复核结论**：不是缺陷，已回退硬拦截（2026-12-04）。用户**明确点名**要换的水果/牛奶属于个人偏好，按项目约束分级是软约束（尽量避、可提示），不是过敏/疾病级安全硬排除；正餐营养结构由 `evaluate_portions` 的宏量校验 + 近似结果需用户确认兜底，不会静默变差。**默认生成**仍由 `iter_template_combos` 的 savory 桶排除加餐类食材，不受影响。
- **保留改动**：把 savory 判定抽成 `savory_meal_dish()`，供生成枚举复用并补单测 `test_savory_meal_dish`；不参与单菜替换过滤。
- **待定**：若产品希望「换成酸奶」时优先匹配原味酸奶而不是酸奶燕麦片（甜碗），属于替换检索排序/追问体验，记入改进项另行评估。

## BUG-094 · 午/晚同餐可组合两道主食（双碳水）

- **现象**：配餐枚举会产出「山药米饭 + 番茄鸡蛋面」「白米饭 + 糙米鹰嘴豆拌饭」这类双主食组合；单菜替换虽已有硬拦截，但默认生成没有。
- **层面**：规则引擎正餐组合（[meal_templates.py](github仓库/backend/app/services/rule_engine/meal_templates.py) `template_for`）。
- **根因**：2 菜路径 `pure_staples × staple_mains` 会把纯主食与自带主食的复合菜（面条、疙瘩汤、拌饭）配在一起；原来只有 `structure_penalty` 的 0.38 软惩罚和结构分层，没有硬规则，与 `ea7b841` 提交说明「单餐主食上限 1 道」不一致。
- **修复**：`template_for` 对午/晚新增「同餐主食 ≤ 1」硬规则，生成、替换、回溯统一口径；`/dish/replace` 原有的双主食硬拦截保留为第二道防线。
- **状态**：已修（2026-12-04）。
- **验证**：新增 `test_lunch_dinner_single_staple`；全目录枚举午/晚各从 88,905 降到 88,825（各移除 80 个双主食组合）；4 组画像 × 2 天真实生成 72 个候选无双主食、每餐 ≥2 候选；库内 6,212 个已存候选无双主食；后端 117 条单测全过。

## BUG-095 · 模型漏写 `</small>` 时免责小字吞掉后续正文

- **现象**：Agent 正文写 `<small>免责说明` 但漏了收尾标签时，后续同级正文被一并收进 `<small>`，整段回答渲染成灰色免责小字。
- **层面**：前端 Markdown 渲染（[markdown.js](github仓库/frontend/src/utils/markdown.js)）。
- **根因**：`md_small` 是 inline 级规则，每个段落的 inline token 内未闭合的 open 不带 close；渲染成 HTML 后浏览器把后续节点并入 `<small>`，渲染层未做开闭配平。
- **修复**：新增 core 规则 `md_small_balance`，在 inline 解析后统计每个 inline 内 `md_small_open`/`md_small_close` 的深度，对未闭合的 open 在本段末尾补 `md_small_close`；跨段落不补、代码块内的字面文本不处理，孤立 `</small>` 仍按文本转义。
- **状态**：已修（2026-12-04，PR #42 / 7d0298c）。
- **验证**：`test-markdown.mjs` 从 7 条扩到 10 条（未闭合自动补齐、跨段落不污染、代码块不补标签），`npm run test:markdown` 10/10 通过；`npm run build` 无报错。

## BUG-096 · 早餐枚举含汤羹组合（小米粥 + 菠菜鸡蛋汤）

- **现象**：早餐组合枚举包含 3,987 个带「汤羹」的组合，如「小米粥 + 菠菜鸡蛋汤」「白馒头 + 紫菜蛋花汤」。候选阶段会被 `breakfast_shape` 硬拒，不会进餐卡，但 `template_for` 认为合法（旧测试也如此约定），造成枚举浪费和两套口径。
- **层面**：规则引擎早餐组合（[meal_templates.py](github仓库/backend/app/services/rule_engine/meal_templates.py) `template_for`）。
- **根因**：早餐的 `bf_proteins` 桶包含带汤羹角色的菜（菠菜鸡蛋汤、紫菜蛋花汤等），`template_for` 只做早餐去重和道数限制，没有排除汤羹；汤羹的一致性检查只在 `breakfast_shape` 里。
- **修复**：`template_for` 对早餐新增「不含汤羹」硬规则（加餐不受影响），与枚举、替换、回溯共用；`breakfast_shape` 的汤羹检查保留为第二道防线；更新原「小米粥 + 菠菜鸡蛋汤」合法用例。
- **状态**：已修（2026-12-04）。
- **验证**：新增 `test_breakfast_no_soup`；早餐枚举从 18,354 降到 14,367（移除 3,987 个带汤组合，含汤 0）；真实生成 72 个候选与库内 6,212 个已存候选均无早餐汤羹；后端 117 条单测全过。

## BUG-097 · 自动建档重复追问已有信息 / 疾病与过敏未落档

- **现象**：首条消息已给出年龄、身高体重、久坐、减脂、高血压/高血脂/痛风史、海鲜与大豆过敏，Agent 回复「其它信息我已记下」；用户说「现在建档」后，又把性别、年龄、身高、体重、健康目标 5 项全问一遍；最终建档只写入补录短句里的 5 项，疾病与过敏为空。
- **层面**：Agent 意图路由与建档（[agent.py](github仓库/agent/agent.py) `classify` / `_run` / `profile_build`）。
- **根因**：① 首条消息命中正则 `plan_day`，绕过 LLM 分类，身体指标从未结构化抽取；② 建档字段只从当前单条消息取，不读历史、无草稿态；③ 无档案的配餐路径没有写档案工具，LLM 的「已记下」只是文本，背后无存储；④ `conditions` 提示词未给库内 id 映射，写错会被后端 422 后静默吞掉；⑤ 后端 `PUT /api/profile` 是整行覆盖，部分补录会清空已有过敏/疾病。
- **修复**：新增会话级档案草稿 `_profile_draft`，每轮从「最近历史 + 当前消息」抽取增量并与草稿合并（LLM 抽取 + 正则兜底）；疾病名统一映射为 `hypertension/diabetes/hyperlipidemia/gout`；建档只追问草稿里真正缺的项；写档改为与已有档案合并后再 upsert；无档案的配餐请求记入 `_pending_plan`，建档后原样重放；追问文案由代码生成，不再让 LLM 声称「已记下」。追问轮不再整段吞掉用户附带的问题：先用检索资料回答油盐/疾病/过敏等非阻塞问题（每餐热量明确说明需档案补齐后再算），缺项追问由确定性 suffix 补在末尾；同一缺项重复追问时不再复述「已记下」清单。另给这类叙事单独放宽首 token 预算至 20s，避免被默认 6s 判定超时后退回模板。
- **状态**：已修（2026-12-04）。
- **验证**：新增 `agent/test_profile_merge.py` 12 条（多轮只问性别、疾病/过敏落档、合并写档不覆盖、疑问句不误判、建档后重放原始配餐请求、重复追问不复读、追问轮把用户原问题喂给模型）；Agent 全目录 189 条单测全过；真实三段对话复验：首轮回答油盐/疾病/过敏并只追问性别，第二轮短句提醒不再复读，补性别后生成方案并落档。
