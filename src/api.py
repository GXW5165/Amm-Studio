"""AMM 实验台的 HTTP 入口。"""
import hashlib
import json
import logging
import traceback
from collections import OrderedDict, deque
from threading import Lock
import math
import os
import secrets
import time
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import delete, insert, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from src.store import database_engine, metadata, plans, runs, sessions, users as accounts
from dataclasses import asdict
from pathlib import Path

from flask import Flask, abort, g, jsonify, send_file, send_from_directory, request
from werkzeug.exceptions import HTTPException, TooManyRequests
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

from src.application.validation import validate_simulation_input
from src.application.backtesting import load_price_history_from_text, generate_backtest_events
from src.domain.user import User
from src.application.config import load_config
from src.application.experiment import TIME_UNITS, simulate_experiment
from src.application.excel import export_run_workbook

ROOT = Path(__file__).resolve().parents[1]
SCENES = {
    "default": "多交易者市场",
    "arbitrage_demo": "外部市场套利",
    "three_trader_standard": "三交易者标准实验",
    "liquidity_rotation_deep_pool": "深池流动性轮换",
    "low_liquidity_stress_test": "低流动性压力测试",
    "volatile_multi_trader": "多交易者波动市场",
}


class AuthRateLimiter:
    """按来源 IP 及该 IP 下的账号分别限流，Waitress 线程共享滑动窗口。"""

    def __init__(self, window=60, ip_limit=30, name_limit=8):
        self.window = window
        self.ip_limit = ip_limit
        self.name_limit = name_limit
        self.buckets = OrderedDict()
        self.lock = Lock()

    def check(self, ip, name):
        keys = ((("ip", ip), self.ip_limit), (("name", ip, name.casefold()), self.name_limit))
        with self.lock:
            now = time.monotonic()
            cutoff = now - self.window
            while self.buckets and next(iter(self.buckets.values()))[-1] <= cutoff:
                self.buckets.popitem(last=False)
            if len(self.buckets) + sum(key not in self.buckets for key, _ in keys) > 32768:
                raise TooManyRequests("请求繁忙，请稍后再试", retry_after=self.window)
            for key, limit in keys:
                bucket = self.buckets.get(key)
                if bucket:
                    while bucket and bucket[0] <= cutoff:
                        bucket.popleft()
                    if len(bucket) >= limit:
                        raise TooManyRequests("尝试过于频繁，请稍后再试", retry_after=max(1, math.ceil(bucket[0] - cutoff)))
            for key, _ in keys:
                self.buckets.setdefault(key, deque()).append(now)
                self.buckets.move_to_end(key)


