import os
import sys
from unittest.mock import MagicMock, PropertyMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pandas as pd
import pytest

from app.services.market_data import get_current_price

DAYS = pd.date_range("2026-01-05", periods=2, tz="America/New_York")
HISTORY = pd.DataFrame({c: [10.0, 11.0] for c in ("Open", "High", "Low", "Close", "Volume")}, index=DAYS)


def price(info, history):
    """The current price when Yahoo answers like this. An exception is raised instead of returned."""

    class Ticker:
        pass

    Ticker.info = PropertyMock(side_effect=info if isinstance(info, Exception) else None, return_value=info)
    Ticker.history = MagicMock(return_value=history)
    with patch("app.services.market_data.yf.Ticker", return_value=Ticker()):
        return get_current_price("AAPL"), Ticker.history.call_count


def test_the_quote_is_used_when_yahoo_gives_one():
    assert price({"currentPrice": 12.5}, HISTORY) == (12.5, 0)
    assert price({"regularMarketPrice": 12.0}, HISTORY) == (12.0, 0)


@pytest.mark.parametrize("info", [{}, {"currentPrice": None}, RuntimeError("Too Many Requests")])
def test_the_last_close_stands_in_for_a_refused_quote(info):
    assert price(info, HISTORY) == (11.0, 1)


def test_an_unknown_ticker_has_no_price():
    assert price({}, pd.DataFrame()) == (None, 1)
