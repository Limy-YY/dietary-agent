# deploy/

部署与运维配置。

## 文件

- `docker-compose.yml`：db / backend / agent / frontend 四服务；带 healthcheck 与资源上限。
- `nginx.conf`：前端静态托管 + `/api` 反代（SSE 不缓冲）+ 安全响应头。
- `.env.example`：复制为 `.env` 后填写密钥。
- `backup-db.sh`：每日 `pg_dump` 备份，默认 `/opt/diet-agent-backups`，保留 14 天。
- `restore-drill.sh`：把备份恢复进临时库做演练，不影响生产。

## 备份与恢复演练

```bash
cd deploy

# 手动备份一次
bash backup-db.sh

# 恢复演练：恢复进临时库、校验表数量、自动删除
bash restore-drill.sh /opt/diet-agent-backups/diet_agent_YYYYmmdd-HHMMSS.dump
```

cron 示例（每天 03:00）：

```cron
0 3 * * * cd /path/to/github仓库/deploy && bash backup-db.sh >> /var/log/diet-backup.log 2>&1
```

`BACKUP_DIR`、`KEEP_DAYS` 可用环境变量覆盖；备份文件建议再同步一份到对象存储或另一台机器。

> 历史：2026-11-16 数据库一键起库已迁到仓库根 `docker/`；本目录旧的 compose / db_init 曾删除。
> 2026-12 起本目录重新提供 `docker-compose.yml`（四服务部署）、`nginx.conf` 与备份脚本。
