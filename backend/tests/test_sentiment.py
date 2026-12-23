import asyncio
import json
import os
import sys
import time
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.config import settings
from app.services.sentiment import (
    ANSWER_SCHEMA,
    _neutral_sentiment,
    analyze_articles,
    analyze_batch_sentiment,
    get_groq_client,
)
from app.services.sentiment_history import save_sentiment_snapshot


def test_neutral_sentiment_structure():
    result = _neutral_sentiment("test reason")
    assert result["sentiment"] == "neutral"
    assert result["score"] == 0.0
    assert result["confidence"] == 0.0


def groq_answer(*entries):
    """A Groq client whose answer holds these entries."""
    client = MagicMock()
    client.chat.completions.create.return_value.choices[0].message.content = json.dumps({"articles": list(entries)})
    return client


def entry(number, sentiment, score, confidence=1.0):
    return {
        "number": number,
        "sentiment": sentiment,
        "score": score,
        "confidence": confidence,
        "impact": "high",
        "category": "earnings",
        "reasoning": "One sentence",
    }


def test_no_api_key_returns_neutral():
    with patch("app.services.groq_client.settings") as mock_settings:
        mock_settings.GROQ_API_KEY = ""
        [result] = analyze_articles([{"title": "Apple hits record high"}])
    assert result["sentiment"] == "neutral"
    assert result["score"] == 0.0
    assert result["analyzed"] is False


def test_all_articles_are_scored_in_one_request():
    articles = [
        {"title": "Apple beats earnings estimates by 20%", "description": None},
        {"title": "Fed signals more rate hikes ahead", "description": "Long " * 200},
    ]
    client = groq_answer(entry(2, "negative", -0.7, 0.85), entry(1, "positive", 0.8, 0.9))  # in any order

    with patch("app.services.sentiment.get_groq_client", return_value=client):
        first, second = analyze_articles(articles)

    assert (first["sentiment"], first["score"], first["confidence"]) == ("positive", 0.8, 0.9)
    assert (second["sentiment"], second["score"], second["confidence"]) == ("negative", -0.7, 0.85)

    client.chat.completions.create.assert_called_once()
    request = client.chat.completions.create.call_args.kwargs
    assert request["model"] == settings.GROQ_SENTIMENT_MODEL
    assert request["response_format"]["json_schema"]["strict"] is True
    prompt = request["messages"][0]["content"]
    assert "Article 1\nTitle: Apple beats" in prompt
    assert "Article 2\nTitle: Fed signals" in prompt
    assert "None" not in prompt
    assert prompt.count("Long ") == 60  # descriptions are cut to 300 characters


def test_strict_schema_lists_every_field_as_required():
    # Groq rejects a strict schema with optional fields or without additionalProperties: false.
    item = ANSWER_SCHEMA["properties"]["articles"]["items"]
    for schema in (ANSWER_SCHEMA, item):
        assert set(schema["required"]) == set(schema["properties"])
        assert schema["additionalProperties"] is False


def test_an_article_missing_from_the_answer_is_left_out():
    with patch("app.services.sentiment.get_groq_client", return_value=groq_answer(entry(2, "positive", 0.6))):
        result = analyze_batch_sentiment([{"title": "Apple"}, {"title": "Fed"}])

    assert result["overall_score"] == 0.6
    assert (result["analyzed_count"], result["article_count"]) == (1, 2)
    assert [a["sentiment_analysis"]["analyzed"] for a in result["articles"]] == [False, True]


def test_scores_outside_the_range_are_clamped():
    with patch("app.services.sentiment.get_groq_client", return_value=groq_answer(entry(1, "positive", 80, 95))):
        [result] = analyze_articles([{"title": "Apple"}])
    assert (result["score"], result["confidence"]) == (1.0, 1.0)


def test_an_unusable_answer_counts_as_not_analyzed():
    for content in (None, "", "Sorry, I cannot do that", '{"articles": [{"number": 1}]}'):
        client = MagicMock()
        client.chat.completions.create.return_value.choices[0].message.content = content
        with patch("app.services.sentiment.get_groq_client", return_value=client):
            [result] = analyze_articles([{"title": "Apple"}])
        assert result["analyzed"] is False


def test_rate_limit_neither_waits_nor_shows_the_api_error():
    requests = []

    def limited(request):
        requests.append(request)
        error = {"message": "Rate limit reached in organization `org_123`"}
        return httpx.Response(429, headers={"retry-after": "30"}, json={"error": error})

    with patch.object(settings, "GROQ_API_KEY", "test-key"):
        client = get_groq_client().copy(http_client=httpx.Client(transport=httpx.MockTransport(limited)))

    started = time.monotonic()
    with patch("app.services.sentiment.get_groq_client", return_value=client):
        [result] = analyze_articles([{"title": "Apple"}])

    assert time.monotonic() - started < 5
    assert len(requests) == 1
    assert result["analyzed"] is False
    assert "org_123" not in result["reasoning"]


