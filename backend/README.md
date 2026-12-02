# 膳食搭配智能体系统 · 后端（FastAPI）

## 环境

- Python 3.13+（开发机 3.13.16）
- PostgreSQL 18（本地开发：Docker 容器 `diet-agent-pg`，库 `diet_agent`，端口 5432）
- 应用连接账号：`diet_app`（口令见 `.env`，不写入代码；由 `scripts/grant_diet_app.sql` 创建授权；应用**不**使用超级用户）

## 快速启动

```powershell
# 1. 创建虚拟环境并安装依赖（国内镜像）
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt -i https://mirrors.cloud.tencent.com/pypi/simple/

# 2. 启动
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 3. 验证
#   浏览器或 curl 访问 http://127.0.0.1:8000/api/health
#   OpenAPI 文档：http://127.0.0.1:8000/docs
```

## 项目结构

```
backend/
├── app/
│   ├── main.py          # 应用入口、路由注册、全局异常处理
│   ├── config.py        # .env 配置
│   ├── db.py            # SQLAlchemy 引擎与会话
│   ├── core/
│   │   ├── errors.py    # 业务错误码（契约 §2.5）
│   │   ├── response.py  # 统一响应结构（契约 §2.3）
│   │   └── security.py  # JWT 鉴权（契约 §2.2）
│   ├── routers/         # 路由（health 示例）
│   ├── schemas/         # Pydantic 请求/响应模型
│   ├── models/          # ORM 模型（业务表）
│   └── services/        # 业务逻辑（确定性计算、工具封装）
├── scripts/
│   └── grant_diet_app.sql
├── .env / .env.example
└── requirements.txt
```

## 约定（对应接口契约）

- 路由统一 `/api` 前缀，省略 `/api/` 在契约中的写法（契约 §2.1）
- 响应统一 `{code, message, data}`，`code=0` 成功（契约 §2.3）
- 错误码与状态码映射见契约 §2.4 / §2.5
- 鉴权：`Authorization: Bearer <token>`（契约 §2.2）；注册/登录见 `routers/auth.py`，密码哈希见 `core/password.py`；`user_id` 由 token 注入

## 已实现接口（v1.2，2026-11-14）

| 接口 | 路由 | 说明 |
|---|---|---|
| 健康检查 | GET /api/health | 服务与数据库状态 |
| 账号 | POST /api/auth/register · POST /api/auth/login · POST /api/auth/guest · GET /api/auth/me · POST /api/auth/logout | 真实账号体系（用户名/密码 scrypt）；游客创建临时访客身份（无密码） |
| API-01/02 | PUT /api/profile · GET /api/profile | 档案 v1.2 十一项可写；`target_calories` 由后端按 BMR×1.4 计算落库；`POST /api/profile` 为兼容别名 |
| API-04 | GET /api/meal-plan/{plan_id} | 方案详情（slots → candidates → dishes 四级出参） |
| API-05 | GET /api/meal-plan/list?page=&page_size= | 方案列表摘要分页 |
| API-21 | GET /api/meal-plan/current | 当前规划面板 |
| API-22 | POST /api/meal-plan/week/generate | 用户自定范围生成，落库 `status=candidates` |
| API-23 | POST /api/meal-plan/candidate/swap | 换候选，写 `app.plan_adjustment` 留痕并返回 `macro_delta` |
| API-24 | POST /api/meal-plan/week/fix | 固定方案，触发器补 `fixed_at` 并同步 `shopping_list` |
| API-25 | POST /api/nutrition/analysis | 7 关键微量跨日平衡，日均口径（`summary.basis=daily_average`），缺值返 null 不判达标 |
| API-26 | GET /api/nutrition/report | 膳食报告面板只读 |
| API-27 | GET /api/shopping-list | 食材清单，按 `core.ingredient.category` 分组 |
| API-09 | POST /api/calc/nutrition | 营养核算：菜式（份量+油盐估算）/ 食材（生重×可食部）双口径 |
| API-11 | GET /api/ingredients/search?q=&limit= | 食材搜索，含 `purine_level / sfa_g / iodine_ug / data_quality / source_note` |
| API-12 | GET /api/dishes/search?q=&exclude_allergies= | 菜式搜索，过敏原三态判定（decision / reason） |
| API-14 | POST /api/agent/chat（SSE） | 五事件 message / artifact / clarify / error / done（契约 §2.7 无 `session`）；已代理 Agent 服务（`AGENT_BASE_URL`，默认 `http://127.0.0.1:8001`），Agent 不可用时降级为 clarify / 文本兜底 |
| API-15 | POST /api/agent/rag-query | 知识检索：pgvector 向量 + 关键词 RRF 混合检索 + IMP-089 结果侧相关性门槛 + IMP-088 食材每 100g 成分召回；`method` 如实反映实际路径（`hybrid_rrf` / `rrf_text_only` / `keyword_fallback` / `reference_only` / `food_only` / `food_reference_only` / `no_hit` / `func_missing`） |
| API-16 | POST /api/agent/reverse-nutrition | 反向营养，附就医提示（`symptom_nutrient_map` 待数据岗补表） |
| API-17/18/19 | GET /api/condition-rules/catalog · /production · POST /evaluate | 疾病规则目录（含审核状态）/ 正式规则 / 生产评估 |
| 病种字典 | GET /api/conditions · /api/conditions/catalog | 档案三态选择 `condition_id` 的取值域，读 `core.health_condition`（与 `/condition-rules/catalog` 的规则目录不同）；数据由 `database/18_病种字典补齐_v1.2r1.sql` 补齐，当前 4 条：hypertension / diabetes / hyperlipidemia / gout |

