import os
import sys
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pandas as pd
import pytest
from yfinance.data import YfData

from app.services.market_data import (
    get_closes_up_to_now,
    get_current_price,
    get_market_indices,
    get_sector_and_industry,
    get_stock_info,
)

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


WEEK = {"2026-12-18": 80, "2026-12-21": 90, "2026-12-22": 100, "2026-12-23": 104}


def index_at(time, tz="America/New_York"):
    """What a chart says about an index whose last price is from this time."""
    return {"regularMarketPrice": 105, "regularMarketTime": pd.Timestamp(time, tz=tz), "previousClose": 100, "tz": tz}


@contextmanager
def yahoo(quote=None, chart=None, found=(), closes=WEEK):
    """Yahoo answering like this. An exception is raised instead of returned, and a close of None is a missing day."""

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

        def history(self, period, interval="1d", auto_adjust=True, keepna=False):
            asked.append("chart")
            self.history_metadata = {**answer(chart or {})}
            if (period, interval) != ("1d", "1h"):  # other charts name another day's close, or none
                self.history_metadata.pop("previousClose", None)
            days = pd.DatetimeIndex(list(closes), tz=self.history_metadata.get("tz"))
            daily = pd.DataFrame({"Close": list(closes.values())}, index=days, dtype=float)
            if auto_adjust:  # for dividends, which Yahoo's own percentages leave alone
                daily -= 1
            return daily if keepna else daily.dropna()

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


@pytest.mark.parametrize("time", [pd.Timestamp("2026-12-23 11:00", tz="America/New_York"), 1798041600])  # yfinance 1.9 and 1.3
def test_the_closes_end_with_the_current_price(time):
    with yahoo(chart={**index_at("2026-12-23 11:00"), "regularMarketTime": time}) as asked:
        assert get_closes_up_to_now("^GSPC") == [80, 90, 100, 105]
    assert asked == ["chart"]


@pytest.mark.parametrize("missing", [None, 0])
@pytest.mark.parametrize("quote", [{}, {"regularMarketPrice": 105, "previousClose": 100}])
def test_a_previous_close_that_yahoo_left_out_is_looked_up(quote, missing):
    with yahoo(quote, index_at("2026-12-23 11:00"), closes={**WEEK, "2026-12-22": missing}):
        assert get_closes_up_to_now("^GSPC") == [80, 90, 100, 105]


@pytest.mark.parametrize("missing", [None, 0])
def test_an_earlier_day_that_yahoo_left_out_is_skipped(missing):
    with yahoo(chart=index_at("2026-12-23 11:00"), closes={**WEEK, "2026-12-21": missing}):
        assert get_closes_up_to_now("^GSPC") == [80, 100, 105]


@pytest.mark.parametrize("previous_close, closes", [(15.68, [17.35, 15.68, 16]), (15.69, [17.35, 15.68, 15.69, 16])])
def test_an_empty_day_is_a_holiday_if_the_previous_close_is_known_already(previous_close, closes):
    vix = {"2026-12-23": 17.350000381, "2026-12-24": 15.680000305, "2026-12-25": None}
    with yahoo(chart={**index_at("2026-12-28 11:00"), "regularMarketPrice": 16, "previousClose": previous_close}, closes=vix):
        assert get_closes_up_to_now("^VIX") == pytest.approx(closes)


@pytest.mark.parametrize("today", [{}, {"2026-12-23": None}, {"2026-12-23": 104, "2026-12-24": 104}])
def test_the_last_price_decides_the_day_and_not_the_last_close(today):
    until_tuesday = dict(list(WEEK.items())[:3])
    with yahoo(chart=index_at("2026-12-23 16:31"), closes={**until_tuesday, **today}):
        assert get_closes_up_to_now("^GSPC") == [80, 90, 100, 105]


def test_the_day_is_that_of_the_exchange():
    with yahoo(chart=index_at("2026-12-23 09:05", tz="Asia/Tokyo")):  # where a day starts before it does in UTC
        assert get_closes_up_to_now("^N225") == [80, 90, 100, 105]


def test_the_indices_show_the_change_of_the_day():
    with yahoo(chart=index_at("2026-12-23 11:00"), closes={**WEEK, "2026-12-22": None}):
        indices = get_market_indices()

    assert [i["symbol"] for i in indices] == ["^GSPC", "^IXIC", "^DJI", "^VIX"]
    assert indices[0] == {"symbol": "^GSPC", "name": "S&P 500", "value": 105, "change_pct": 5.0, "sparkline": [80, 90, 100, 105]}


@pytest.mark.parametrize("quote", [None, {"regularMarketPrice": 105, "previousClose": None}])
def test_an_index_is_left_out_rather_than_shown_with_a_wrong_change(quote):
    chart = {**index_at("2026-12-23 11:00"), "previousClose": None}
    with yahoo(quote, chart, closes={**WEEK, "2026-12-22": None}):
        assert get_market_indices() == []


def test_one_failing_index_does_not_hide_the_others():
    answers = [[90, 100, 105], RuntimeError("no connection"), [20, 10, 9], KeyError("previousClose")]
    with patch("app.services.market_data.get_closes_up_to_now", side_effect=answers):
        assert [(i["name"], i["change_pct"]) for i in get_market_indices()] == [("S&P 500", 5.0), ("DOW", -10.0)]
