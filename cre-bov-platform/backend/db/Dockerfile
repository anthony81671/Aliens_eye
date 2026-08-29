# PostgreSQL 16 with both PostGIS (base image) and pgvector (added here),
# since no official image ships both extensions together.
FROM postgis/postgis:16-3.4

RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-16-pgvector \
    && rm -rf /var/lib/apt/lists/*

COPY init.sql /docker-entrypoint-initdb.d/10-init.sql
