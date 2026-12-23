import logging
from typing import Optional

import pandas as pd
import yfinance as yf
from yfinance.data import YfData

logger = logging.getLogger(__name__)

CHART_FIELDS = ("regularMarketPrice", "previousClose", "longName", "currency", "fiftyTwoWeekHigh", "fiftyTwoWeekLow")


def _get_quote(ticker: str) -> dict:
    """Yahoo's quote data.

    Yahoo refuses it to some hosting providers, Render among them, but still sends them charts.
    What a one-day chart says about itself then stands in for the quote. The daily closes would
    not do: Yahoo can leave the latest days out of them.
    """
    stock = yf.Ticker(ticker)
    try:
        quote = stock.info or {}
    except Exception:
        quote = {}
    if quote.get("currentPrice") or quote.get("regularMarketPrice"):
        return quote

    try:
        stock.history(period="1d", interval="1h")  # only an intraday chart has the previous close
        chart = stock.history_metadata
        return {**quote, **{field: chart[field] for field in CHART_FIELDS if chart.get(field) is not None}}
    except Exception as e:
        logger.warning(f"No quote and no chart for {ticker}: {e}")
        return quote


def get_sector_and_industry(ticker: str) -> tuple[str, str]:
    """From Yahoo's search, which needs no access to the quotes either."""
    ticker = ticker.upper()
    try:
        results = yf.Search(ticker, news_count=0, timeout=10).quotes
    except Exception as e:
        logger.warning(f"Could not look up the sector of {ticker}: {e}")
        results = []
    company = next((r for r in results if r.get("symbol") == ticker), {})
    if not company:
        YfData.cache_get.cache_clear()  # yfinance would repeat a failed search's answer until the next restart
    # The search writes "Software—Application" where the quote has "Software - Application".
    return company.get("sector") or "Unknown", (company.get("industry") or "Unknown").replace("—", " - ")


def get_stock_info(ticker: str) -> dict:
    ticker = ticker.upper()
    quote = _get_quote(ticker)
    sector, industry = quote.get("sector"), quote.get("industry", "Unknown")
    if not sector:
        sector, industry = get_sector_and_industry(ticker)
    return {
        "ticker": ticker,
        "name": quote.get("longName") or ticker,
        "sector": sector,
        "industry": industry,
        "currency": quote.get("currency") or "USD",
        "current_price": quote.get("currentPrice") or quote.get("regularMarketPrice"),
        "previous_close": quote.get("previousClose"),
        "market_cap": quote.get("marketCap"),
        "fifty_two_week_high": quote.get("fiftyTwoWeekHigh"),
        "fifty_two_week_low": quote.get("fiftyTwoWeekLow"),
        "avg_volume": quote.get("averageVolume"),
    }


def get_ohlcv(ticker: str, period: str = "6mo", interval: str = "1d") -> pd.DataFrame:
    stock = yf.Ticker(ticker)
    df = stock.history(period=period, interval=interval)
    if df.empty:
        raise ValueError(f"No data found for ticker: {ticker}")
    df.index = pd.to_datetime(df.index)
    df = df[["Open", "High", "Low", "Close", "Volume"]]
    df.columns = ["open", "high", "low", "close", "volume"]
    df = df.dropna()
    return df


def get_current_price(ticker: str) -> Optional[float]:
    quote = _get_quote(ticker)
    return quote.get("currentPrice") or quote.get("regularMarketPrice")


def get_multiple_prices(tickers: list[str]) -> dict[str, Optional[float]]:
    result = {}
    for ticker in tickers:
        result[ticker] = get_current_price(ticker)
    return result


MARKET_INDICES = [
    {"symbol": "^GSPC", "name": "S&P 500"},
    {"symbol": "^IXIC", "name": "NASDAQ"},
    {"symbol": "^DJI", "name": "DOW"},
    {"symbol": "^VIX", "name": "VIX"},
]


def get_market_indices() -> list[dict]:
    """Live snapshot of the major US indices with a 7-day sparkline."""
    results = []
    for index in MARKET_INDICES:
        try:
            df = get_ohlcv(index["symbol"], period="1mo")
            closes = df["close"].tolist()
            if len(closes) < 2:
                continue
            last = closes[-1]
            prev = closes[-2]
            change_pct = ((last - prev) / prev) * 100 if prev else 0.0
            results.append(
                {
                    "symbol": index["symbol"],
                    "name": index["name"],
                    "value": round(last, 2),
                    "change_pct": round(change_pct, 2),
                    "sparkline": [round(c, 2) for c in closes[-7:]],
                }
            )
        except Exception:
            continue
    return results
