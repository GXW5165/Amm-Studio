import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from src.api import create_app
from src.store import metadata


def test_postgres_workflow():
    configured = os.getenv("AMM_TEST_DATABASE_URL")
    if not configured:
        pytest.skip("未设置 AMM_TEST_DATABASE_URL")
    url = make_url(configured)
    assert url.get_backend_name() == "postgresql", "请提供 PostgreSQL 测试库"
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg")
    schema = "amm_test_" + uuid4().hex
    admin = create_engine(url)
    with admin.begin() as db:
        db.execute(CreateSchema(schema))
    scoped = url.update_query_dict({"options": "-csearch_path=" + schema})
    app = create_app(scoped.render_as_string(hide_password=False))
    engine = app.extensions["amm_engine"]
    try:
        first, second = app.test_client(), app.test_client()
        credentials = {"name": "alice", "password": "test-password"}
        assert first.post("/api/auth/register", json=credentials).status_code == 200
        assert set(inspect(engine).get_table_names()) == set(metadata.tables)
        assert first.post("/api/auth/logout", json={}).status_code == 200
        assert first.post("/api/auth/login", json=credentials).status_code == 200
        assert second.post("/api/auth/register", json={**credentials, "name": "bob"}).status_code == 200
        plan = first.post("/api/plans", json={"scene": "default"})
        assert plan.status_code == 201
        plan_id = plan.json["id"]
        run = first.post("/api/runs", json={"plan_id": plan_id})
        assert run.status_code == 201
        for kind, key in (("plans", plan_id), ("runs", run.json["id"])):
            path = f"/api/{kind}"
            assert first.get(path + f"/{key}").status_code == 200
            assert second.get(path + f"/{key}").status_code == 404
            assert second.get(path).json == []
        assert second.post("/api/runs", json={"plan_id": plan_id}).status_code == 404
    finally:
        engine.dispose()
        with admin.begin() as db:
            db.execute(DropSchema(schema, cascade=True))
        admin.dispose()
