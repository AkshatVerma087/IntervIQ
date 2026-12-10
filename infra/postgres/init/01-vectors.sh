#!/bin/sh
# Runs once, when the data volume is first created (D58).
# The app database ($POSTGRES_DB) is Go's. The vector database belongs to the
# agents role, which can't connect to the app database.
# The image sources this file, so it must not change shell options.

psql -v ON_ERROR_STOP=1 -v pw="$AGENTS_DB_PASSWORD" \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE ROLE agents LOGIN PASSWORD :'pw';
CREATE DATABASE vectors OWNER agents;
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -c "REVOKE CONNECT ON DATABASE \"$POSTGRES_DB\" FROM PUBLIC;"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname vectors <<'SQL'
CREATE EXTENSION IF NOT EXISTS vector;
REVOKE CONNECT ON DATABASE vectors FROM PUBLIC;
GRANT CONNECT ON DATABASE vectors TO agents;
SQL
