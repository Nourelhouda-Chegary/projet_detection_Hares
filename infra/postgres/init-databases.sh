#!/bin/sh
set -e

MLFLOW_DATABASE="${MLFLOW_DB:-mlflow}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    SELECT 'CREATE DATABASE ${MLFLOW_DATABASE}'
    WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '${MLFLOW_DATABASE}')\gexec
EOSQL
