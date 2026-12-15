"""测试历史价格回测模块。"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.backtesting import (
    PriceData,
    generate_backtest_events,
    load_price_history,
    load_price_history_from_text,
)


@pytest.mark.parametrize("price, direction", [(1.111, "y_to_x"), (1.089, "x_to_y"), (1.11099, None)])
def test_decimal_threshold(price, direction):
    events = generate_backtest_events([PriceData(0, 1.1), PriceData(1, price)])
    assert [e["direction"] for e in events] == ([direction] if direction else [])


class TestPriceData:
    """测试 PriceData 数据类。"""

    def test_price_data_creation(self) -> None:
        """测试创建价格数据点。"""
        data = PriceData(timestamp=1.0, price_y_per_x=1.5)
        assert data.timestamp == 1.0
        assert data.price_y_per_x == 1.5


class TestLoadPriceHistory:
    """测试加载历史价格数据。"""

    def test_load_valid_csv(self, tmp_path: Path) -> None:
        """测试加载有效的 CSV 文件。"""
        csv_content = "timestamp,price_y_per_x\n0,1.0\n1,1.1\n2,1.2\n"
        csv_file = tmp_path / "prices.csv"
        csv_file.write_text(csv_content)

        data = load_price_history(csv_file)
        assert len(data) == 3
        assert data[0].timestamp == 0.0
        assert data[0].price_y_per_x == 1.0
        assert data[2].price_y_per_x == 1.2

    def test_load_csv_sorted_by_timestamp(self, tmp_path: Path) -> None:
        """测试数据按时间戳排序。"""
        csv_content = "timestamp,price_y_per_x\n5,1.5\n1,1.1\n3,1.3\n"
        csv_file = tmp_path / "prices.csv"
        csv_file.write_text(csv_content)

        data = load_price_history(csv_file)
        assert data[0].timestamp == 1.0
        assert data[1].timestamp == 3.0
        assert data[2].timestamp == 5.0

    def test_load_missing_file_raises_error(self) -> None:
        """测试加载不存在的文件抛出错误。"""
        with pytest.raises(FileNotFoundError):
            load_price_history("nonexistent.csv")

    def test_load_from_text_without_writing_file(self) -> None:
        """测试从内存文本加载 CSV，供 Web 上传入口使用。"""
        data = load_price_history_from_text("timestamp,price_y_per_x\n0,1.0\n1,1.2\n")

        assert len(data) == 2
        assert data[1].timestamp == 1.0
        assert data[1].price_y_per_x == 1.2

    def test_load_rejects_missing_required_columns(self, tmp_path: Path) -> None:
        """测试 CSV 缺少必要列时抛出清晰错误。"""
        csv_file = tmp_path / "prices.csv"
        csv_file.write_text("time,price\n0,1.0\n")

        with pytest.raises(ValueError, match="timestamp and price_y_per_x"):
            load_price_history(csv_file)

    def test_load_rejects_non_numeric_values(self, tmp_path: Path) -> None:
        """测试非数字价格输入会被拒绝。"""
        csv_file = tmp_path / "prices.csv"
        csv_file.write_text("timestamp,price_y_per_x\n0,not-a-number\n")

        with pytest.raises(ValueError, match="Invalid numeric value"):
            load_price_history(csv_file)

    def test_load_rejects_non_positive_prices(self, tmp_path: Path) -> None:
        """测试零价格和负价格不会进入回测计算。"""
        csv_file = tmp_path / "prices.csv"
        csv_file.write_text("timestamp,price_y_per_x\n0,0\n1,1.0\n")

        with pytest.raises(ValueError, match="must be positive"):
            load_price_history(csv_file)


class TestGenerateBacktestEvents:
    """测试生成回测交易事件。"""

    def test_generate_events_with_price_increase(self) -> None:
        """测试价格上涨时生成买入事件。"""
        prices = [
            PriceData(timestamp=0.0, price_y_per_x=1.0),
            PriceData(timestamp=1.0, price_y_per_x=1.1),  # +10%
            PriceData(timestamp=2.0, price_y_per_x=1.2),  # +9%
        ]

        events = generate_backtest_events(
            prices,
            trader_id="test_trader",
            volatility_threshold=0.05,
            max_trade_size=50.0,
        )

        assert len(events) == 2
        assert events[0]["event_type"] == "swap"
        assert events[0]["user_id"] == "test_trader"
        assert events[0]["direction"] == "y_to_x"  # 价格上涨，买入X

    def test_generate_events_with_price_decrease(self) -> None:
        """测试价格下跌时生成卖出事件。"""
        prices = [
            PriceData(timestamp=0.0, price_y_per_x=1.2),
            PriceData(timestamp=1.0, price_y_per_x=1.0),  # -17%
            PriceData(timestamp=2.0, price_y_per_x=0.9),  # -10%
        ]

        events = generate_backtest_events(
            prices,
            trader_id="test_trader",
            volatility_threshold=0.05,
            max_trade_size=50.0,
        )

        assert len(events) == 2
        assert events[0]["direction"] == "x_to_y"  # 价格下跌，卖出X

    def test_generate_no_events_below_threshold(self) -> None:
        """测试价格变化低于阈值时不生成事件。"""
        prices = [
            PriceData(timestamp=0.0, price_y_per_x=1.0),
            PriceData(timestamp=1.0, price_y_per_x=1.001),  # +0.1%
            PriceData(timestamp=2.0, price_y_per_x=1.002),  # +0.1%
        ]

        events = generate_backtest_events(
            prices,
            volatility_threshold=0.01,  # 1% threshold
            max_trade_size=50.0,
        )

        assert len(events) == 0

    def test_generate_events_with_single_price_point(self) -> None:
        """测试只有一个价格点时不生成事件。"""
        prices = [PriceData(timestamp=0.0, price_y_per_x=1.0)]

        events = generate_backtest_events(prices)

        assert len(events) == 0
