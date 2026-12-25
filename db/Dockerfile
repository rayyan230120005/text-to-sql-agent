FROM postgres:17-alpine

COPY init/00_create_reader.sh /docker-entrypoint-initdb.d/00_create_reader.sh
COPY init/01_schema_and_seed.sql /docker-entrypoint-initdb.d/01_schema_and_seed.sql
COPY init/02_grants.sh /docker-entrypoint-initdb.d/02_grants.sh

RUN chmod +x /docker-entrypoint-initdb.d/00_create_reader.sh \
    /docker-entrypoint-initdb.d/02_grants.sh

