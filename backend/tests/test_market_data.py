import os
import sys
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from yfinance.data import YfData

from app.services.market_data import get_current_price, get_sector_and_industry, get_stock_info

CHART = {
    "regularMarketPrice": 11.0,
    "previousClose": 10.0,
    "longName": "Ford Motor Company",
    "currency": "TRY",
    "fiftyTwoWeekHigh": 15.0,
}

FORD = {"symbol": "F", "longname": "Ford Motor Company", "sector": "Consumer Cyclical", "industry": "Auto Manufacturers"}
OTHER = {"symbol": "FORD", "longname": "Forward Industries, Inc.", "sector": "Technology", "industry": "Footwear"}

REFUSED = [{}, None, {"currentPrice": None, "longName": None, "previousClose": None}, RuntimeError("Too Many Requests")]


@contextmanager
def yahoo(quote=None, chart=None, found=()):
    """Yahoo answering like this. An exception is raised instead of returned."""

    def answer(value):
        if isinstance(value, Exception):
            raise value
        return value

    class Ticker:
        def __init__(self, ticker):
            self.history_metadata = {}

        @property
        def info(self):
            asked.append("quote")
            return answer(quote)

        def history(self, period, interval):
            asked.append("chart")
            self.history_metadata = {**answer(chart or {})}
            if (period, interval) != ("1d", "1h"):  # other charts name another day's close, or none
                self.history_metadata.pop("previousClose", None)

    def search(ticker, **options):
        asked.append("search")
        return SimpleNamespace(quotes=list(answer(found)))

    asked = []
    with patch.multiple("app.services.market_data.yf", Ticker=Ticker, Search=MagicMock(side_effect=search)):
        yield asked


def test_the_quote_is_used_when_yahoo_gives_one():
    with yahoo({"currentPrice": 12.5}, CHART) as asked:
        assert get_current_price("F") == 12.5
    assert asked == ["quote"]

    with yahoo({"regularMarketPrice": 12.0}, CHART):
        assert get_current_price("F") == 12.0


@pytest.mark.parametrize("quote", REFUSED)
def test_a_chart_gives_the_price_when_the_quote_is_refused(quote):
    with yahoo(quote, CHART):
        assert get_current_price("F") == 11.0


@pytest.mark.parametrize("chart", [{}, RuntimeError("no connection")])
def test_an_unknown_ticker_has_no_price(chart):
    with yahoo({}, chart):
        assert get_current_price("NOPE") is None


def test_stock_info_needs_only_the_quote_when_yahoo_gives_one():
    quote = {
        "longName": "Ford Motor Company",
        "sector": "Consumer Cyclical",
        "industry": "Auto Manufacturers",
        "currentPrice": 12.5,
        "previousClose": 12.0,
        "marketCap": 50_000,
    }
    with yahoo(quote, CHART, [OTHER]) as asked:
        info = get_stock_info("f")

    assert (info["ticker"], info["name"]) == ("F", "Ford Motor Company")
    assert (info["sector"], info["industry"]) == ("Consumer Cyclical", "Auto Manufacturers")
    assert (info["current_price"], info["previous_close"], info["market_cap"]) == (12.5, 12.0, 50_000)
    assert asked == ["quote"]


@pytest.mark.parametrize("quote", REFUSED)
def test_stock_info_without_a_quote_comes_from_a_chart_and_the_search(quote):
    with yahoo(quote, CHART, [FORD]):
        info = get_stock_info("f")

    assert (info["ticker"], info["name"], info["currency"]) == ("F", "Ford Motor Company", "TRY")
    assert (info["sector"], info["industry"]) == ("Consumer Cyclical", "Auto Manufacturers")
    assert (info["current_price"], info["previous_close"]) == (11.0, 10.0)
    assert (info["fifty_two_week_high"], info["market_cap"]) == (15.0, None)


def test_a_chart_only_adds_what_it_knows():
    fund = {"longName": "Vanguard 500 Index Admiral", "previousClose": 9.0}
    with yahoo(fund, {"regularMarketPrice": 11.0, "previousClose": None}):
        info = get_stock_info("VFIAX")

    assert (info["name"], info["current_price"], info["previous_close"]) == ("Vanguard 500 Index Admiral", 11.0, 9.0)


def test_stock_info_about_an_unknown_ticker_is_empty_but_complete():
    with yahoo():
        info = get_stock_info("nope")

    assert (info["name"], info["sector"], info["industry"], info["currency"]) == ("NOPE", "Unknown", "Unknown", "USD")
    assert info["current_price"] is None


def test_the_sector_is_that_of_exactly_this_ticker():
    with yahoo(found=[OTHER, FORD]):
        assert get_sector_and_industry("f") == ("Consumer Cyclical", "Auto Manufacturers")
    with yahoo(found=[OTHER]):
        assert get_sector_and_industry("F") == ("Unknown", "Unknown")


@pytest.mark.parametrize("found", [[{"symbol": "SPY", "quoteType": "ETF"}], [], RuntimeError("no connection")])
def test_a_fund_or_a_failed_search_leaves_the_sector_unknown(found):
    with yahoo(found=found):
        assert get_sector_and_industry("SPY") == ("Unknown", "Unknown")


def test_the_search_spells_industries_like_the_quote():
    with yahoo(found=[{"symbol": "SAP.DE", "sector": "Technology", "industry": "Software—Application"}]):
        assert get_sector_and_industry("SAP.DE") == ("Technology", "Software - Application")


def test_a_failed_search_is_not_repeated_from_yfinances_cache():
    def answer(quotes):
        return SimpleNamespace(text="", json=lambda: {"quotes": quotes})

    YfData.cache_get.cache_clear()
    with patch.object(YfData, "get", side_effect=[answer([]), answer([FORD])]) as asked:
        sectors = [get_sector_and_industry("F")[0] for _ in range(3)]
    YfData.cache_get.cache_clear()

    assert sectors == ["Unknown", "Consumer Cyclical", "Consumer Cyclical"]
    assert asked.call_count == 2
