# 法律援助生僻语种备班

柳津公共法律援助中心的两个接待站和三人口译协调组的纯后端工作流。调度员按语种和站点统计实际口译请求。按历史原始计数排班时，刚出现的组合被写成零需求，只有一笔的组合容易被忽略，同一语种在两个站的现场支持也不能相互代替。发布按语种和站点的平滑频数编码、未见组合的总概率质量及带容量限制的临时候补队列。

## 本机启动

```bash
cp .env.example .env
python3 -c 'import pathlib,secrets; p=pathlib.Path(".env"); s=p.read_text(); p.write_text(s.replace("replace-with-a-random-string-of-32-or-more-characters",secrets.token_hex(32))); p.chmod(0o600)'
docker compose up -d --build --wait
curl --fail http://127.0.0.1:18290/healthz
curl --fail http://127.0.0.1:18290/api/workflow
```

直接访问 API 使用端口 19290，通过网关使用 18290，PostgreSQL 映射至 17790。所有对外端口绑定到回环地址。`/openapi.json` 提供请求与响应结构。Redis、PostgreSQL、API、后台作业和 Nginx 网关各自带健康检查。

首次启动会按 `SEED_DEMO=true` 准备 `interpreter-roster-w18.json` 的合成观测及三种角色。可在容器里执行 `docker compose exec -T backend python -m scripts.seed_demo` 重跑装载。密码 `Local-interpreter-2026!` 仅供本地演示。非演示部署应设置独立的 `JWT_SECRET` 和 `POSTGRES_PASSWORD`，禁用 `SEED_DEMO`，并按部署环境配置 TLS。手工清理使用 `docker compose down`。只有明确要清除本地数据时才加 `-v`。

| 用户 | 角色权限 |
|---|---|
| analyst | 导入观测、登记语种更名、提交计算、领取联络单、浏览并下载已发布产物 |
| reviewer | 审核门槛、记录最终结论、确认更名后的联络单去向、读取审计、下载已发布产物 |
| reader | 查看观测、更名记录、联络单、运行摘要和已发布产物 |

## 按班次交接

1. 分析员在 08:30 从 `POST /api/auth/login` 获得令牌。
2. 值班员通过 `GET /api/interpreter-dispatch-cases` 定位 `interpreter-roster-w18.json`。自有批次通过 `POST /api/interpreter-dispatch-cases` 以名称和 JSON 行导入。
3. 通过 `POST /api/runs` 提交 `dataset_id` 及可选 `parameters`。重复请求复用 `Idempotency-Key`。
4. 运行从 `queued` 进入 `running`，最终保存 `succeeded` 或 `failed`。使用 `GET /api/runs/{id}` 获取结果。该结果的 `handoff.review_ids` 列出待复核项。
5. 审核员检查 Good–Turing 平滑频数编码 指标 `unseen_share_error`。门槛为 ≤ 0.12，低质量输出只能拒绝。
6. 审核员向 `PUT /api/runs/{id}/review` 写入 `approve` 或 `reject` 及说明。
7. 下游从 `GET /api/runs/{id}/release` 取带输入 SHA-256 的发布清单，并从同前缀的 `release.csv` 获取观测级或特征级交付。
8. 晚到的语种更名通过 `POST /api/language-renames` 补录，见下节。补录后旧表停止领单。

登录请求样例

```bash
curl --fail http://127.0.0.1:18290/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"analyst","password":"Local-interpreter-2026!"}'
```

后续请求需提供 `Authorization: Bearer <access_token>`。读接口使用 `limit`、`offset` 分页。数据名称在同一工程内唯一，重复上传相同内容返回同一批次 ID。

## 晚到语种更名

两个接待站会晚到语种更名记录。`POST /api/language-renames` 写入 `office`、`old_language`、`new_language` 与 `effective_week`（1–52）。同一站、同一旧写法只登记一次；重复提交同一内容返回原记录，改投别的正名返回 `409 rename_conflict`。

