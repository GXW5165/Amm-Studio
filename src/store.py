from pathlib import Path
import os
from sqlalchemy import Column, ForeignKey, Index, Integer, MetaData, String, Table, Text, create_engine
from sqlalchemy.engine import URL, make_url

metadata = MetaData()
users = Table("users", metadata, Column("id", Integer, primary_key=True),
              Column("name", String(40), unique=True, nullable=False), Column("password", Text, nullable=False))
sessions = Table("sessions", metadata, Column("token", String(64), primary_key=True),
                 Column("owner", ForeignKey(users.c.id), nullable=False), Column("expires", Integer, nullable=False))
runs = Table("runs", metadata, Column("id", Integer, primary_key=True),
             Column("owner", ForeignKey(users.c.id), nullable=False), Column("name", Text, nullable=False),
             Column("created", String, nullable=False),
             Column("result", Text, nullable=False))
Index("run_owner", runs.c.owner, runs.c.id)

plans = Table("plans", metadata,
              Column("id", Integer, primary_key=True),
              Column("owner", ForeignKey(users.c.id), nullable=False),
              Column("parent", ForeignKey("plans.id")),
              Column("title", String(80), nullable=False),
              Column("spec", Text, nullable=False))
Index("plan_owner", plans.c.owner, plans.c.id)

def database_engine(database=None, *, initialize=True):
    if database is not None and "://" not in str(database):
        url = URL.create("sqlite", database=str(Path(database)))
    else:
        url = database or os.environ.get("AMM_DATABASE_URL") or URL.create(
            "postgresql+psycopg", username="amm_app", host="127.0.0.1", database="amm_lab",
            port=int(os.environ.get("PGPORT", "5432")))
    pool_options = {}
    if make_url(url).get_backend_name() == "postgresql":
        pool_options.update(pool_size=5, max_overflow=5, pool_timeout=10, pool_recycle=1800,
                            connect_args={"connect_timeout": 5})
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True, **pool_options)
    if initialize:
        metadata.create_all(engine)
    return engine
