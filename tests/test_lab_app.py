import csv

import pytest

from src.api import create_app


def test_invalid_identifiers_and_boolean_amounts(tmp_path):
    client = create_app(tmp_path / "lab.db").test_client()
    assert client.post("/api/auth/register", json={"name": "qa", "password": "test-password"}).status_code == 200
    huge = 2**63
    for path in (f"plans/{huge}", f"runs/{huge}", f"runs/{huge}/excel"):
        assert client.get("/api/" + path).status_code == 400
    assert client.post("/api/runs", json={"plan_id": huge}).status_code == 400
    assert client.post("/api/plans", json={"scene": "default", "parent": huge}).status_code == 400
    scene = client.get("/api/scenes").json["default"]
    event = scene["events"][0]
    for overrides in ({"reserve_x": True}, {"events": [{**event, "amount_in": True}]},
                      {"events": [{**event, "timestamp": False}]}):
        assert client.post("/api/runs", json={"scene": "default", **overrides}).status_code == 400
    assert client.get("/api/runs").json == []


def test_lab_history_and_ownership(tmp_path):
    path = tmp_path / "lab.db"
    app = create_app(path)
    alice, bob = app.test_client(), app.test_client()
    credentials = {"name": "Alice", "password": "local-test-password"}
    assert alice.get("/api/runs").status_code == 401
    assert alice.post("/api/auth/register", json=credentials).status_code == 200
    assert bob.post("/api/auth/register", json={**credentials, "name": "Bob"}).status_code == 200
    for depth in (1, 2):
        created = alice.post("/api/runs", json={"scene": "default", "depth": depth, "fee_pct": 0.3})
        assert created.status_code == 201
        url = f"/api/runs/{created.json['id']}"
        result = alice.get(url).json
        reserve = 1500 * depth
        assert result["records"][0]["amount_out"] == pytest.approx(reserve * 79.76 / (reserve + 79.76))
        assert result["summary"]["total_events"] == 23
        assert bob.get(url).status_code == 404
    assert bob.get("/api/runs").json == []
    assert alice.post("/api/runs", json={"scene":"default","depth":0,"fee_pct":0.3}).status_code == 400
    assert alice.post("/api/auth/logout", json={}).status_code == 200
    assert alice.get(url).status_code == 401
    returning = create_app(path).test_client()
    assert returning.post("/api/auth/login", json=credentials).status_code == 200
    assert len(returning.get("/api/runs").json) == 2
    assert returning.get(url).json == result

def test_version_isolation_and_atomic_sweep(tmp_path):
    app = create_app(tmp_path / "test.db")
    a, b = app.test_client(), app.test_client()
    for client, name in ((a, "alice"), (b, "bob")):
        assert client.post("/api/auth/register", json={"name": name, "password": "password123"}).status_code == 200
    spec = {"scene": "default", "title": "Original"}
    first = a.post("/api/plans", json=spec).json["id"]
    second = a.post("/api/plans", json={**spec, "depth": 2, "parent": first}).json["id"]
    assert a.get(f"/api/plans/{first}").json["depth"] == 1
    assert a.get(f"/api/plans/{second}").json["depth"] == 2
    assert b.post("/api/runs", json={"plan_id": second}).status_code == 404
    assert b.post("/api/plans", json={**spec, "parent": first}).status_code == 404
    response = a.post("/api/sweep", json={"spec": spec, "field": "depth", "values": [1, -1]})
    assert response.status_code == 400
    assert a.get("/api/runs").json == []
    run = a.post("/api/runs", json={"plan_id": second}).json["id"]
    assert a.get(f"/api/runs/{run}").json["plan_id"] == second
    assert b.get(f"/api/runs/{run}/excel").status_code == 404
    assert a.get(f"/api/runs/{run}/excel").data.startswith(b"PK")
    prices = a.post("/api/price-events", json={"csv": "timestamp,price_y_per_x\n0,1\n1,1.2"}).json
    assert prices["events"][0]["direction"] == "y_to_x"
    exact = a.post("/api/price-events", json={"trigger_pct": 0.07, "csv": "timestamp,price_y_per_x\n0,1\n1,1.0007"})
    assert exact.status_code == 200
    assert len(exact.json["events"]) == 1
    oversized_field = "1" * (csv.field_size_limit() + 1)
    malformed = a.post("/api/price-events", json={"csv": "timestamp,price_y_per_x\n0," + oversized_field})
    assert malformed.status_code == 400
    assert "CSV" in malformed.json["error"]