- **归正范围**：从 `effective_week` 当周起，同站以旧写法登记的观测归入正名；早于生效周的观测保留旧写法，留出边界因此仍能看到更名前的历史。别的站点的同名词不受影响。
- **重算**：重算把归正后的观测送入原有的 Good–Turing 平滑与留出未见率计算，`smoothed_probability`、`frequency_band` 与 `unseen_share_error` 随并名变化。每次运行在入账时一次性读取当时的更名表（`rename_seq` 与报告中的 `renames`），之后补录不会改动已发布的数值。
- **入账先后**：更名、重算入队与领单共用一条递增账本，并在账本锁下写入。并发时以先写入账本者为准：先入账的领单按其当时的更名表出单，后补录的更名只影响之后入账的重算与领单；先补录的更名会被之后的重算携带。
- **旧表停止领单**：补录后旧表的 `GET` 预览与新的领单都返回 `409 superseded_by_backfill`。只能用已入账到最新更名、且按原门槛 `unseen_share_error ≤ 0.12` 获批的最新重算换发。
- **已领联络单**：用 `GET /api/handoff-slips/{id}` 按原单号回读，分数固定为出单当时的值，不随补录改变。`POST /api/handoff-slips/{office}/{language}/close` 由审核员在站里确认后写入去向说明。
- **两张在办旧单并成同站同语种**：若一张在办的旧单因更名归入另一张在办旧单的组合，该组合进入 `held_combinations`，等到站里确认两单去向后才恢复发单；其他组合照新版照常发。确认后该组合的旧单关闭，后续领单不再搁置。

## 容量约束交接

审批通过且未被更名超越后，`POST /api/runs/{id}/release/interpreter-label-checks` 以 JSON `{"capacity": 5}` 领取本班次联络单；`GET` 同路径只预览、不占用单号。容量接受 0–500 的整数。容量为 0 时交接项为空，同时保留本批的需求摘要。下游可用返回的输入 SHA-256 定位源批次。

调度员核对每个站点的冷门语种。capacity 的单位是本周可完成的口译备班联络次数。一个名额对应一组站点和语种，先安排最近几周已经出现且训练历史里从未出现的组合，再按最近请求量和历史平滑概率排序。返回分站点的已安排次数、剩余名额及候补编号。

按工作周切出最后几周，对训练段的类别频次按“出现 r 次的类别有多少个”计数。依照 Gale 与 Sampson 的 Simple Good–Turing 方法在线性对数空间拟合频数曲线，从经验频数切换到平滑频数后完成归一化。未见类型的总概率质量为单次类型数除以训练请求数。它保留在诊断中；留出段首次出现的具体类型编码为 0，并标记 unseen。发布门槛比较保留质量与留出实际未见占比的绝对差。

用 150 条训练请求和 30 条晚近请求核对概率质量守恒及未见名单。训练不足三个工作周或频数只占两类时拒绝计算。测试 0 和 1 次联络预算，确认最先安排的是同站连出两次的未见组合。

## 观测与算法

每行均需提供批次内唯一的 `id`。范围、参数默认值和错误由 `/api/workflow` 与 API 共同约束。

| 字段 | 输入范围 |
|---|---|
| `language` | 类别字符串 |
| `office` | 类别字符串 |
| `work_week` | 1–52 |
| `notice_hours` | 0–240 |

调优字段为 `holdout_weeks`。可查阅 `backend/src/domain/algorithm.py` 中的拟合、指标和导出字段。`fixture.py` 固定模拟数据随机种子，作业保存输入哈希及算法参数。演示数据用于验证代码和交接流程，门槛为该模拟团队的验收设置。

## 源码

- `backend/src/domain/` 定义观测、算法、复核门槛、更名归正和样本。`ledger.py` 负责生效周归正、正名链和“重算是否已带上最新更名”的判定，`handoff.py` 负责排序、在办单去重与并单搁置。
- `backend/src/routes/`、`schemas/`、`services/`、`models/` 分别处理 HTTP、数据结构、业务和查询。
- `backend/src/worker.py` 执行后台任务。PostgreSQL 保存队列和领取租约，Redis 加速唤醒并执行请求配额。
- `backend/migrations/` 保存数据库约束；`002_language_renames.sql` 增加更名账本、运行快照列与联络单表。角色、作业状态及审核枚举同时见 `backend/src/enums.py`。

本地开发可在宿主机运行 Python 3.11。安装 `backend/requirements.txt` 并设置 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET` 后，在 `backend/` 执行 `uvicorn src.app:app` 及 `python -m src.worker`。也可以直接通过 Compose 验证完整工作流。测试用 `python -m pytest tests`（需要可创建的 PostgreSQL 与 Redis）。

License: MIT