> 鉴权：除 `/api/health` 外统一 `Authorization: Bearer <JWT>`，`user_id` 由 token 注入，不再走查询参数。
> 能量口径：v1.2 删 `activity_level`，统一 `BMR(Mifflin-St Jeor) × 1.4`，**不做热量缺口/盈余**，健康目标只改结构比例。依据 2026-11-14 项目组裁决（按契约 §0.2）；SRS FR-09/10 的四档活动系数与减脂 −500 为旧口径，不再适用，缺口/盈余留待后期改进。
> 实现落点：`rule_engine/targets.py` 的 `bmr × goal_structure_map.activity_factor`（库内五条目标均为 1.4）、`profile.py` 的 `target_calories`、`mealplan` 直接取引擎 `targets.energy_kcal`——三处同源同值，接口层不再自算热量。
> 营养口径：多日方案一律折日均后与每日参考量比较；任一餐位缺值的指标返 null，不判「不足/达标」。

## RAG（API-15）现状

向量侧参数已按 Agent 岗 `11.14/embedding-contract.md`（2026-11-14 定稿）**定死，不再改**：

| 项 | 值 |
|---|---|
| 模型 / 维度 | `BAAI/bge-m3` / **1024**（改维度须重建 HNSW 索引） |
| 端点 | 默认 SiliconFlow `https://api.siliconflow.cn/v1`（OpenAI 兼容，需 `EMBEDDING_API_KEY`）；备选 Ollama 本地 `http://127.0.0.1:11434` |
| 检索函数 | `knowledge.search_documents(p_query, p_query_embedding, p_limit=5, p_min_similarity=0.5, p_rrf_k=60)` |
| RRF | `k=60`；关键词 : 向量 = 1 : 1；每路池 20；融合后取 `top_k=5` |

**数据库已就绪**：`pgvector 0.8.7` + `knowledge_doc.embedding vector(1024)` + HNSW 索引 + 检索函数均已落地（14 脚本已跑，验收自检 7 项全绿）。
`postgres:18` 官方镜像装扩展不必换镜像，容器内 `apt-get install -y postgresql-18-pgvector` 即可；**注意该包会连带把 PostgreSQL 18.6 升到 18.7，装完必须 `docker restart` 容器**，否则报 `plpgsql.so: undefined symbol: heap_datum_update_type`。

