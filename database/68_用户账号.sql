-- 68_用户账号.sql
-- 真实账号体系：用户名 + 密码（scrypt 哈希）；游客体验账号 is_guest=true、无密码。
-- 身份仍以 JWT 的 sub = app.user_account.user_id 为准；不改 app.profile，也不加 FK，
-- 现有匿名/测试 user_id 数据可继续存在（只是不能通过账号密码登录）。
-- 执行账号：postgres（diet_backend 无 DDL 权限）。
-- 幂等：可重复执行。

BEGIN;

CREATE TABLE IF NOT EXISTS app.user_account (
    user_id       text PRIMARY KEY,
    username      text NOT NULL,
    password_hash text,
    nickname      text,
    is_guest      boolean NOT NULL DEFAULT false,
    is_active     boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    last_login_at timestamptz,
    CONSTRAINT user_account_credential_chk CHECK (
        (is_guest AND password_hash IS NULL) OR (NOT is_guest AND password_hash IS NOT NULL)
    )
);

-- 用户名不区分大小写唯一；guest_ 前缀保留给游客体验（后端注册校验）
CREATE UNIQUE INDEX IF NOT EXISTS user_account_username_lower_uq
    ON app.user_account (lower(username));

COMMENT ON TABLE app.user_account IS
    '真实账号：username + password_hash（scrypt）；游客账号 is_guest=true 且无密码，仅靠 JWT 使用';
COMMENT ON COLUMN app.user_account.user_id IS '与 app.profile.user_id 同一身份域，JWT.sub';
COMMENT ON COLUMN app.user_account.password_hash IS 'scrypt$n$r$p$salt_b64$hash_b64；游客为 NULL';

-- 显式授权兜底（initdb 中 03 已执行、diet_app 存在；ALTER DEFAULT PRIVILEGES 本应覆盖）
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'diet_app') THEN
        EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON app.user_account TO diet_app';
    END IF;
END $$;

INSERT INTO audit.schema_migration (migration_id, description, applied_by)
VALUES ('2026-12-02-user-accounts', '真实账号表 app.user_account（用户名/密码哈希/游客）', CURRENT_USER)
ON CONFLICT (migration_id) DO NOTHING;

COMMIT;

-- 验证：
-- SELECT count(*) FROM information_schema.tables
--  WHERE table_schema = 'app' AND table_name = 'user_account';          -- 1
-- SELECT indexname FROM pg_indexes
--  WHERE schemaname = 'app' AND tablename = 'user_account';             -- 含 lower(username) 唯一索引
-- SELECT has_table_privilege('diet_app', 'app.user_account', 'INSERT'); -- true
