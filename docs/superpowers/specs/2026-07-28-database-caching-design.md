# Database Read Caching — Design

## Problem

Every read in `database.py` opens a fresh Postgres connection and re-runs the query, on every request. Hot paths — `/dashboard` and `/sources` — hit the DB on every load with no result reuse. No caching exists anywhere in the codebase today (confirmed via full-repo search: no `cache`/`redis`/`ttl` references outside `.dockerignore`/`Dockerfile`, no cache library in `requirements.txt`).

## Goal

Add an in-memory, time-based (TTL) result cache to the hottest read queries in `database.py`, without changing any caller (`app.py`, `services/article_service.py`).

## Constraints

- App runs as a single Gunicorn worker with 8 threads (`Dockerfile:11`: `--workers 1 --threads 8`). An in-process cache is safe — no need to share state across processes (i.e. no Redis needed) — but it must be thread-safe.
- `templates/settings.html:386` calls `toggleSubscription()` → `loadSources()` (re-fetches `/sources`) immediately after a successful toggle. A long TTL on the sources list would make the toggle button appear broken.
- No test infrastructure exists in the repo yet.

## Scope

Cache these four `database.py` functions:

| Function | TTL | Rationale |
|---|---|---|
| `get_all_articles` | 3600s (60 min) | Matches the existing `stale_minutes=60` convention already used for RSS staleness in `get_stale_sources_for_user` / `article_service.refresh_stale_user_sources`. |
| `get_articles_for_user` | 3600s (60 min) | Same as above. |
| `get_all_sources` | 10s | Rarely changes; short TTL still cuts repeat-load DB hits. |
| `get_sources_for_user` | 10s | Short enough that toggle → `loadSources()` reflects the change effectively immediately, avoiding the stale-toggle UX bug. |

Invalidation strategy: **TTL expiry only**. No write-through invalidation on insert/update/toggle — the short TTL on sources is the mitigation for the toggle UX issue instead of explicit cache clearing.

## Architecture

New module `cache.py` at the repo root, sibling to `database.py`. Exports one decorator:

```python
def ttl_cache(seconds):
    ...
```

- Internal storage: a module-level `dict` keyed by `(func, args, kwargs-as-sorted-tuple)`, storing `(result, expiry_timestamp)`.
- A single `threading.Lock` guards reads/writes to the dict (8 threads share it).
- Pure stdlib: `time`, `threading.Lock`, `functools.wraps`. No new dependency.

Applied directly as a decorator on the four functions in `database.py`:

```python
@ttl_cache(seconds=3600)
def get_all_articles(limit=20):
    ...

@ttl_cache(seconds=3600)
def get_articles_for_user(user_id, limit=20):
    ...

@ttl_cache(seconds=10)
def get_all_sources():
    ...

@ttl_cache(seconds=10)
def get_sources_for_user(user_id):
    ...
```

## Data Flow

1. Caller (route or service) calls a `database.py` function exactly as it does today — no call-site changes.
2. Decorator computes a cache key from the function + args.
3. **Hit** (key present, not expired): return the stored result immediately. No DB connection opened.
4. **Miss** (key absent or expired): call the real function, run the query against Postgres, get the result.
5. If the result is truthy, store `(result, now + ttl)` in the cache. If falsy (`None`/`[]`), do **not** cache it (see Error Handling).
6. Return the result to the caller.

## Error Handling

`database.py` functions already return `[]` or `None` on connection/query errors (caught internally, logged via `print`). If a transient DB error produced an empty/`None` result and that got cached, a temporary outage would masquerade as "no data" for the full TTL (up to 60 minutes for articles). So: **only cache truthy results.** Falsy results always fall through to a real DB call on the next request.

The decorator itself does not add new exception handling — if the wrapped function raises, the exception propagates normally (matches current behavior, since none of these four functions currently raise past their own `try/except`).

## Testing

No existing test infra in this repo. `cache.py` is pure logic with no DB dependency, so add `test_cache.py` covering:

- Cache hit: second call within TTL returns the cached value without re-invoking the wrapped function.
- Cache miss after expiry: call after TTL elapses re-invokes the wrapped function.
- Falsy results (`None`, `[]`) are never cached — each call re-invokes the wrapped function.
- Different args produce different cache keys (e.g. `get_articles_for_user(1)` and `get_articles_for_user(2)` don't collide).

No changes to `database.py` call sites in `app.py` or `services/article_service.py` are needed, so no risk to existing manually-tested behavior elsewhere.

## Out of Scope

- Write-through cache invalidation (explicitly deferred — TTL-only per design decision above).
- Caching AI summary generation (`summarize_pending_articles`) — separate concern, not addressed here.
- DB connection pooling — separate problem (every call still opens/closes its own connection), not addressed here.
- Redis or any external cache store — not needed at current single-worker scale.
