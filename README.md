# StockMind

A personal stock-portfolio analysis tool with rule-based risk scoring and LLM news-sentiment analysis. FastAPI backend, Next.js frontend.

This is a personal learning project. It is not investment advice, and its scores and signals should not be used to make trading decisions.

![StockMind dashboard for a demo portfolio: portfolio value, unrealized P/L, risk score gauge, a three-month chart of the current holdings and the positions table](docs/images/dashboard.jpg)

## What it does

- **Portfolios and positions**: create portfolios, add positions (ticker, shares, average buy price), and track value, unrealized P/L and per-position performance. The dashboard charts what the current holdings were worth over the last three months; trades are not stored with dates, so it is not the account's past balance. Price history is pulled from Yahoo Finance via `yfinance`.
- **Technical indicators**: RSI (14), MACD, Bollinger Bands and EMA trend per ticker (`backend/app/services/indicators.py`, `technical_analysis.py`).
- **Risk score (0-100)**: a fixed-weight, rule-based formula in `backend/app/services/risk_engine.py`. Each input is normalised to 0-1 and weighted: RSI 0.25, MACD 0.25, Bollinger %B 0.20, EMA trend 0.15, news sentiment 0.15. A score of 70 or more is "high", 40 or more "medium", anything lower "low". The sentiment term only counts when sentiment is requested (the stored position scores request it; `GET /api/v1/market/risk/{ticker}` does so only with `include_sentiment=true`). Scores are stored per position so their history can be charted.
- **News sentiment**: headlines come from NewsAPI when `NEWS_API_KEY` is set, otherwise from `yfinance` news. Up to ten articles per ticker are scored from -1 to 1 by a hosted LLM (Groq, `openai/gpt-oss-20b` unless `GROQ_SENTIMENT_MODEL` says otherwise) in `backend/app/services/sentiment.py`. They go out in one request, because Groq's free plan allows only 10 requests a minute and 100 a day per model (December 2026). Articles the model could not score are left out of the average, and if none could be scored (for example at that limit, or without `GROQ_API_KEY`) the risk score leaves sentiment out. Articles are also put into categories by keyword rules (`news_categorizer.py`).
- **Chat agent**: questions are answered by a Groq-hosted model (`openai/gpt-oss-120b` unless `GROQ_CHAT_MODEL` says otherwise, `backend/app/services/ai_agent.py`). When a portfolio is selected, its positions, risk scores and latest news sentiment are added to the prompt as context (`context_builder.py`).
- **Scenario analysis**: a scenario (predefined templates such as a Fed rate hike, or free text) is sent with the chosen tickers and portfolio context to the LLM for a written impact estimate (`scenario.py`).
- **Portfolio analytics**: correlation matrix of daily returns (each pair on the days when both were traded, also across exchanges), a diversification score based on the Herfindahl index of sector and position weights, and a portfolio-level risk summary.
- **Trading helpers**: ATR-based stop-loss levels (with an optional LLM-written justification), position sizing with a half-Kelly fraction, market-regime detection from trend and volatility, a simple RSI/MACD/Bollinger signal backtest, and a check of how often past RSI and MACD signals were followed by the expected move.
- **Calendars and filings**: upcoming and past earnings (yfinance), a weekly economic calendar with a built-in fallback list, insider filings (SEC EDGAR Form 4) and 13F institutional filings.
- **Watchlist and alerts**: watchlist with a target price and above/below price alerts, plus risk, watchlist and earnings alerts that can be sent to Telegram when `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set.
- **Scheduled jobs** (APScheduler, US Eastern time): daily price sync, risk and sentiment snapshots and alert check at 16:30, watchlist check at 16:45, daily notification at 09:00, earnings alerts at 08:30 (`backend/app/scheduler.py`).

## Architecture

```
frontend/  Next.js 16 (App Router) + TypeScript, Tailwind, TanStack Query, Recharts
           calls the backend over HTTP (NEXT_PUBLIC_API_URL, default http://localhost:8001)
backend/   FastAPI app (app/main.py), routers under /api/v1 (health, portfolio, market, news, agent, watchlist)
           app/services/   one module per feature (indicators, risk_engine, sentiment, ...)
           app/models/     SQLAlchemy models; SQLite by default, PostgreSQL via DATABASE_URL
           migrations/     Alembic migrations
           tests/          pytest unit tests for the services
```

External services: Yahoo Finance (`yfinance`), Groq API, NewsAPI (optional), SEC EDGAR, a public economic-calendar feed, Telegram Bot API (optional).

The API has no authentication. It is meant to run locally for one user.

## Running locally

Requirements: Python 3.12 (see `backend/.python-version`) and Node.js 20.9 or newer with npm.

### Backend

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then fill in the keys you want to use
uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

Tables are created on startup (`init_db` in `app/database.py`). Interactive API docs are at `http://127.0.0.1:8001/docs`.

Port 8001 matches the frontend's default API URL. `python run.py` also starts the server, but on port 8000; if you use it, set `NEXT_PUBLIC_API_URL=http://localhost:8000` for the frontend.

Environment variables (read in `backend/app/config.py`; each has a default there, so all are optional):

| Variable | Used for |
| --- | --- |
| `DATABASE_URL` | Database; defaults to a local SQLite file `stockmind.db` |
| `GROQ_API_KEY` | Chat agent, news sentiment, scenarios, daily summary, stop-loss notes |
| `GROQ_CHAT_MODEL`, `GROQ_SENTIMENT_MODEL` | Other Groq models; they must accept `reasoning_effort="low"`, and the sentiment model also strict JSON schemas |
| `NEWS_API_KEY` | NewsAPI headlines; without it news comes from yfinance |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Telegram alerts and daily notifications |
| `FRONTEND_URL` | Extra allowed CORS origin; `app/main.py` reads it from the process environment, not from `.env` |
| `ENVIRONMENT` | `development` (default) or `production` |

### Frontend

```bash
cd frontend
npm install
npm run dev                 # http://localhost:3000
```

Set `NEXT_PUBLIC_API_URL` if the backend is not on `http://localhost:8001`.

## Tests

The backend tests are plain pytest functions:

```bash
cd backend
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q
```

The suite has 283 tests and does not need network access or API keys. CI runs it on every push to `master` and on pull requests, together with the frontend's lint, type check and build.

There are no frontend tests.
