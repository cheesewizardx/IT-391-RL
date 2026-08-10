import time

import cache


def setup_function():
    cache.clear()


def test_cache_hit_returns_value_without_recalling_function():
    calls = []

    @cache.ttl_cache(seconds=60)
    def get_value(x):
        calls.append(x)
        return x * 2

    first = get_value(5)
    second = get_value(5)

    assert first == 10
    assert second == 10
    assert calls == [5]


def test_cache_miss_after_expiry_recalls_function():
    calls = []

    @cache.ttl_cache(seconds=0.05)
    def get_value(x):
        calls.append(x)
        return x * 2

    get_value(5)
    time.sleep(0.1)
    get_value(5)

    assert calls == [5, 5]


def test_falsy_results_are_never_cached():
    calls = []

    @cache.ttl_cache(seconds=60)
    def get_value():
        calls.append(1)
        return []

    get_value()
    get_value()

    assert calls == [1, 1]


def test_different_args_produce_different_cache_entries():
    calls = []

    @cache.ttl_cache(seconds=60)
    def get_value(x):
        calls.append(x)
        return x * 2

    get_value(1)
    get_value(2)
    get_value(1)

    assert calls == [1, 2]


def test_invalidate_removes_cached_entry():
    calls = []

    @cache.ttl_cache(seconds=60)
    def get_value(x):
        calls.append(x)
        return x * 2

    get_value(5)
    get_value.invalidate(5)
    get_value(5)

    assert calls == [5, 5]


def test_clear_all_removes_every_entry_regardless_of_args():
    calls = []

    @cache.ttl_cache(seconds=60)
    def get_value(x):
        calls.append(x)
        return x * 2

    get_value(1)
    get_value(2)
    get_value.clear_all()
    get_value(1)
    get_value(2)

    assert calls == [1, 2, 1, 2]


def test_clear_all_does_not_affect_other_functions_cache():
    calls_a = []
    calls_b = []

    @cache.ttl_cache(seconds=60)
    def get_a(x):
        calls_a.append(x)
        return x

    @cache.ttl_cache(seconds=60)
    def get_b(x):
        calls_b.append(x)
        return x

    get_a(1)
    get_b(1)
    get_a.clear_all()
    get_a(1)
    get_b(1)

    assert calls_a == [1, 1]
    assert calls_b == [1]
