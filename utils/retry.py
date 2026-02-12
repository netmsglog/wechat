"""Retry decorator with exponential backoff."""

import time
import functools
import logging

from config import MAX_RETRIES, RETRY_DELAY

logger = logging.getLogger(__name__)


def retry(max_retries=MAX_RETRIES, delay=RETRY_DELAY, exceptions=(Exception,)):
    """Decorator that retries a function on failure with exponential backoff."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(1, max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_retries:
                        wait = delay * (2 ** (attempt - 1))
                        logger.warning(
                            "Attempt %d/%d for %s failed: %s. Retrying in %.1fs...",
                            attempt, max_retries, func.__name__, e, wait
                        )
                        time.sleep(wait)
                    else:
                        logger.error(
                            "All %d attempts for %s failed. Last error: %s",
                            max_retries, func.__name__, e
                        )
            raise last_exception
        return wrapper
    return decorator
