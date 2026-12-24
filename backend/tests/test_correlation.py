import asyncio
import json
import os
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np
import pandas as pd

from app.services.correlation import calculate_correlation_matrix, get_portfolio_correlation


def make_prices(n: int = 100, seed: int = 42, tz: str = "America/New_York") -> pd.Series:
    """Closes of n trading days, dated like Yahoo's: midnight in the exchange's time zone."""
    np.random.seed(seed)
    returns = np.random.randn(n) * 0.01
    prices = 100 * np.cumprod(1 + returns)
    return pd.Series(prices, index=pd.bdate_range("2026-01-05", periods=n, tz=tz))


def abroad(prices: pd.Series, tz: str = "Europe/Istanbul") -> pd.Series:
    """The same closes on the same days, on an exchange in another time zone."""
    return prices.tz_localize(None).tz_localize(tz)


def test_correlation_basic_structure():
    prices = {
        "AAPL": make_prices(100, seed=1),
        "NVDA": make_prices(100, seed=2),
        "TSLA": make_prices(100, seed=3),
    }
    result = calculate_correlation_matrix(prices)
    assert "matrix" in result
    assert "pairs" in result
    assert "tickers" in result
    assert len(result["tickers"]) == 3


def test_correlation_single_ticker_error():
    prices = {"AAPL": make_prices(100)}
    result = calculate_correlation_matrix(prices)
    assert "error" in result


def test_perfect_correlation():
    base = make_prices(100, seed=42)
    prices = {"A": base, "B": base * 1.1}
    result = calculate_correlation_matrix(prices)
    assert result["pairs"][0]["correlation"] > 0.99
    assert result["pairs"][0]["relationship"] == "highly_correlated"


def test_negative_correlation():
    base = make_prices(100, seed=42)
    prices = {"A": base, "B": pd.Series(base.values[::-1], index=base.index)}
    result = calculate_correlation_matrix(prices)
    pair = result["pairs"][0]
    assert pair["correlation"] < 0


def test_correlation_matrix_diagonal():
    prices = {
        "AAPL": make_prices(100, seed=1),
        "NVDA": make_prices(100, seed=2),
    }
    result = calculate_correlation_matrix(prices)
    assert result["matrix"]["AAPL"]["AAPL"] == 1.0
    assert result["matrix"]["NVDA"]["NVDA"] == 1.0


def test_correlation_pair_count():
    prices = {
        "A": make_prices(100, seed=1),
        "B": make_prices(100, seed=2),
        "C": make_prices(100, seed=3),
        "D": make_prices(100, seed=4),
    }
    result = calculate_correlation_matrix(prices)
    assert len(result["pairs"]) == 6


def test_correlation_range():
    prices = {
        "AAPL": make_prices(100, seed=1),
        "NVDA": make_prices(100, seed=2),
        "TSLA": make_prices(100, seed=3),
    }
    result = calculate_correlation_matrix(prices)
    for pair in result["pairs"]:
        assert -1.0 <= pair["correlation"] <= 1.0


def test_high_correlation_warning():
    base = make_prices(100, seed=42)
    prices = {"A": base, "B": base * 1.001}
    result = calculate_correlation_matrix(prices)
    assert result["warning"] is not None
    assert len(result["high_correlation_pairs"]) > 0


def test_exchanges_in_different_time_zones_are_compared_day_by_day():
    base = make_prices(100, seed=42)
    result = calculate_correlation_matrix({"AAPL": base, "THYAO.IS": abroad(base * 2)})
    assert result["matrix"]["AAPL"]["THYAO.IS"] == 1.0
    assert result["data_points"] == 99


def test_a_holiday_of_one_exchange_does_not_blur_the_comparison():
    base = make_prices(100, seed=42)
    closed_for_a_week = abroad(base).drop(abroad(base).index[30:35])
    result = calculate_correlation_matrix({"AAPL": base, "THYAO.IS": closed_for_a_week})
    # The return after the holiday spans the same days for both, so nothing is lost.
    assert result["matrix"]["THYAO.IS"]["AAPL"] == 1.0
    assert result["data_points"] == 94


def test_a_pair_does_not_depend_on_the_rest_of_the_portfolio():
    pair = {"AAPL": make_prices(100, seed=1), "NVDA": make_prices(100, seed=2)}
    with_holidays = abroad(make_prices(100, seed=3)).drop(abroad(make_prices(100)).index[10:20])
    new_listing = make_prices(100, seed=4).tail(25)
    alone = calculate_correlation_matrix(pair)["matrix"]["AAPL"]["NVDA"]
    result = calculate_correlation_matrix(pair | {"THYAO.IS": with_holidays, "NEW": new_listing})
    assert result["matrix"]["AAPL"]["NVDA"] == alone
    assert result["data_points"] == 24  # of the new listing


def test_a_stock_that_cannot_be_compared_leaves_the_others_alone():
    prices = {
        "AAPL": make_prices(100, seed=1),
        "NVDA": make_prices(100, seed=2),
        "LISTED_LAST_WEEK": make_prices(100, seed=3).tail(5),
        "SUSPENDED": pd.Series(10.0, index=make_prices(100).index),
    }
    result = calculate_correlation_matrix(prices)
    assert result["tickers"] == list(prices)
    assert result["matrix"]["AAPL"]["NVDA"] is not None
    for stock in ("LISTED_LAST_WEEK", "SUSPENDED"):
        assert [result["matrix"][stock][other] for other in ("AAPL", "NVDA")] == [None, None]
        assert result["matrix"]["AAPL"][stock] is None
    assert len(result["pairs"]) == 1
    json.dumps(result, allow_nan=False)  # the browser cannot read NaN