**接口已接入**：`POST /api/agent/rag-query` 调用上述函数，并在返回前过 IMP-089 结果侧门槛。`method` 八态：

| method | 含义 | items |
|---|---|---|
| `hybrid_rrf` | 有查询向量，双路融合且有条目通过门槛 | 非空 |
| `rrf_text_only` | 查询向量缺失/无 key，文本路有字面命中 | 非空 |
| `keyword_fallback` | 混合检索无合格行，进程内关键词兜底有通过门槛的条目 | 非空 |
| `reference_only` | 文档路为空，但命中 `core.nutrient_reference` 参考值/提示 | 非空（reference/notice） |
| `food_only` | 文档路为空，仅命中 `core.ingredient` 食材成分 | 非空（food） |
| `food_reference_only` | 文档路为空，同时命中食材成分与营养素参考值 | 非空（food/reference/notice） |
| `no_hit` | 门槛后没有可靠结果 | **必为空** |
| `func_missing` | `search_documents` 不可用（未部署/权限/维度不符），走关键词兜底 | 可空 |

**结果侧双门槛（IMP-089）**：

- 关键词兜底：`_score_terms` 至少 `RAG_KEYWORD_MIN_SCORE=0.20`，且文档要有字面支持（标题/正文/aliases 命中查询实词，或文档 alias 出现在 query 里）。
- 向量路：仅向量命中的条目必须有字面支持，或 `vector_similarity >= RAG_STRONG_SIM=0.68`；否则丢弃。
- 全被拒后回落关键词兜底；兜底也为空才返回 `no_hit` + `items=[]`。
- `diag` 带 `gate`（阈值快照）与 `rejected`（被拒条数）。`RAG_GATE_ENABLED=0` 可回滚。
- 实测（2026-12-02）：域内 33/33 命中（含 IMP-090 口语别名回归），域外 8/8 返回空；原 24 条 `eval_recall` recall@5 仍 100%。运行 `python tests/eval_coverage.py` 复测。
- 注：`food_only` / `food_reference_only` 走 IMP-088 的食材名匹配，不经过上面的文档门槛。食材路已加非饮食上下文（手机/电脑/价格/购买等）与「成分/数量线索」保护：没有线索时只认整串食材名（如只打「苹果」），「苹果手机值得买吗」「苹果多少钱」不会命中食材成分。

**灌库已完成**：43 条文档已全部写入 `BAAI/bge-m3` 1024 维向量（`backlog=0`，`vector_dims=1024` 全 43），`method` 已为 `hybrid_rrf`。
实测对比（同一接口 `POST /agent/rag-query`；「无 key」列是 IMP-089 之前的旧记录，仅作历史对照——当前无论有无 key 都会过相关性门槛，`no_hit` 不再带回噪声）：

| 查询 | 无 key（查询向量缺失） | 有 key + 已灌库 |
|---|---|---|
| `钠` | `rrf_text_only`，3 条（字面命中） | `hybrid_rrf`，3 条，钠 0.032787（双路各排第 1，RRF 分加和） |
| `血液里钠太多会怎样` | `no_hit`，回落 5 条关键词兜底噪声（整句 `ILIKE` 匹配不到，非 0 条） | `hybrid_rrf`，5 条，钠排第一（向量相似度 0.7021） |
| `蛋白质` | `rrf_text_only`，3 条（字面命中） | `hybrid_rrf`，3 条 |

> 关键：IMP-089 后 `no_hit` 不再带噪声，`items` 必为空；判断「检索有没有生效」看 `method` 与 `diag.with_emb`，判断「有没有被门槛拒绝」看 `diag.rejected`。

长句类查询是向量路的主要收益：文本路要求整串子串命中，自然语言问句基本匹配不到。

**数据边界**：知识库现有 43 条（营养素知识 + 病种 + 知识主题，经 19 号扩充），仍不含完整的疾病饮食、食物嘌呤、烹饪方法等主题，故此类自然语言长句检索可能命中不足或回落，属内容覆盖问题而非检索缺陷。

## 数据库恢复（一次性）

