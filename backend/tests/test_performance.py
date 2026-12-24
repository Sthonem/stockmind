import asyncio
import os
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.performance import (
    calculate_position_performance,
    calculate_value_history,
    get_portfolio_value_history,
)


def test_profitable_position():
    result = calculate_position_performance(
        ticker="AAPL",
        shares=10,
        avg_buy_price=150.0,
        current_price=180.0,
    )
    assert result["unrealized_pnl"] == 300.0
    assert result["unrealized_pnl_pct"] == 20.0
    assert result["is_profitable"] is True
    assert result["cost_basis"] == 1500.0
    assert result["current_value"] == 1800.0


def test_losing_position():
    result = calculate_position_performance(
        ticker="TSLA",
        shares=5,
        avg_buy_price=300.0,
        current_price=240.0,
    )
    assert result["unrealized_pnl"] == -300.0
    assert result["unrealized_pnl_pct"] == -20.0
    assert result["is_profitable"] is False


def test_breakeven_position():
    result = calculate_position_performance(
        ticker="NVDA",
        shares=2,
        avg_buy_price=500.0,
        current_price=500.0,
    )
    assert result["unrealized_pnl"] == 0.0
    assert result["unrealized_pnl_pct"] == 0.0


def test_position_values():
    result = calculate_position_performance(
        ticker="MSFT",
        shares=8,
        avg_buy_price=400.0,
        current_price=440.0,
    )
    assert result["cost_basis"] == 3200.0
    assert result["current_value"] == 3520.0
    assert result["shares"] == 8


def test_fractional_shares():
    result = calculate_position_performance(
        ticker="GOOGL",
        shares=2.5,
        avg_buy_price=200.0,
        current_price=220.0,
    )
    assert result["cost_basis"] == 500.0
    assert result["current_value"] == 550.0
    assert result["unrealized_pnl"] == 50.0


def test_pnl_percentage_accuracy():
    result = calculate_position_performance(
        ticker="AAPL",
        shares=1,
        avg_buy_price=100.0,
        current_price=115.0,
    )
    assert result["unrealized_pnl_pct"] == 15.0


def test_value_history_multiplies_current_shares_by_each_close():
    days = pd.date_range("2026-01-05", periods=3, tz="America/New_York")
    closes = {"AAPL": pd.Series([10.0, 11.0, 12.0], index=days), "KO": pd.Series([5.0, 5.0, 4.0], index=days)}

    result = calculate_value_history(closes, {"AAPL": 2, "KO": 10})

    assert result["history"] == [
        {"date": "2026-01-05", "value": 70.0},
        {"date": "2026-01-06", "value": 72.0},
        {"date": "2026-01-07", "value": 64.0},
    ]
    assert result["recent_closes"] == {"AAPL": [10.0, 11.0, 12.0], "KO": [5.0, 5.0, 4.0]}


def test_value_history_lines_up_exchanges_in_different_time_zones():
    new_york = pd.date_range("2026-01-05", periods=3, tz="America/New_York")
    istanbul = pd.date_range("2026-01-05", periods=3, tz="Europe/Istanbul").delete(1)  # a local holiday
    closes = {"AAPL": pd.Series([10.0, 11.0, 12.0], index=new_york), "THYAO.IS": pd.Series([1.0, 3.0], index=istanbul)}

    history = calculate_value_history(closes, {"AAPL": 1, "THYAO.IS": 1})["history"]

    assert [(p["date"], p["value"]) for p in history] == [("2026-01-05", 11.0), ("2026-01-06", 12.0), ("2026-01-07", 15.0)]


def test_value_history_tries_a_failed_ticker_once_more():
    days = pd.date_range("2026-01-05", periods=2, tz="America/New_York")
    calls = []

    def get_ohlcv(ticker, period):
        calls.append(ticker)
        if ticker == "GONE" or (ticker == "KO" and calls.count("KO") == 1):
            raise ValueError("database is locked")
        return pd.DataFrame({"close": [10.0, 11.0]}, index=days)

    positions = [SimpleNamespace(ticker=t, shares=1.0) for t in ("AAPL", "KO", "GONE")]
    db = MagicMock()
    db.execute = AsyncMock()
    db.execute.return_value = MagicMock()
    db.execute.return_value.scalars.return_value.all.return_value = positions

    with patch("app.services.market_data.get_ohlcv", side_effect=get_ohlcv):
        result = asyncio.run(get_portfolio_value_history(1, db))

    assert [point["value"] for point in result["history"]] == [20.0, 22.0]  # AAPL and KO
    assert result["failed_tickers"] == ["GONE"]
    assert sorted(calls) == ["AAPL", "GONE", "GONE", "KO", "KO"]


if __name__ == "__main__":
    tests = [
        test_profitable_position,
        test_losing_position,
        test_breakeven_position,
        test_position_values,
        test_fractional_shares,
        test_pnl_percentage_accuracy,
        test_value_history_multiplies_current_shares_by_each_close,
        test_value_history_lines_up_exchanges_in_different_time_zones,
        test_value_history_tries_a_failed_ticker_once_more,
    ]
    for test in tests:
        try:
            test()
            print(f"PASS — {test.__name__}")
        except AssertionError as e:
            print(f"FAIL — {test.__name__}: {e}")
