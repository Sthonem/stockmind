from itertools import combinations

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.portfolio import Position
from app.services.market_data import get_closes, line_up_by_day

MIN_COMMON_DAYS = 20
HOURS_APART_NOTE = (
    "These exchanges close hours apart, so what moves one market can reach another only the next day. "
    "Daily figures then understate how closely the stocks move together."
)


def _closing_hour(closes: pd.Series) -> float:
    """Roughly when the day of a ticker ends, in UTC: stocks at about 5 p.m. of their exchange, crypto at midnight."""
    is_crypto = (closes.index.day_of_week == 5).mean() > 0.1  # one day in seven is a Saturday
    return (24 if is_crypto else 17) - closes.index[-1].utcoffset().total_seconds() / 3600


def _close_hours_apart(closes: dict[str, pd.Series]) -> bool:
    hours = [_closing_hour(series) for series in closes.values()]
    return max(hours) - min(hours) > 3


def calculate_correlation_matrix(prices_dict: dict[str, pd.Series]) -> dict:
    if len(prices_dict) < 2:
        return {"error": "Need at least 2 different stocks for correlation analysis"}

    tickers = list(prices_dict)
    by_day = line_up_by_day(prices_dict)
    # None stays where a pair has too few common days, or a price that did not move, like that of a money-market fund.
    matrix = {ticker: {other: 1.0 if other == ticker else None for other in tickers} for ticker in tickers}
    pairs = []
    for t1, t2 in combinations(tickers, 2):
        # Only days on which both were traded, so that every return spans the same days for both.
        common = by_day[[t1, t2]].dropna()
        if len(common) < MIN_COMMON_DAYS:
            continue
        returns = common.pct_change().dropna()
        corr_value = returns[t1].corr(returns[t2])
        if pd.isna(corr_value):
            continue
        matrix[t1][t2] = matrix[t2][t1] = round(float(corr_value), 3)

        if corr_value >= 0.8:
            relationship = "highly_correlated"
            risk_note = "High overlap — these positions move together, reducing diversification benefit"
        elif corr_value >= 0.5:
            relationship = "moderately_correlated"
            risk_note = "Moderate overlap — some diversification benefit"
        elif corr_value >= 0.2:
            relationship = "weakly_correlated"
            risk_note = "Good diversification — positions are mostly independent"
        elif corr_value >= -0.2:
            relationship = "uncorrelated"
            risk_note = "Excellent diversification — positions are independent"
        else:
            relationship = "negatively_correlated"
            risk_note = "Natural hedge — positions tend to move in opposite directions"

        pairs.append(
            {
                "ticker_1": t1,
                "ticker_2": t2,
                "correlation": round(float(corr_value), 3),
                "relationship": relationship,
                "risk_note": risk_note,
                "data_points": len(returns),
            }
        )

    if not pairs:
        return {"error": "These stocks cannot be compared: too few common trading days, or a price that did not move"}

    pairs_sorted = sorted(pairs, key=lambda x: abs(x["correlation"]), reverse=True)

    high_corr_pairs = [p for p in pairs if p["correlation"] >= 0.8]
    avg_correlation = np.mean([p["correlation"] for p in pairs])

    return {
        "tickers": tickers,
        "matrix": matrix,
        "pairs": pairs_sorted,
        "high_correlation_pairs": high_corr_pairs,
        "average_correlation": round(float(avg_correlation), 3),
        "data_points": min(p["data_points"] for p in pairs),
        "warning": "High correlation detected between some positions"
        if high_corr_pairs
        else None,
        "note": HOURS_APART_NOTE if _close_hours_apart(prices_dict) else None,
    }


async def get_portfolio_correlation(
    portfolio_id: int,
    db: AsyncSession,
    period: str = "6mo",
) -> dict:
    result = await db.execute(
        select(Position).where(Position.portfolio_id == portfolio_id)
    )
    tickers = list(dict.fromkeys(position.ticker for position in result.scalars().all()))

    if len(tickers) < 2:
        return {
            "portfolio_id": portfolio_id,
            "error": "Need at least 2 different stocks for correlation analysis",
        }

    closes = await get_closes(tickers, period)
    failed = [ticker for ticker in tickers if ticker not in closes]

    if len(closes) < 2:
        return {
            "portfolio_id": portfolio_id,
            "error": f"Could not load the prices of {', '.join(failed)}",
            "failed_tickers": failed,
        }

    corr_result = calculate_correlation_matrix(closes)
    corr_result["portfolio_id"] = portfolio_id
    corr_result["failed_tickers"] = failed

    return corr_result