def create_app(database=None):
    app = Flask(__name__, static_folder=None)
    if os.getenv("AMM_TRUST_PROXY") == "1":
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=0)
    app.config["MAX_CONTENT_LENGTH"] = 524288
    engine = database_engine(database, initialize=False)
    schema_lock = Lock()
    schema_ready = False
    app.extensions["amm_engine"] = engine

    limiter = AuthRateLimiter()
    app.logger.setLevel(logging.INFO)

    def log_error(error):
        # Log stack locations only. Exception messages and SQL parameters may contain credentials.
        frames = traceback.extract_tb(error.__traceback__)
        app.logger.error(json.dumps(dict(event="exception", method=request.method,
            path=request.url_rule.rule if request.url_rule else "<unmatched>",
            exception=type(error).__name__, stack=[f"{f.filename}:{f.lineno} in {f.name}" for f in frames])))

    @app.before_request
    def connect():
        g.started = time.perf_counter()
        if request.method == "POST" and not request.is_json:
            abort(415)
        if not request.path.startswith("/api/") or request.endpoint == "health":
            return
        # Keep liveness independent of schema bootstrap. Commit DDL before releasing
        # the lock so concurrent first requests can immediately see the tables.
        nonlocal schema_ready
        if not schema_ready:
            with schema_lock:
                if not schema_ready:
                    metadata.create_all(engine)
                    schema_ready = True
        g.db = engine.connect()
        token = request.cookies.get("amm_session", "")
        g.digest = hashlib.sha256(token.encode()).hexdigest()
        g.user = g.db.execute(select(accounts).join(sessions, sessions.c.owner == accounts.c.id)
                              .where(sessions.c.token == g.digest, sessions.c.expires > int(time.time()))).mappings().first()

    @app.after_request
    def finish(response):
        if "db" in g:
            if response.status_code >= 400:
                g.db.rollback()
            else:
                try:
                    g.db.commit()
                except SQLAlchemyError as error:
                    log_error(error)
                    g.db.rollback()
                    response = jsonify(error="数据库事务提交失败")
                    response.status_code = 500
        response.headers.update({
            "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
            "Referrer-Policy": "same-origin",
        })
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        app.logger.info(json.dumps(dict(event="request", method=request.method,
            path=request.url_rule.rule if request.url_rule else "<unmatched>", status=response.status_code,
            elapsed_ms=round(1000 * (time.perf_counter() - g.started), 2))))
        return response

    @app.teardown_request
    def disconnect(error):
        db = g.pop("db", None)
        if db is not None:
            try:
                if error is not None or db.in_transaction():
                    db.rollback()
            finally:
                db.close()

    def owner():
        if g.user is None:
            abort(401, "请先登录")
        return g.user["id"]

    def body():
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400, "需要 JSON 对象")
        return data

    @app.errorhandler(HTTPException)
    def error_response(error):
        response = error.get_response()
        response.data = app.json.dumps({"error": error.description})
        response.content_type = "application/json"
        return response

    @app.errorhandler(Exception)
    def unexpected_error(error):
        log_error(error)
        return jsonify(error="服务器内部错误"), 500

    @app.get("/api/health")
    def health():
        try:
            g.db = engine.connect()
            g.db.execute(text("SELECT 1")).scalar_one()
        except SQLAlchemyError as error:
            log_error(error)
            return jsonify(status="degraded", database="error"), 503
        return jsonify(status="ok", database="ok")

    @app.get("/")
    def index():
        response = send_from_directory(ROOT / "frontend/dist", "index.html")
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/assets/<path:name>")
    def assets(name):
        response = send_from_directory(ROOT / "frontend/dist/assets", name, max_age=31536000)
        response.cache_control.immutable = True
        return response

    @app.get("/favicon.ico")
    def favicon():
        return send_from_directory(ROOT / "frontend/dist", "favicon.ico")

    @app.post("/api/auth/<action>")
    def auth(action):
        if action == "logout":
            g.db.execute(delete(sessions).where(sessions.c.token == g.digest))
            response = jsonify(ok=True)
            response.delete_cookie("amm_session")
            return response
        if action not in ("register", "login"):
            abort(404)
        data = body()
        name, password = data.get("name"), data.get("password")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40:
            abort(400, "用户名长度应为 1 至 40 个字符")
        if not isinstance(password, str) or not 8 <= len(password) <= 128:
            abort(400, "密码长度应为 8 至 128 个字符")
        name = name.strip()
        limiter.check(request.remote_addr, name)
        if action == "register":
            try:
                g.db.execute(insert(accounts).values(name=name, password=generate_password_hash(password)))
            except IntegrityError:
                abort(409, "用户名已被使用")
        user = g.db.execute(select(accounts).where(accounts.c.name == name)).mappings().first()
        if user is None or (action == "login" and not check_password_hash(user["password"], password)):
            abort(401, "用户名或密码错误")
        token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode()).hexdigest()
        g.db.execute(delete(sessions).where((sessions.c.expires <= int(time.time())) | (sessions.c.token == g.digest)))
        g.db.execute(insert(sessions).values(token=digest, owner=user["id"], expires=int(time.time()) + 604800))
        response = jsonify(name=name)
        response.set_cookie("amm_session", token, max_age=604800, httponly=True, samesite="Lax",
                            secure=os.getenv("AMM_HTTPS") == "1")
        return response

    @app.get("/api/account")
    def account():
        return jsonify(name=g.user["name"] if g.user else None)

    def validate_id(value):
        if type(value) is not int or not 1 <= value <= 2**63 - 1:
            abort(400, "编号须为有效的正整数")

    def list_page(table, *columns):
        query = select(*columns).where(table.c.owner == owner())
        limit = request.args.get("limit", type=int) if "limit" in request.args else 50
        if limit is None or limit < 1:
            abort(400, "limit 须为正整数")
        if "before_id" in request.args:
            cursor = request.args.get("before_id", type=int)
            validate_id(cursor)
            query = query.where(table.c.id < cursor)
        rows = g.db.execute(query.order_by(table.c.id.desc()).limit(min(limit, 200))).mappings()
        return jsonify([dict(row) for row in rows])

    @app.get("/api/runs")
    def history():
        return list_page(runs, runs.c.id, runs.c.name, runs.c.created)

    @app.get("/api/runs/<int:run_id>")
    def detail(run_id):
        validate_id(run_id)
        row = g.db.execute(select(runs.c.result).where(runs.c.id == run_id, runs.c.owner == owner())).mappings().first()
        if row is None:
            abort(404, "找不到实验")
        return app.response_class(row["result"], mimetype="application/json")

    @app.get("/api/scenes")
    def scenes():
        result = {}
        for key, label in SCENES.items():
            cfg = load_config(ROOT / "configs" / f"{key}.yaml")
            result[key] = dict(label=label, fee_pct=100 * cfg.fee_rate, reserve_x=cfg.initial_reserve_x, reserve_y=cfg.initial_reserve_y,
                               actors={name: asdict(user) for name,user in cfg.users.items()}, events=cfg.events)
        return jsonify(result)

    @app.post("/api/price-events")
    def price_events():
        owner()
        data = body()
        source = data.get("csv")
        trigger = data.get("trigger_pct", 1)
        maximum = data.get("max_trade", 100)
        if type(trigger) not in (int, float) or not 0.01 <= trigger <= 100:
            abort(400, "价格触发阈值须为 0.01% 至 100%")
        if type(maximum) not in (int, float) or not 1 <= maximum <= 10000:
            abort(400, "单笔交易上限须为 1 至 10000")
        if not isinstance(source, str):
            abort(400, "请选择 CSV 文件")
        try:
            prices = load_price_history_from_text(source.lstrip("\ufeff"))
            if not 2 <= len(prices) <= 500 or any(not math.isfinite(p.timestamp) or p.timestamp < 0
                    or not math.isfinite(p.price_y_per_x) for p in prices):
                raise ValueError("请输入 2 至 500 条有效价格记录")
            threshold = Decimal(str(trigger)) / 100
            events = generate_backtest_events(prices, volatility_threshold=threshold, max_trade_size=maximum)
            if not events:
                raise ValueError("没有价格变动达到设定的触发阈值")
        except (ValueError, TypeError, ArithmeticError) as error:
            abort(400, str(error))
        return jsonify(events=events)

    def quantity(value):
        if isinstance(value, bool):
            raise ValueError("数量不能为布尔值")
        return float(value)

    def configuration(data):
        scene = data.get("scene")
        if not isinstance(scene, str) or scene not in SCENES:
            abort(400, "请选择场景")
        cfg = load_config(ROOT / "configs" / f"{scene}.yaml")
        title = data.get("title", SCENES[scene])
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 80:
            abort(400, "实验名称须为 1 至 80 个字符")
        params = {}
        for key, low, high, default in (("depth", .25, 10, 1), ("fee_pct", 0, 5, 100 * cfg.fee_rate), ("order_scale", .1, 2, 1)):
            value = data.get(key, default)
            if type(value) not in (float, int) or not low <= value <= high:
                abort(400, f"{key} 取值范围为 {low} 至 {high}")
            params[key] = value
        time_unit = data.get("time_unit", "step")
        if not isinstance(time_unit, str) or time_unit not in TIME_UNITS:
            abort(400, "请选择有效的时间单位")
        events = data.get("events", cfg.events)
        if not isinstance(events, list) or not 1 <= len(events) <= 500 or not all(isinstance(e,dict) for e in events):
            abort(400, "请输入 1 至 500 笔事件")
        actors = data.get("actors", {k:asdict(v) for k,v in cfg.users.items()})
        if not isinstance(actors, dict) or not 1 <= len(actors) <= 50:
            abort(400, "请输入 1 至 50 个参与者")
        try:
            cfg.users = {}
            for name, wallet in actors.items():
                if not name.strip() or len(name)>40 or not isinstance(wallet, dict):
                    raise ValueError("参与者格式错误")
                cfg.users[name] = User(name, quantity(wallet["balance_x"]), quantity(wallet["balance_y"]),
                                       quantity(wallet.get("lp_shares",0)))
            cfg.initial_reserve_x = quantity(data.get("reserve_x", cfg.initial_reserve_x))
            cfg.initial_reserve_y = quantity(data.get("reserve_y", cfg.initial_reserve_y))
            if not all(0 < v <= 1e12 for v in (cfg.initial_reserve_x,cfg.initial_reserve_y)):
                raise ValueError("初始储备须在 0 至一万亿之间")
            cfg.events = [dict(event) for event in events]
            for event in cfg.events:
                if event.get("event_type") == "swap":
                    event["amount_in"] = quantity(event["amount_in"]) * params["order_scale"]
            validate_simulation_input(initial_reserve_x=cfg.initial_reserve_x*params["depth"],
                initial_reserve_y=cfg.initial_reserve_y*params["depth"], fee_rate=params["fee_pct"]/100,
                initial_lp_owner=cfg.initial_lp_owner,users=cfg.users, events=cfg.events).raise_for_errors()
            spec = dict(title=title.strip(), scene=scene, time_unit=time_unit, **params, reserve_x=cfg.initial_reserve_x,
                        reserve_y=cfg.initial_reserve_y, actors=actors, events=events)
            json.dumps(spec, allow_nan=False)
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            abort(400, str(error))
        return cfg, spec, params

    def owned_plan(plan_id):
        validate_id(plan_id)
        row = g.db.execute(select(plans).where(plans.c.owner == owner(), plans.c.id == plan_id)).mappings().first()
        if row is None:
            abort(404, "找不到方案版本")
        return row

    @app.get("/api/plans")
    def plan_list():
        return list_page(plans, plans.c.id, plans.c.title, plans.c.parent)

    @app.get("/api/plans/<int:plan_id>")
    def plan_detail(plan_id):
        return app.response_class(owned_plan(plan_id)["spec"], mimetype="application/json")

    @app.post("/api/plans")
    def save_plan():
        user_id, data = owner(), body()
        _, spec, _ = configuration(data)
        parent = data.get("parent")
        if parent is not None:
            owned_plan(parent)
        row = g.db.execute(insert(plans).values(owner=user_id,parent=parent,title=spec["title"],
                           spec=json.dumps(spec,ensure_ascii=False)))
        return jsonify(id=row.inserted_primary_key[0]), 201

    def run_one(user_id, data):
        plan_id = data.get("plan_id")
        if plan_id is not None:
            data = json.loads(owned_plan(plan_id)["spec"])
        config, spec, params = configuration(data)
        try:
            payload = simulate_experiment(config, spec, params, plan_id)
        except ValueError as error:
            abort(400, str(error))
        title = spec["title"]
        content = json.dumps(payload, ensure_ascii=False, allow_nan=False)
        row = g.db.execute(insert(runs).values(owner=user_id, name=title, result=content,
                                               created=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")))
        return row.inserted_primary_key[0]

    @app.post("/api/runs")
    def experiment():
        return jsonify(id=run_one(owner(), body())), 201

    @app.post("/api/sweep")
    def sweep():
        user_id, data = owner(), body()
        values, field = data.get("values"), data.get("field")
        if field not in ("depth", "fee_pct", "order_scale") or not isinstance(values, list) or not 2 <= len(values) <= 8:
            abort(400, "每次选择一个参数，填写 2 至 8 个取值")
        spec = data.get("spec")
        if not isinstance(spec, dict):
            abort(400, "缺少实验方案")
        ids = []
        for value in values:
            variant = dict(spec, **{field: value})
            variant.pop("plan_id", None)
            variant["title"] = f"{str(spec.get('title', '实验'))[:48]} · {field}={value}"
            ids.append(run_one(user_id, variant))
        return jsonify(ids=ids), 201

    @app.get("/api/runs/<int:run_id>/excel")
    def excel(run_id):
        validate_id(run_id)
        row = g.db.execute(select(runs.c.result).where(runs.c.id == run_id, runs.c.owner == owner())).scalar_one_or_none()
        if row is None:
            abort(404, "找不到实验")
        payload = json.loads(row)
        output = export_run_workbook(payload)
        return send_file(output, as_attachment=True, download_name=f"amm-{run_id}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    return app
