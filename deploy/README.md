# deploy/

部署与运维配置。

## 文件

- `docker-compose.yml`：db / backend / agent / frontend 四服务；带 healthcheck 与资源上限。
- `nginx.conf`：前端静态托管 + `/api` 反代（SSE 不缓冲）+ 安全响应头。
- `.env.example`：复制为 `.env` 后填写密钥。
- `backup-db.sh`：每日 `pg_dump` 备份，默认 `/opt/diet-agent-backups`（服务器实际用 `/home/ubuntu/diet-backups`），保留 14 天。
- `restore-drill.sh`：把备份恢复进临时库做演练，不影响生产。
- `check-env.sh`：检查 `deploy/.env` 必填键；本地有 `backend/.env`/`agent/.env` 时对比相关键（不打印值）。
- `check-schema.sh`：检查关键表/列/向量 backlog；缺表/列时非零退出。
- `migrate.sh`：迁移清单检查/应用（`database/migrations.manifest`）；`--check` 待执行则退出 1，`--apply` 先备份再应用并登记。
- `healthcheck.sh`：检查源目录、compose、git HEAD、容器健康、API、前端、SSH 443/22、schema、备份新鲜度、磁盘；适合 cron。
- `update.sh`：一键更新（环境检查 → git pull → 构建 → 启动 → 打 SHA tag → 健康/schema 检查）。
- `rollback.sh <sha>`：把 backend/agent/frontend 回滚到已构建的某个 commit tag（数据库 schema 不回滚）。
- `recover.sh`：源码目录丢失/损坏时，从裸仓库重建（保留 `.env`/backups）；建议另存一份到仓库外。

运行期文件 `.env`、`backups/`、`.deployed-sha` 已在 `deploy/.gitignore` 中忽略。

## 数据库迁移

- `database/migrations.manifest`：迁移清单（`migration_id|sql_file|check_sql|description`）。
- `bash deploy/migrate.sh --check`：检查；有待执行退出 1。
- `bash deploy/migrate.sh --apply`：先备份，再按清单应用 SQL 并登记到 `audit.schema_migration`。
- `bash deploy/migrate.sh --register`：把「已应用但未登记」的迁移补登记（不执行 SQL）。
- `update.sh` 在构建前执行 `--check`，有待执行会中止；`check-schema.sh` / `healthcheck.sh` 也会检查。
- 新增 schema 变更：SQL 放 `database/`，在 manifest 加一行，然后 `--apply`。

## 日常更新

```bash
cd /home/ubuntu/diet-agent-git
bash deploy/update.sh
```

`update.sh` 会：

1. `check-env.sh` 校验密钥；
2. `git pull --ff-only`；
3. `migrate.sh --check`，有待执行迁移则中止（先 `migrate.sh --apply`）；
4. `docker compose build` + `up -d`；
5. 给 backend/agent/frontend 打 `<git sha>` tag，并写 `deploy/.deployed-sha`；
6. 等 `/api/health` 变 `ok`，再跑 `check-schema.sh`。

## 健康检查（cron）

```cron
*/15 * * * * /usr/bin/bash /home/ubuntu/diet-agent-git/deploy/healthcheck.sh >> /home/ubuntu/diet-health.log 2>&1
```

检查项：源目录、compose、git HEAD、容器、API、前端、SSH 443/22、可选 `HTTPS_URL`、schema、备份、磁盘。
- 失败时推送失败项；**失败告警默认最多每小时一次**（`FAIL_ALERT_INTERVAL_SECONDS`，默认 3600 秒；未到间隔只写日志）。
- **从失败恢复到正常时推送一次「已恢复」**（状态文件 `/home/ubuntu/diet-health-state`）；恢复后再次失败会立即告警（时间戳清空）。

失败告警（可选，`ALERT_FORMAT` 支持 `wecom` / `dingtalk` / `feishu` / `slack` / `generic`）：

```bash
ALERT_WEBHOOK='https://qyapi.weixin.qq.com/...' ALERT_FORMAT=wecom bash deploy/healthcheck.sh
ALERT_WEBHOOK='https://open.feishu.cn/...' ALERT_FORMAT=feishu bash deploy/healthcheck.sh
ALERT_WEBHOOK='https://hooks.slack.com/...' ALERT_FORMAT=slack bash deploy/healthcheck.sh
```

cron 里直接带环境变量：

```cron
*/15 * * * * ALERT_WEBHOOK='https://...' ALERT_FORMAT=wecom /usr/bin/bash /home/ubuntu/diet-agent-git/deploy/healthcheck.sh >> /home/ubuntu/diet-health.log 2>&1
```

## SSH 加固

- 管理端口：**443**（22 保留备用）；仅密钥登录。
- 禁用密码登录：`/etc/ssh/sshd_config.d/99-hardening.conf`（`PasswordAuthentication no`、`KbdInteractiveAuthentication no`）。
- fail2ban：`[sshd] port=22,443`，5 次失败封 1 小时。
- 云安全组：443 来源尽量限制到管理 IP；若 IP 会变，至少保证「仅密钥 + fail2ban」。
- **未来 HTTPS 用 443 时**，把 SSH 换到其他端口（如 2222）并放行安全组，再上 Caddy/Cloudflare。

## 回滚

```bash
cd /home/ubuntu/diet-agent-git
bash deploy/rollback.sh <commit-sha>
```

只回滚代码镜像，不回滚数据库 schema；若新版本改过表结构，请用备份恢复或手动回退。

## 备份与恢复演练

```bash
cd deploy

# 手动备份一次
BACKUP_DIR=/home/ubuntu/diet-backups bash backup-db.sh

# 恢复演练：恢复进临时库、校验表数量、自动删除
bash restore-drill.sh /home/ubuntu/diet-backups/diet_agent_YYYYmmdd-HHMMSS.dump
```

cron（每天 03:00）：

```cron
0 3 * * * cd /home/ubuntu/diet-agent-git/deploy && BACKUP_DIR=/home/ubuntu/diet-backups bash backup-db.sh >> /home/ubuntu/diet-backup.log 2>&1
```

`BACKUP_DIR`、`KEEP_DAYS` 可用环境变量覆盖；备份文件建议再同步一份到对象存储或另一台机器。

> 历史：2026-11-16 数据库一键起库已迁到仓库根 `docker/`；本目录旧的 compose / db_init 曾删除。
> 2026-12 起本目录重新提供 `docker-compose.yml`（四服务部署）、`nginx.conf` 与备份/健康检查脚本。