def test_experiment_time_unit_is_explicit(tmp_path):
    app = create_app(tmp_path / "time.db")
    client = app.test_client()
    client.post("/api/auth/register", json={"name": "Time", "password": "time-test-password"})
    def run(unit):
        response = client.post("/api/runs", json={"scene": "default", "time_unit": unit})
        assert response.status_code == 201
        return client.get(f"/api/runs/{response.json['id']}").json
    steps, seconds, hours = [run(unit) for unit in ("step", "seconds", "hours")]
    assert steps["summary"]["time_span_days"] == 0
    assert steps["summary"]["lp_annualized_returns"] is None
    timestamps = [event["timestamp"] for event in seconds["records"]]
    assert seconds["summary"]["time_span_days"] == pytest.approx((max(timestamps)-min(timestamps))/86400)
    assert hours["summary"]["time_span_days"] == pytest.approx(seconds["summary"]["time_span_days"] * 3600)
    assert steps["records"] == hours["records"]
    assert steps["model_version"] == 3
    assert client.post("/api/price-events", json={"csv":"timestamp,price_y_per_x\n0,1\n1,nan"}).status_code == 400


def test_health_checks_database_and_reports_outage(tmp_path, monkeypatch):
    from src import api
    from sqlalchemy.exc import OperationalError
    from src.store import database_engine

    engine = database_engine(tmp_path / "health.db")
    monkeypatch.setattr(api, "database_engine", lambda _, **kwargs: engine)
    client = create_app().test_client()
    response = client.get("/api/health")
    assert (response.status_code, response.json) == (200, {"status": "ok", "database": "ok"})

    def unavailable():
        raise OperationalError("connect", {}, RuntimeError("unavailable"))

    monkeypatch.setattr(engine, "connect", unavailable)
    response = client.get("/api/health")
    assert (response.status_code, response.json) == (503, {"status": "degraded", "database": "error"})


@pytest.mark.parametrize("content_type,data,status", [
    ("application/json", " " * 524289, 413),
    ("text/plain", "{}", 415),
])
def test_request_errors_are_json(tmp_path, content_type, data, status):
    client = create_app(tmp_path / "errors.db").test_client()
    response = client.post("/api/auth/login", data=data, content_type=content_type)
    assert response.status_code == status
    assert set(response.json) == {"error"}
    assert response.json["error"]


def test_headers_and_json_method_errors(tmp_path):
    client = create_app(tmp_path / "headers.db").test_client()
    for response in [client.get("/api/account"), client.get("/api/auth/login")]:
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "same-origin"
        assert response.headers["Cache-Control"] == "no-store"
    assert response.status_code == 405
    assert "POST" in response.headers["Allow"]
    assert set(response.json) == {"error"}


def test_auth_limit_applies_to_login_and_registration(tmp_path):
    client = create_app(tmp_path / "limit.db").test_client()
    credentials = {"name": "sample", "password": "unsuccessful"}
    for _ in range(8):
        assert client.post("/api/auth/login", json=credentials).status_code == 401
    for action in ("login", "register"):
        response = client.post("/api/auth/" + action, json=credentials)
        assert response.status_code == 429
        assert set(response.json) == {"error"}
        assert int(response.headers["Retry-After"]) > 0


def test_failed_sweep_rolls_back_before_connection_is_reused(tmp_path):
    client = create_app(tmp_path / "transaction.db").test_client()
    client.post("/api/auth/register", json={"name": "audit", "password": "transaction-check"})
    original = client.post("/api/runs", json={"scene": "default"}).json["id"]
    failure = client.post("/api/sweep", json={
        "spec": {"scene": "default"}, "field": "depth", "values": [1, 2, -1],
    })
    assert failure.status_code == 400
    assert [run["id"] for run in client.get("/api/runs").json] == [original]
    assert client.post("/api/runs", json={"scene": "default"}).status_code == 201


@pytest.mark.parametrize("actor", ["=sample", "+sample"])
def test_excel_treats_actor_names_as_literal_text(tmp_path, actor):
    from io import BytesIO
    from openpyxl import load_workbook

    client = create_app(tmp_path / "excel.db").test_client()
    client.post("/api/auth/register", json={"name": "export", "password": "export-check"})
    spec = {"scene": "default", "actors": {actor: {"balance_x": 50, "balance_y": 0}},
            "events": [{"event_type": "swap", "user_id": actor, "amount_in": 5, "direction": "x_to_y"}]}
    run = client.post("/api/runs", json=spec).json["id"]
    response = client.get(f"/api/runs/{run}/excel")
    assert response.status_code == 200
    book = load_workbook(BytesIO(response.data), data_only=False)
    sheet = book["事件记录"]
    column = [cell.value for cell in sheet[1]].index("user_id")
    cell = sheet[2][column]
    assert (cell.value, cell.data_type) == (actor, "s")
    book.close()

def test_internal_error_rolls_back_and_logs_stack_without_secrets(tmp_path, caplog):
    import json
    from flask import g
    from sqlalchemy import insert
    from src.store import users

    app = create_app(tmp_path / "exception.db")

    @app.post("/api/test-failure")
    def fail():
        g.db.execute(insert(users).values(name="rolled-back", password="example-secret-marker"))
        raise RuntimeError("example-secret-marker")

    client = app.test_client()
    client.set_cookie("amm_session", "example-session-marker")
    response = client.post("/api/test-failure", json={"password": "example-secret-marker"})
    assert response.status_code == 500
    assert set(response.json) == {"error"}
    assert "example-secret-marker" not in caplog.text
    assert "example-session-marker" not in caplog.text
    events = [json.loads(r.getMessage()) for r in caplog.records if r.name == app.logger.name]
    assert any(e["event"] == "exception" and e["stack"] for e in events)
    assert any(e.get("status") == 500 and e["elapsed_ms"] >= 0 for e in events)
    assert client.post("/api/auth/register", json={"name": "rolled-back", "password": "valid-test-password"}).status_code == 200


