#!/bin/bash
set -euo pipefail
# The local setup script generates exactly 64 lowercase hexadecimal characters.
# Reject all other values before using them in SQL.
for password in "${APP_DB_PASSWORD:-}" "${BUSINESS_DB_PASSWORD:-}"; do
  if [[ ! "$password" =~ ^[0-9a-f]{64}$ ]]; then
    echo "Invalid generated database password. Run scripts/setup_docker_env.py." >&2
    exit 1
  fi
done
if [[ "$APP_DB_PASSWORD" == "$BUSINESS_DB_PASSWORD" ]]; then
  echo "Database passwords must be different." >&2
  exit 1
fi
MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql --protocol=socket -uroot <<SQL
CREATE USER 'querymind_app_user'@'%' IDENTIFIED BY '${APP_DB_PASSWORD}';
GRANT SELECT, INSERT, UPDATE, DELETE ON querymind_app.* TO 'querymind_app_user'@'%';
CREATE USER 'querymind_reader'@'%' IDENTIFIED BY '${BUSINESS_DB_PASSWORD}';
GRANT SELECT ON querymind_sales.* TO 'querymind_reader'@'%';
SQL
