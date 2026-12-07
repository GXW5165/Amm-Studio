from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, sqrt

from src.domain.pool import Pool
from .engine import AMMEngine


@dataclass(frozen=True)
class ArbitrageResult:
    """套利报价或执行结果。"""

    direction: str
    amount_in: float
    amount_out: float
    fee: float
    profit: float
    execution_price: float
    market_price: float
    slippage_pct: float | None
    reserve_x_before: float
    reserve_y_before: float
    reserve_x_after: float
    reserve_y_after: float
    spot_price_before: float
    spot_price_after: float
    arbitrage_executed: bool


class ArbitrageEngine:
    """Detect and execute AMM arbitrage against an external market price."""

    def __init__(self, pool: Pool) -> None:
        self.pool = pool

    def check_arbitrage_opportunity(self, market_price: float) -> tuple[bool, str, float]:
        """Return whether pool/market price deviation is large enough to trade."""
        if self.pool.reserve_x <= 0 or self.pool.reserve_y <= 0 or not isfinite(market_price) or market_price <= 0:
            return False, "", 0.0

        spot = self.pool.spot_price
        gamma = 1 - self.pool.fee_rate
        # Express the marginal gain in Y per unit of input (X or Y).
        sell_gain = gamma * spot - market_price
        buy_gain = gamma * market_price / spot - 1
        if sell_gain > 0:
            return True, "x_to_y", sell_gain
        if buy_gain > 0:
            return True, "y_to_x", buy_gain
        return False, "", 0.0

    def calculate_arbitrage_amount(self, market_price: float) -> tuple[str, float, float]:
        """Maximize profit at a fixed, frictionless external market price."""
        quote = self.quote(market_price)
        return quote.direction, quote.amount_in, quote.profit

    def quote(self, market_price: float, max_amount: float | None = None) -> ArbitrageResult:
        """Quote a profit-maximizing trade subject to the supplied input cap."""
        has_opportunity, direction, gain = self.check_arbitrage_opportunity(market_price)
        if not has_opportunity:
            return self._empty_result(market_price)
        gamma = 1 - self.pool.fee_rate
        reserve_in = self.pool.reserve_x if direction == "x_to_y" else self.pool.reserve_y
        marginal_gain_ratio = gain / market_price if direction == "x_to_y" else gain
        # Solve marginal revenue = marginal cost. Rationalizing sqrt(1+r)-1
        # preserves precision close to the fee-adjusted no-trade band.
        amount = (reserve_in / gamma) * (marginal_gain_ratio / (sqrt(1 + marginal_gain_ratio) + 1))
        if max_amount is not None:
            amount = min(amount, max_amount)
        if not isfinite(amount) or amount <= 0:
            return self._empty_result(market_price)
        quote = AMMEngine(self.pool).quote(direction, amount)
        if direction == "x_to_y":
            profit = quote.amount_out - amount * market_price
        else:
            profit = quote.amount_out * market_price - amount
        if not isfinite(profit) or profit <= 0:
            return self._empty_result(market_price)
        return ArbitrageResult(
            direction=direction,
            amount_in=amount,
            amount_out=quote.amount_out,
            fee=quote.fee,
            profit=profit,
            execution_price=quote.execution_price,
            market_price=market_price,
            slippage_pct=quote.slippage_pct,
            reserve_x_before=quote.reserve_x_before,
            reserve_y_before=quote.reserve_y_before,
            reserve_x_after=quote.reserve_x_after,
            reserve_y_after=quote.reserve_y_after,
            spot_price_before=quote.spot_price_before,
            spot_price_after=quote.spot_price_after,
            arbitrage_executed=True,
        )

    def execute_arbitrage(self, market_price: float, max_amount: float | None = None) -> ArbitrageResult:
        """Execute arbitrage and update pool reserves."""
        result = self.quote(market_price, max_amount)
        if not result.arbitrage_executed:
            return result
        self.pool.reserve_x = result.reserve_x_after
        self.pool.reserve_y = result.reserve_y_after
        return result

    def _empty_result(self, market_price: float) -> ArbitrageResult:
        return ArbitrageResult(
            direction="",
            amount_in=0.0,
            amount_out=0.0,
            fee=0.0,
            profit=0.0,
            execution_price=0.0,
            market_price=market_price,
            slippage_pct=None,
            reserve_x_before=self.pool.reserve_x,
            reserve_y_before=self.pool.reserve_y,
            reserve_x_after=self.pool.reserve_x,
            reserve_y_after=self.pool.reserve_y,
            spot_price_before=self.pool.spot_price,
            spot_price_after=self.pool.spot_price,
            arbitrage_executed=False,
        )