@pytest.mark.parametrize("scene", [
    "default", "arbitrage_demo", "three_trader_standard", "liquidity_rotation_deep_pool",
    "low_liquidity_stress_test", "volatile_multi_trader",
])
def test_builtin_scene_runs_with_its_own_parameters(tmp_path, scene):
    client = create_app(tmp_path / "scenes.db").test_client()
    client.post("/api/auth/register", json={"name": "designer", "password": "scene-test-password"})
    template = client.get("/api/scenes").json[scene]
    response = client.post("/api/runs", json={"scene": scene})
    assert response.status_code == 201, response.json
    run = client.get(f"/api/runs/{response.json['id']}").json
    assert run["summary"]["total_events"] == len(template["events"])
    assert run["spec"]["fee_pct"] == template["fee_pct"]
    if scene == "three_trader_standard":
        assert run["summary"]["swap_events"] == 4
        assert run["summary"]["liquidity_events"] == run["summary"]["arbitrage_events"] == 2
        assert "protocol" in run["summary"]["user_pnl"]

@pytest.mark.parametrize("trust", [None, "0", "1"])
def test_forwarded_ip_bucket(tmp_path, monkeypatch, trust):
    if trust is None:
        monkeypatch.delenv("AMM_TRUST_PROXY", raising=False)
    else:
        monkeypatch.setenv("AMM_TRUST_PROXY", trust)
    client = create_app(tmp_path / "proxy.db").test_client()

    def login(index, ip):
        return client.post("/api/auth/login", json={"name": f"user{index}", "password": "test-password"},
                           headers={"X-Forwarded-For": f"192.0.2.{index}, {ip}"}).status_code

    for index in range(30):
        assert login(index, "192.0.2.101") == 401
    assert login(30, "192.0.2.101") == 429
    assert login(31, "192.0.2.102") == (401 if trust == "1" else 429)


def test_account_limit_isolated_by_peer(tmp_path):
    client = create_app(tmp_path / "peers.db").test_client()
    credentials = {"name": "alice", "password": "test-password"}
    assert client.post("/api/auth/register", json=credentials).status_code == 200
    peer = {"REMOTE_ADDR": "192.0.2.10"}
    for _ in range(8):
        assert client.post("/api/auth/login", json={**credentials, "password": "incorrect"},
                           environ_overrides=peer).status_code == 401
    assert client.post("/api/auth/login", json=credentials, environ_overrides=peer).status_code == 429
    assert client.post("/api/auth/login", json=credentials).status_code == 200

@pytest.mark.parametrize("kind", ["runs", "plans"])
def test_list_pagination(tmp_path, kind):
    from sqlalchemy import insert, select
    from src.store import plans, runs, users

    app = create_app(tmp_path / "page.db")
    client = app.test_client()
    client.post("/api/auth/register", json={"name": "reader", "password": "test-password"})
    table, fields = ((runs, dict(created="today", result="{}", name="test")) if kind == "runs"
                     else (plans, dict(title="test", spec="{}")))
    with app.extensions["amm_engine"].begin() as db:
        owner = db.execute(select(users.c.id)).scalar_one()
        db.execute(insert(table), [dict(owner=owner, **fields) for _ in range(203)])
    url = "/api/" + kind
    first = client.get(url).json
    assert [r["id"] for r in first] == list(range(203, 153, -1))
    assert len(client.get(url + "?limit=201").json) == 200
    assert [r["id"] for r in client.get(url + "?limit=2&before_id=154").json] == [153, 152]
    assert client.get(url + "?before_id=1").json == []
    for query in ("limit=no", "limit=0", "before_id=-1", "before_id=bad"):
        assert client.get(url + "?" + query).status_code == 400


@pytest.mark.parametrize("signed_loss", [5.0, -5.0])
def test_existing_v2_snapshot_keeps_original_loss(tmp_path, signed_loss):
    import json
    from sqlalchemy import insert, select
    from src.store import runs, users

    app = create_app(tmp_path / "history.db")
    client = app.test_client()
    assert client.post("/api/auth/register", json={"name": "holder", "password": "test-password"}).status_code == 200
    snapshot = {"model_version": 2, "summary": {"user_pnl": {"maker": {"il_loss_in_y": signed_loss}}}}
    with app.extensions["amm_engine"].begin() as db:
        owner = db.execute(select(users.c.id)).scalar_one()
        run_id = db.execute(insert(runs).values(owner=owner, created="today", name="旧快照",
                                                result=json.dumps(snapshot))).inserted_primary_key[0]
    assert client.get(f"/api/runs/{run_id}").json == snapshot