def test_too_few_common_days_are_an_error():
    prices = make_prices(100, seed=1)
    result = calculate_correlation_matrix({"OLD": prices.head(40), "NEW": prices.tail(70)})
    assert "too few common trading days" in result["error"]


def test_a_price_that_never_moves_is_an_error_when_there_is_nothing_else():
    prices = make_prices(100, seed=1)
    result = calculate_correlation_matrix({"AAPL": prices, "VMFXX": pd.Series(1.0, index=prices.index)})
    assert "a price that did not move" in result["error"]


def test_the_note_on_closing_times():
    base = make_prices(100, seed=42)
    every_day = pd.Series(range(1, 141), index=pd.date_range("2026-01-05", periods=140, tz="UTC"), dtype=float)
    series = {
        "crypto": every_day ** 1.1,
        "New York": base,
        "Toronto": abroad(base, "America/Toronto"),
        "London": abroad(base, "Europe/London"),
        "Frankfurt": abroad(base, "Europe/Berlin"),
        "Istanbul": abroad(base, "Europe/Istanbul"),
        "Tokyo": abroad(base, "Asia/Tokyo"),
    }

    def has_note(a: str, b: str) -> bool:
        note = calculate_correlation_matrix({a: series[a], b: series[b]})["note"]
        assert note is None or "close hours apart" in note
        return note is not None

    for a, b in (("New York", "London"), ("New York", "Istanbul"), ("New York", "Tokyo"), ("Istanbul", "crypto")):
        assert has_note(a, b), (a, b)
    for a, b in (("New York", "Toronto"), ("London", "Frankfurt"), ("Frankfurt", "Istanbul"), ("New York", "crypto")):
        assert not has_note(a, b), (a, b)


def correlation_of(tickers: list[str], prices: dict[str, pd.Series]) -> tuple[dict, list[str]]:
    """What the portfolio with these positions gets, and which prices were asked for."""
    asked = []

    def get_ohlcv(ticker, period):
        asked.append(ticker)
        return pd.DataFrame({"close": prices[ticker]})  # KeyError, like a ticker Yahoo does not know

    db = MagicMock()
    db.execute = AsyncMock()
    db.execute.return_value = MagicMock()
    db.execute.return_value.scalars.return_value.all.return_value = [SimpleNamespace(ticker=t) for t in tickers]
    with patch("app.services.market_data.get_ohlcv", side_effect=get_ohlcv):
        return asyncio.run(get_portfolio_correlation(1, db)), asked


def test_portfolio_with_stocks_from_two_countries():
    prices = {"AAPL": make_prices(100, seed=1), "THYAO.IS": abroad(make_prices(100, seed=2))}
    result, _ = correlation_of(["AAPL", "THYAO.IS"], prices)
    assert "error" not in result
    assert -1 <= result["matrix"]["AAPL"]["THYAO.IS"] <= 1
    assert result["failed_tickers"] == []


def test_portfolio_names_the_stocks_without_prices():
    prices = {"AAPL": make_prices(100, seed=1), "NVDA": make_prices(100, seed=2)}
    result, _ = correlation_of(["AAPL", "NVDA", "GONE"], prices)
    assert result["tickers"] == ["AAPL", "NVDA"]
    assert result["failed_tickers"] == ["GONE"]

    result, _ = correlation_of(["AAPL", "GONE"], prices)
    assert result["error"] == "Could not load the prices of GONE"


def test_the_same_stock_twice_is_one_stock():
    prices = {"AAPL": make_prices(100, seed=1), "NVDA": make_prices(100, seed=2)}
    result, asked = correlation_of(["AAPL", "NVDA", "AAPL"], prices)
    assert result["tickers"] == ["AAPL", "NVDA"]
    assert sorted(asked) == ["AAPL", "NVDA"]

    result, asked = correlation_of(["AAPL", "AAPL"], prices)
    assert result["error"] == "Need at least 2 different stocks for correlation analysis"
    assert asked == []


if __name__ == "__main__":
    tests = [
        test_correlation_basic_structure,
        test_correlation_single_ticker_error,
        test_perfect_correlation,
        test_negative_correlation,
        test_correlation_matrix_diagonal,
        test_correlation_pair_count,
        test_correlation_range,
        test_high_correlation_warning,
        test_exchanges_in_different_time_zones_are_compared_day_by_day,
        test_a_holiday_of_one_exchange_does_not_blur_the_comparison,
        test_a_pair_does_not_depend_on_the_rest_of_the_portfolio,
        test_a_stock_that_cannot_be_compared_leaves_the_others_alone,
        test_too_few_common_days_are_an_error,
        test_a_price_that_never_moves_is_an_error_when_there_is_nothing_else,
        test_the_note_on_closing_times,
        test_portfolio_with_stocks_from_two_countries,
        test_portfolio_names_the_stocks_without_prices,
        test_the_same_stock_twice_is_one_stock,
    ]
    for test in tests:
        try:
            test()
            print(f"PASS — {test.__name__}")
        except AssertionError as e:
            print(f"FAIL — {test.__name__}: {e}")
