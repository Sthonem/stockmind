import time

from groq import APIConnectionError, APITimeoutError, Groq, InternalServerError

from app.config import settings


def get_groq_client():
    if not settings.GROQ_API_KEY:
        return None
    # The SDK's own retries also wait out the rate limit, for up to a minute, and the async routes
    # would block every other request meanwhile. create_completion() repeats only failures that pass quickly.
    return Groq(api_key=settings.GROQ_API_KEY, max_retries=0)


def create_completion(client, **request):
    """Send the request, and once more if Groq or the connection failed for a moment."""
    try:
        return client.chat.completions.create(**request)
    except APITimeoutError:
        raise
    except (APIConnectionError, InternalServerError):
        time.sleep(0.5)
        return client.chat.completions.create(**request)
