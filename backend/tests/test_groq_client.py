import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import groq
import httpx
import pytest

from app.config import settings
from app.services.groq_client import create_completion, get_groq_client

ANSWER = {
    "id": "x",
    "object": "chat.completion",
    "created": 1,
    "model": "m",
    "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "Hello"}}],
}


def ask(*outcomes):
    """Ask through the real SDK while the network gives these outcomes. Returns the answer and the number of requests."""
    requests = []

    def network(request):
        requests.append(request)
        outcome = outcomes[len(requests) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return httpx.Response(outcome, headers={"retry-after": "30"}, json=ANSWER if outcome == 200 else {})

    with patch.object(settings, "GROQ_API_KEY", "test-key"):
        client = get_groq_client().copy(http_client=httpx.Client(transport=httpx.MockTransport(network)))
    try:
        with patch("app.services.groq_client.time.sleep"):
            answer = create_completion(client, model="m", messages=[])
        return answer.choices[0].message.content, len(requests)
    except groq.APIError as e:
        return type(e), len(requests)


@pytest.mark.parametrize("failure", [500, 503, httpx.ConnectError("refused"), httpx.RemoteProtocolError("dropped")])
def test_a_short_failure_is_tried_once_more(failure):
    assert ask(failure, 200) == ("Hello", 2)
    assert ask(failure, failure)[1] == 2


@pytest.mark.parametrize(
    "failure, error",
    [(429, groq.RateLimitError), (404, groq.NotFoundError), (httpx.ReadTimeout("no answer"), groq.APITimeoutError)],
)
def test_failures_that_a_second_try_would_only_prolong_are_not_tried_again(failure, error):
    assert ask(failure, 200) == (error, 1)
