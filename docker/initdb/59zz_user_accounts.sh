#!/bin/bash
set -euo pipefail

echo '[initdb 59zz] apply 68 (user accounts)'
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f '/delivery/68_用户账号.sql'
