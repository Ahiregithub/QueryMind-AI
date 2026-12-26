FROM mysql:8.4
COPY database/schema.sql /docker-entrypoint-initdb.d/01-schema.sql
COPY database/app_schema.sql /docker-entrypoint-initdb.d/02-app-schema.sql
COPY database/sample_data.sql /docker-entrypoint-initdb.d/03-sample-data.sql
COPY --chmod=755 docker/init-users.sh /docker-entrypoint-initdb.d/04-users.sh
