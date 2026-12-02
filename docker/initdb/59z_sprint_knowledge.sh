#!/bin/bash
set -euo pipefail

echo '[initdb 59z] apply 65 (nutrient tips and knowledge sources)'
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f '/delivery/65_冲刺收尾_营养科普与知识库.sql'

echo '[initdb 59z] apply 69 (IMP-089 knowledge aliases)'
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f '/delivery/69_知识库别名补强_v1.2r6.sql'

echo '[initdb 59z] apply 70 (IMP-090 knowledge alias expansion)'
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f '/delivery/70_知识库别名扩充_v1.2r7.sql'
