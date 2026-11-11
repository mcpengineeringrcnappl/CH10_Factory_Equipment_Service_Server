import os

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

owner = os.environ["OWNER_DATABASE_URL"]
with psycopg.connect(make_conninfo(owner, dbname="postgres"), autocommit=True) as connection:
    if not connection.execute("SELECT 1 FROM pg_database WHERE datname='factory_test'").fetchone():
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier("factory_test")))
print("The isolated factory_test database is ready.")
