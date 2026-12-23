import json
import logging

from app.config import settings
from app.services.groq_client import create_completion, get_groq_client

logger = logging.getLogger(__name__)

MAX_ARTICLES = 10

# Groq holds the model to this schema (strict mode), so the answer is always valid JSON of this shape.
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "articles": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "number": {"type": "integer"},
                    "sentiment": {"type": "string", "enum": ["positive", "negative", "neutral"]},
                    "score": {"type": "number"},
                    "confidence": {"type": "number"},
                    "impact": {"type": "string", "enum": ["high", "medium", "low"]},
                    "category": {
                        "type": "string",
                        "enum": ["earnings", "macro", "sector", "company", "regulation", "other"],
                    },
                    "reasoning": {"type": "string"},
                },
                "required": ["number", "sentiment", "score", "confidence", "impact", "category", "reasoning"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["articles"],
    "additionalProperties": False,
}


def analyze_articles(articles: list) -> list:
    """Return one sentiment per article, in the same order.

    All articles go into one request, because Groq's free plan allows few of them
    (10 a minute and 100 a day in December 2026).
    """
    client = get_groq_client()
    if not client:
        return [_neutral_sentiment("No GROQ_API_KEY configured") for _ in articles]

    news = "\n\n".join(
        f"Article {number}\nTitle: {article.get('title') or ''}\nDescription: {(article.get('description') or '')[:300]}"
        for number, article in enumerate(articles, start=1)
    )
    prompt = f"""Analyze the sentiment of each of these {len(articles)} financial news articles for stock market impact.

{news}

Return one entry per article with:
- number: the article's number
- score: between -1.0 (very negative) and 1.0 (very positive)
- confidence: between 0.0 and 1.0
- reasoning: one short sentence"""

    try:
        response = create_completion(
            client,
            model=settings.GROQ_SENTIMENT_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "news_sentiment", "strict": True, "schema": ANSWER_SCHEMA},
            },
            reasoning_effort="low",
            max_completion_tokens=2500,  # reasoning and answer share this limit
        )
        answer = json.loads(response.choices[0].message.content)
        scored = {entry["number"]: _scored_sentiment(entry) for entry in answer["articles"]}
    except Exception as e:
        logger.error(f"Sentiment analysis failed: {e}")
        scored = {}

    return [
        scored.get(number) or _neutral_sentiment("Could not be analyzed")
        for number in range(1, len(articles) + 1)
    ]


def analyze_batch_sentiment(articles: list) -> dict:
    if not articles:
        return {
            "overall_score": 0.0,
            "overall_sentiment": "neutral",
            "article_count": 0,
            "analyzed_count": 0,
            "positive_count": 0,
            "negative_count": 0,
            "neutral_count": 0,
            "articles": [],
        }

    batch = articles[:MAX_ARTICLES]
    sentiments = analyze_articles(batch)

    # Only the articles the model scored: a failed call must not count as neutral news.
    scored = [s for s in sentiments if s["analyzed"]]
    overall_score = sum(s["score"] * s["confidence"] for s in scored) / len(scored) if scored else 0.0

    positive = sum(1 for s in scored if s["sentiment"] == "positive")
    negative = sum(1 for s in scored if s["sentiment"] == "negative")
    neutral = len(scored) - positive - negative

    if overall_score > 0.15:
        overall_sentiment = "positive"
    elif overall_score < -0.15:
        overall_sentiment = "negative"
    else:
        overall_sentiment = "neutral"

    return {
        "overall_score": round(overall_score, 3),
        "overall_sentiment": overall_sentiment,
        "article_count": len(articles),
        "analyzed_count": len(scored),
        "positive_count": positive,
        "negative_count": negative,
        "neutral_count": neutral,
        "articles": [{**article, "sentiment_analysis": s} for article, s in zip(batch, sentiments)],
    }


def _scored_sentiment(entry: dict) -> dict:
    return {
        "sentiment": entry["sentiment"],
        "score": min(max(float(entry["score"]), -1.0), 1.0),
        "confidence": min(max(float(entry["confidence"]), 0.0), 1.0),
        "impact": entry["impact"],
        "category": entry["category"],
        "reasoning": entry["reasoning"],
        "analyzed": True,
    }


def _neutral_sentiment(reason: str = "") -> dict:
    return {
        "sentiment": "neutral",
        "score": 0.0,
        "confidence": 0.0,
        "impact": "low",
        "category": "other",
        "reasoning": reason,
        "analyzed": False,
    }
