from __future__ import annotations

from copy import deepcopy

from src.amm import AMMEngine, ArbitrageEngine, LiquidityManager
from src.analytics.record import EventRecord
from src.domain.exceptions import InsufficientBalanceError, InsufficientLiquidityError, InvalidEventError, PoolNotInitializedError
from src.domain.pool import Pool
from src.domain.user import User

from .event import Event, EventType
from .event_queue import EventQueue
from .result import SimulationResult


class SimulatorEngine:
    """仿真控制模块：按时间顺序调度事件，并协调业务模块与指标模块。"""

    def __init__(self, pool: Pool | None = None, users: dict[str, User] | None = None) -> None:
        """初始化仿真引擎，并保存初始状态快照。"""
        self.pool = pool
        self.users = users or {}
        self.event_queue = EventQueue()
        self.records: list[EventRecord] = []
        self.initial_pool = deepcopy(pool) if pool is not None else None
        self.initial_users = deepcopy(self.users)
        self._has_run = False

    def reset(self) -> None:
        """重置内部状态以便同一实例再次运行。

        清空事件队列、已处理记录和运行保护标志；资金池和用户状态不受影响，
        调用方可以在重置后重新调度事件并再次调用 run()。

        注意：reset() 不会恢复 pool 和 users 到构造时的初始状态；
        如需完全重置，请创建新的 SimulatorEngine 实例。
        """
        self._has_run = False
        self.records = []
        self.initial_pool = deepcopy(self.pool)
        self.initial_users = deepcopy(self.users)
        self.event_queue = EventQueue()

    def ensure_user(self, user_id: str) -> User:
        """取得已声明用户；未知用户表示事件配置非法。"""
        if user_id not in self.users:
            raise InvalidEventError(f"User {user_id!r} is not defined")
        return self.users[user_id]

    def schedule(self, event: Event) -> None:
        """向内部事件队列添加一个事件。"""
        self.event_queue.push(event)

    def run(self, events: list[Event] | None = None) -> SimulationResult:
        """运行仿真直到事件队列为空，并返回最终结果。

        每个引擎实例只能调用一次 run()；如需再次运行，请创建新实例或调用
        reset() 清空内部状态后重新调度事件。
        """
        if self._has_run:
            raise RuntimeError(
                "SimulatorEngine.run() has already been called on this instance. "
                "Create a new SimulatorEngine or call reset() to clear state for another run."
            )
        self._has_run = True

        if events:
            self.event_queue.extend(events)

        # 离散事件仿真主循环：事件队列按 timestamp 排序，同一时间的事件按入队顺序执行。
        # 每个事件完成后才写入记录，日志保存的是稳定后的状态快照。
        while not self.event_queue.empty():
            event = self.event_queue.pop()
            if event is None:
                break
            self.records.append(self.process_event(event))

        if self.pool is None:
            raise PoolNotInitializedError("Pool is not initialized")

        initial_pool = deepcopy(self.initial_pool) if self.initial_pool is not None else deepcopy(self.pool)
        return SimulationResult(
            records=list(self.records),
            pool=deepcopy(self.pool),
            users=deepcopy(self.users),
            initial_pool=initial_pool,
            initial_users=deepcopy(self.initial_users),
        )

    def process_event(self, event: Event) -> EventRecord:
        """根据事件类型分发到对应处理流程。"""
        if self.pool is None:
            raise PoolNotInitializedError("Pool is not initialized")

        user = self.ensure_user(event.user_id)
        if event.event_type == EventType.SWAP:
            return self._process_swap(event, user)
        if event.event_type == EventType.ADD_LIQUIDITY:
            return self._process_add_liquidity(event, user)
        if event.event_type == EventType.REMOVE_LIQUIDITY:
            return self._process_remove_liquidity(event, user)
        if event.event_type == EventType.ARBITRAGE:
            return self._process_arbitrage(event, user)
        raise InvalidEventError(f"Unsupported event type: {event.event_type}")

    def _process_swap(self, event: Event, user: User) -> EventRecord:
        """处理兑换事件：校验用户余额、调用 AMMEngine，并更新钱包。"""
        direction = str(event.payload.get("direction", ""))
        amount_in = float(event.payload.get("amount_in", 0.0))
        amm = AMMEngine(self.pool)
        # 先保存事件前状态，再执行 AMM 状态变更；这些 before/after 字段用于 CSV 复盘和画图。
        reserve_x_before = self.pool.reserve_x
        reserve_y_before = self.pool.reserve_y
        invariant_before = self.pool.invariant
        wallet_x_before = user.balance_x
        wallet_y_before = user.balance_y
        lp_shares_before = user.lp_shares

        if direction == "x_to_y":
            if user.balance_x < amount_in:
                raise InsufficientBalanceError("User has insufficient Token X")
            swap_result = amm.swap(direction, amount_in)
            user.balance_x -= amount_in
            user.balance_y += swap_result.amount_out
        elif direction == "y_to_x":
            if user.balance_y < amount_in:
                raise InsufficientBalanceError("User has insufficient Token Y")
            swap_result = amm.swap(direction, amount_in)
            user.balance_y -= amount_in
            user.balance_x += swap_result.amount_out
        else:
            raise InvalidEventError("Swap direction must be x_to_y or y_to_x")

        spot_price = self.pool.spot_price

        return self._build_record(
            event=event,
            user_id=user.user_id,
            event_type=event.event_type.value,
            direction=direction,
            amount_in=amount_in,
            amount_out=swap_result.amount_out,
            fee=swap_result.fee,
            spot_price=spot_price,
            execution_price=swap_result.execution_price,
            slippage_pct=swap_result.slippage_pct,
            reserve_x_before=reserve_x_before,
            reserve_y_before=reserve_y_before,
            wallet_x_before=wallet_x_before,
            wallet_y_before=wallet_y_before,
            wallet_x_after=user.balance_x,
            wallet_y_after=user.balance_y,
            lp_shares_before=lp_shares_before,
            lp_shares_after=user.lp_shares,
            amount_x_delta=user.balance_x - wallet_x_before,
            amount_y_delta=user.balance_y - wallet_y_before,
            lp_shares_delta=0.0,
            effective_amount_in=swap_result.effective_amount_in,
            theoretical_price=swap_result.theoretical_price,
            spot_price_before=swap_result.spot_price_before,
            invariant_before=invariant_before,
            invariant_after=self.pool.invariant,
        )

    def _process_add_liquidity(self, event: Event, user: User) -> EventRecord:
        """处理添加流动性事件：按池内比例消耗用户资产并增加 LP 份额。"""
        amount_x = float(event.payload.get("amount_x", 0.0))
        amount_y = float(event.payload.get("amount_y", 0.0))
        if user.balance_x < amount_x or user.balance_y < amount_y:
            raise InsufficientBalanceError("User has insufficient balance for liquidity provision")

        # 流动性事件也记录钱包和池子的前后状态，避免把 amount_in/amount_out 解释成交易成交量。
        reserve_x_before = self.pool.reserve_x
        reserve_y_before = self.pool.reserve_y
        invariant_before = self.pool.invariant
        wallet_x_before = user.balance_x
        wallet_y_before = user.balance_y
        lp_shares_before = user.lp_shares
        liquidity = LiquidityManager(self.pool).add_liquidity(amount_x, amount_y)
        user.balance_x -= liquidity.consumed_x
        user.balance_y -= liquidity.consumed_y
        user.lp_shares += liquidity.minted_shares

        return self._build_record(
            event=event,
            user_id=user.user_id,
            event_type=event.event_type.value,
            amount_in=liquidity.consumed_x,
            amount_out=liquidity.consumed_y,
            fee=0.0,
            spot_price=self.pool.spot_price,
            reserve_x_before=reserve_x_before,
            reserve_y_before=reserve_y_before,
            wallet_x_before=wallet_x_before,
            wallet_y_before=wallet_y_before,
            wallet_x_after=user.balance_x,
            wallet_y_after=user.balance_y,
            lp_shares_before=lp_shares_before,
            lp_shares_after=user.lp_shares,
            amount_x_delta=-liquidity.consumed_x,
            amount_y_delta=-liquidity.consumed_y,
            lp_shares_delta=liquidity.minted_shares,
            spot_price_before=reserve_y_before / reserve_x_before if reserve_x_before > 0 else float("inf"),
            invariant_before=invariant_before,
            invariant_after=self.pool.invariant,
        )

    def _process_remove_liquidity(self, event: Event, user: User) -> EventRecord:
        """处理移除流动性事件：销毁用户 LP 份额并赎回双边资产。"""
        lp_share = float(event.payload.get("lp_share", 0.0))
        if user.lp_shares < lp_share:
            raise InsufficientLiquidityError("User does not own enough LP shares")

        reserve_x_before = self.pool.reserve_x
        reserve_y_before = self.pool.reserve_y
        invariant_before = self.pool.invariant
        wallet_x_before = user.balance_x
        wallet_y_before = user.balance_y
        lp_shares_before = user.lp_shares
        liquidity = LiquidityManager(self.pool).remove_liquidity(lp_share)
        user.lp_shares -= liquidity.burned_shares
        user.balance_x += liquidity.amount_x
        user.balance_y += liquidity.amount_y

        return self._build_record(
            event=event,
            user_id=user.user_id,
            event_type=event.event_type.value,
            amount_in=lp_share,
            amount_out=liquidity.amount_x + liquidity.amount_y,
            fee=0.0,
            spot_price=self.pool.spot_price,
            reserve_x_before=reserve_x_before,
            reserve_y_before=reserve_y_before,
            wallet_x_before=wallet_x_before,
            wallet_y_before=wallet_y_before,
            wallet_x_after=user.balance_x,
            wallet_y_after=user.balance_y,
            lp_shares_before=lp_shares_before,
            lp_shares_after=user.lp_shares,
            amount_x_delta=liquidity.amount_x,
            amount_y_delta=liquidity.amount_y,
            lp_shares_delta=-liquidity.burned_shares,
            spot_price_before=reserve_y_before / reserve_x_before if reserve_x_before > 0 else float("inf"),
            invariant_before=invariant_before,
            invariant_after=self.pool.invariant,
        )

    def _process_arbitrage(self, event: Event, user: User) -> EventRecord:
        """处理套利事件：先报价和校验余额，再更新池子与套利者钱包。"""
        market_price = float(event.payload.get("market_price", 0.0))
        raw_max_amount = event.payload.get("max_amount")
        max_amount = float(raw_max_amount) if raw_max_amount is not None else None

        reserve_x_before = self.pool.reserve_x
        reserve_y_before = self.pool.reserve_y
        invariant_before = self.pool.invariant
        wallet_x_before = user.balance_x
        wallet_y_before = user.balance_y
        lp_shares_before = user.lp_shares

        arbitrage = ArbitrageEngine(self.pool)
        quote = arbitrage.quote(market_price, max_amount)

        amount_x_delta = 0.0
        amount_y_delta = 0.0
        if quote.arbitrage_executed:
            if quote.direction == "x_to_y":
                if user.balance_x < quote.amount_in:
                    raise InsufficientBalanceError("Arbitrageur has insufficient Token X for arbitrage")
                result = arbitrage.execute_arbitrage(market_price, max_amount)
                user.balance_x -= result.amount_in
                user.balance_y += result.amount_out
                amount_x_delta = -result.amount_in
                amount_y_delta = result.amount_out
            elif quote.direction == "y_to_x":
                if user.balance_y < quote.amount_in:
                    raise InsufficientBalanceError("Arbitrageur has insufficient Token Y for arbitrage")
                result = arbitrage.execute_arbitrage(market_price, max_amount)
                user.balance_y -= result.amount_in
                user.balance_x += result.amount_out
                amount_x_delta = result.amount_out
                amount_y_delta = -result.amount_in
            else:
                raise InvalidEventError(f"Unsupported arbitrage direction: {quote.direction}")
        else:
            result = quote

        return self._build_record(
            event=event,
            user_id=user.user_id,
            event_type=event.event_type.value,
            direction=result.direction,
            amount_in=result.amount_in,
            amount_out=result.amount_out,
            fee=result.fee,
            spot_price=self.pool.spot_price,
            execution_price=result.execution_price if result.arbitrage_executed else None,
            slippage_pct=result.slippage_pct,
            reserve_x_before=reserve_x_before,
            reserve_y_before=reserve_y_before,
            wallet_x_before=wallet_x_before,
            wallet_y_before=wallet_y_before,
            wallet_x_after=user.balance_x,
            wallet_y_after=user.balance_y,
            lp_shares_before=lp_shares_before,
            lp_shares_after=user.lp_shares,
            amount_x_delta=amount_x_delta,
            amount_y_delta=amount_y_delta,
            lp_shares_delta=0.0,
            effective_amount_in=result.amount_in - result.fee if result.arbitrage_executed else None,
            theoretical_price=result.market_price,
            market_price=result.market_price,
            arbitrage_profit=result.profit,
            arbitrage_executed=result.arbitrage_executed,
            spot_price_before=result.spot_price_before,
            invariant_before=invariant_before,
            invariant_after=self.pool.invariant,
        )

    def _build_record(
        self,
        *,
        event: Event,
        user_id: str,
        event_type: str,
        direction: str = "",
        amount_in: float | None = None,
        amount_out: float | None = None,
        fee: float | None = None,
        spot_price: float | None = None,
        execution_price: float | None = None,
        slippage_pct: float | None = None,
        reserve_x_before: float | None = None,
        reserve_y_before: float | None = None,
        wallet_x_before: float | None = None,
        wallet_y_before: float | None = None,
        wallet_x_after: float | None = None,
        wallet_y_after: float | None = None,
        lp_shares_before: float | None = None,
        lp_shares_after: float | None = None,
        amount_x_delta: float | None = None,
        amount_y_delta: float | None = None,
        lp_shares_delta: float | None = None,
        effective_amount_in: float | None = None,
        theoretical_price: float | None = None,
        market_price: float | None = None,
        arbitrage_profit: float | None = None,
        arbitrage_executed: bool | None = None,
        spot_price_before: float | None = None,
        invariant_before: float | None = None,
        invariant_after: float | None = None,
    ) -> EventRecord:
        """统一构造事件记录，确保各种事件拥有一致的日志字段。"""
        return EventRecord(
            event_id=event.event_id,
            timestamp=event.timestamp,
            user_id=user_id,
            event_type=event_type,
            direction=direction,
            amount_in=amount_in,
            amount_out=amount_out,
            fee=fee,
            reserve_x=self.pool.reserve_x,
            reserve_y=self.pool.reserve_y,
            spot_price=spot_price,
            execution_price=execution_price,
            slippage_pct=slippage_pct,
            lp_total_shares=self.pool.total_lp_shares,
            reserve_x_before=reserve_x_before,
            reserve_y_before=reserve_y_before,
            reserve_x_after=self.pool.reserve_x,
            reserve_y_after=self.pool.reserve_y,
            wallet_x_before=wallet_x_before,
            wallet_y_before=wallet_y_before,
            wallet_x_after=wallet_x_after,
            wallet_y_after=wallet_y_after,
            lp_shares_before=lp_shares_before,
            lp_shares_after=lp_shares_after,
            amount_x_delta=amount_x_delta,
            amount_y_delta=amount_y_delta,
            lp_shares_delta=lp_shares_delta,
            effective_amount_in=effective_amount_in,
            theoretical_price=theoretical_price,
            market_price=market_price,
            arbitrage_profit=arbitrage_profit,
            arbitrage_executed=arbitrage_executed,
            spot_price_before=spot_price_before,
            invariant_before=invariant_before,
            invariant_after=invariant_after,
        )