交付包 `数据库交付包/` 恢复方式见 `00_数据库交付说明.md`（本机已通过 Docker 完成：
`DATABASE DELIVERY ACCEPTED`）。

## 联调上手（给测试岗）

**1. 起库**：`deploy/` 一键起库（自动还原 01 + 12 整改 + 18 病种 + 14 RAG + 03 权限），
流程见 `deploy/数据库验收执行说明.md`。容器名 `diet-agent-db`，端口 `5432`。

**2. 起后端**（cwd = `backend/`，`.env` 里的 `DATABASE_URL` 需指向该库）

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000   # 仅本机
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000     # 同网段其他机器/手机访问
```

`--host 0.0.0.0` 只是监听所有网卡，**端口还要放行**才能从外部访问：

```powershell
# Windows（管理员 PowerShell）
netsh advfirewall firewall add rule name="diet-api-8000" dir=in action=allow protocol=TCP localport=8000
# Linux
sudo ufw allow 8000/tcp
```

用 `http://<本机局域网 IP>:8000/api/health` 验证通不通；打不开先查防火墙，不是接口问题。

**网络可达前提**：`--host 0.0.0.0` 只解决「监听全部网卡」，外部能不能连还取决于两件事——
① 防火墙放行（上面那条命令**需管理员权限**，普通权限执行会报 `拒绝访问`）；
② 对方网络能路由到本机。实测本机当前在手机热点（`10.218.159.129`，Public 档），
不同网络的同学连不上。按下面任选一种：与本机同一 Wi-Fi / 热点；或做内网穿透（cpolar / ngrok）；
或由有环境的一方执行用例、测试岗复核执行日志与样例。

**3. 起 Agent 服务**（`agent/`，默认 8001）：`/agent/chat` 会代理到这里（`AGENT_BASE_URL`）
Agent 不可达时后端降级为文本兜底 + `done`，不会 5xx。

**4. 数据库只读账号**（测试岗核对数据用，不能写）

```powershell
docker cp scripts/grant_readonly.sql diet-agent-db:/tmp/grant_readonly.sql
docker exec diet-agent-db psql -U diet_app -d diet_agent -f /tmp/grant_readonly.sql
```

账号 `diet_ro` / `diet_ro_readonly`，仅 `SELECT` on `app` / `core` / `knowledge`：

```
postgresql://diet_ro:diet_ro_readonly@localhost:5432/diet_agent
```

自检：`docker exec -e PGPASSWORD=diet_ro_readonly diet-agent-db psql -U diet_ro -h 127.0.0.1 -d diet_agent -c "SELECT count(*) FROM core.dish;"` → 60；
任何 `INSERT` 应返回 `permission denied for table ...`。

> 注意：`docker compose down -v` 会删数据卷，`diet_ro` 角色随库一起消失，重置后需重跑本脚本。

**5. 机器可读契约与真实样例**

| 文件 | 内容 |
|---|---|
| `openapi.json` | 导出时间 2026-11-15，22 条路径（已不含下线的 `/api/users/{user_id}/profile`） |
| `samples/api-25_nutrition_analysis_sample.json` | API-25 真实响应（3 天方案，含 `daily_trend` / `achievement`） |
| `samples/api-14_agent_chat_sample.sse.txt` | API-14 原始 SSE 帧（4 帧：`message`×2 + `artifact` + `done`，无 `session`） |

在线交互文档：服务起来后访问 `http://127.0.0.1:8000/docs`。

**6. 当前限制（联调前先知道）**

- Agent 侧 `blocks.py` 仍按 v1 草案输出 `nutrition / sources / medical_hint` 等已删 type，后端会丢弃并记 warning；
  `meal_card` 的 `meal_slot_id / candidate_id / macro_estimate` 需 Agent 岗按输出契约改造并真实落库后才成立。
- `/agent/chat` 的 `artifact` 只转四类：`meal_card / shopping_list / current_plan / nutrition_report`。
- 档案缺失时后端先发 `clarify`，不会把空档案丢给 Agent。