def test_batch_empty_articles():
    result = analyze_batch_sentiment([])
    assert result["overall_score"] == 0.0
    assert result["article_count"] == 0
    assert result["analyzed_count"] == 0


def test_batch_sentiment_structure():
    articles = [
        {"title": "Apple surges", "description": "Strong earnings"},
        {"title": "Market falls", "description": "Rate fears"},
    ]

    mock_positive = {
        "sentiment": "positive",
        "score": 0.8,
        "confidence": 0.9,
        "impact": "high",
        "category": "earnings",
        "reasoning": "Good",
        "analyzed": True,
    }
    mock_negative = {
        "sentiment": "negative",
        "score": -0.6,
        "confidence": 0.8,
        "impact": "medium",
        "category": "macro",
        "reasoning": "Bad",
        "analyzed": True,
    }

    with patch("app.services.sentiment.analyze_articles", return_value=[mock_positive, mock_negative]):
        result = analyze_batch_sentiment(articles)

    assert "overall_score" in result
    assert "overall_sentiment" in result
    assert "positive_count" in result
    assert "negative_count" in result
    assert result["positive_count"] == 1
    assert result["negative_count"] == 1


def test_batch_limits_to_ten():
    articles = [{"title": f"Headline {i}", "description": ""} for i in range(1, 16)]
    client = groq_answer(*(entry(i, "neutral", 0.0) for i in range(1, 16)))

    with patch("app.services.sentiment.get_groq_client", return_value=client):
        result = analyze_batch_sentiment(articles)

    prompt = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    assert "Headline 10" in prompt and "Headline 11" not in prompt
    assert (result["analyzed_count"], len(result["articles"]), result["article_count"]) == (10, 10, 15)


def test_failed_calls_do_not_count_as_neutral_news():
    scored = {"sentiment": "positive", "score": 0.8, "confidence": 0.5, "analyzed": True}
    failed = _neutral_sentiment("The model does not exist")

    with patch("app.services.sentiment.analyze_articles", return_value=[scored, failed, failed]):
        result = analyze_batch_sentiment([{"title": t} for t in "abc"])

    assert result["overall_score"] == 0.4  # the average of the one scored article, not of three
    assert result["overall_sentiment"] == "positive"
    assert (result["analyzed_count"], result["neutral_count"], result["article_count"]) == (1, 0, 3)


def test_no_snapshot_is_saved_when_nothing_was_scored():
    db = MagicMock()

    with patch("app.services.sentiment_history.fetch_news", return_value=[{"title": "Apple surges"}]):
        with patch("app.services.sentiment.get_groq_client", return_value=None):
            result = asyncio.run(save_sentiment_snapshot("AAPL", db))

    assert result["saved"] is False
    db.add.assert_not_called()


def test_the_daily_job_waits_for_the_next_minute_and_a_web_page_does_not():
    scored = {"analyzed": True, "sentiment": "positive", "score": 0.8, "confidence": 1.0}
    limited = _neutral_sentiment("Could not be analyzed")
    sleep = AsyncMock()

    def save(**kwargs):
        db = MagicMock(commit=AsyncMock(), refresh=AsyncMock())
        with (
            patch.object(settings, "GROQ_API_KEY", "test-key"),
            patch("app.services.sentiment_history.asyncio.sleep", sleep),
            patch("app.services.sentiment_history.fetch_news", return_value=[{"title": "Apple surges"}]) as fetch_news,
            patch("app.services.sentiment.analyze_articles", side_effect=[[limited], [scored]]),
        ):
            result = asyncio.run(save_sentiment_snapshot("AAPL", db, **kwargs))
        fetch_news.assert_called_once()
        return result

    assert save()["saved"] is False
    sleep.assert_not_awaited()

    assert save(wait_at_limit=True)["saved"] is True
    sleep.assert_awaited_once_with(60)


if __name__ == "__main__":
    tests = [
        test_neutral_sentiment_structure,
        test_no_api_key_returns_neutral,
        test_all_articles_are_scored_in_one_request,
        test_strict_schema_lists_every_field_as_required,
        test_an_article_missing_from_the_answer_is_left_out,
        test_scores_outside_the_range_are_clamped,
        test_an_unusable_answer_counts_as_not_analyzed,
        test_rate_limit_neither_waits_nor_shows_the_api_error,
        test_batch_empty_articles,
        test_batch_sentiment_structure,
        test_batch_limits_to_ten,
        test_failed_calls_do_not_count_as_neutral_news,
        test_no_snapshot_is_saved_when_nothing_was_scored,
        test_the_daily_job_waits_for_the_next_minute_and_a_web_page_does_not,
    ]
    for test in tests:
        try:
            test()
            print(f"PASS — {test.__name__}")
        except AssertionError as e:
            print(f"FAIL — {test.__name__}: {e}")
