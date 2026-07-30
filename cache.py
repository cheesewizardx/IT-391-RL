import time
import threading
from functools import wraps

_lock = threading.Lock()
_store = {}


def _make_key(func, args, kwargs):
    return (func, args, tuple(sorted(kwargs.items())))


def ttl_cache(seconds):
    """Cache a function's truthy return values in-process for `seconds`."""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            key = _make_key(func, args, kwargs)
            now = time.monotonic()

            with _lock:
                cached = _store.get(key)
                if cached is not None:
                    result, expiry = cached
                    if now < expiry:
                        return result

            result = func(*args, **kwargs)

            if result:
                with _lock:
                    _store[key] = (result, now + seconds)

            return result

        def invalidate(*args, **kwargs):
            """Remove a single cached entry for this call signature, if present.

            Doesn't block a concurrent read that's already in flight: if another
            thread is mid-query when this runs, it can still write a stale result
            back in right after. Narrow window, bounded by one query's duration.
            """
            with _lock:
                _store.pop(_make_key(func, args, kwargs), None)

        def clear_all():
            """Remove every cached entry for this function, regardless of args.

            For cases where a write affects results across many/unknown arg
            combinations (e.g. a summary update affecting every cached article
            listing, not just one user's), so there's no clean single key to
            invalidate.
            """
            with _lock:
                for key in [k for k in _store if k[0] is func]:
                    del _store[key]

        wrapper.invalidate = invalidate
        wrapper.clear_all = clear_all
        return wrapper

    return decorator


def clear():
    """Remove all cached entries. Used by tests to avoid cross-test state."""
    with _lock:
        _store.clear()
