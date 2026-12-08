import threading

import pytest

from database import InMemoryDB, ServiceData

# ---------------------------------------------------------------------------
# ServiceData
# ---------------------------------------------------------------------------

class TestServiceData:
    def test_defaults(self):
        data = ServiceData("http://example.com")
        assert data.url == "http://example.com"
        assert data.requests_count == 0

    def test_explicit_requests_count(self):
        data = ServiceData("http://example.com", requests_count=42)
        assert data.requests_count == 42

    def test_equality(self):
        a = ServiceData("http://x", 1)
        b = ServiceData("http://x", 1)
        assert a == b


# ---------------------------------------------------------------------------
# find_by_id / find_by_url
# ---------------------------------------------------------------------------

class TestFinders:
    def test_find_by_id_missing_returns_none(self):
        db = InMemoryDB()
        assert db.find_by_id("nope") is None

    def test_find_by_id_returns_service_data(self):
        db = InMemoryDB()
        db.add("b1", "http://a")
        found = db.find_by_id("b1")
        assert isinstance(found, ServiceData)
        assert found.url == "http://a"

    def test_find_by_id_returns_same_reference(self):
        db = InMemoryDB()
        db.add("b1", "http://a")
        assert db.find_by_id("b1") is db.find_by_id("b1")

    def test_find_by_url_missing_returns_none(self):
        db = InMemoryDB()
        assert db.find_by_url("http://nope") is None

    def test_find_by_url_returns_tuple(self):
        db = InMemoryDB()
        db.add("b1", "http://a")
        result = db.find_by_url("http://a")
        assert result == ("b1", ServiceData("http://a"))

    def test_find_by_url_partial_match_not_found(self):
        db = InMemoryDB()
        db.add("b1", "http://alpha.local")
        assert db.find_by_url("http://alpha") is None


# ---------------------------------------------------------------------------
# add
# ---------------------------------------------------------------------------

class TestAdd:
    def test_add_success_returns_none(self):
        db = InMemoryDB()
        assert db.add("b1", "http://a") is None
        assert db.find_by_id("b1") is not None

    def test_add_duplicate_id(self):
        db = InMemoryDB()
        db.add("b1", "http://a")
        assert db.add("b1", "http://b") == "service already exists"
        # original entry untouched
        assert db.find_by_id("b1").url == "http://a"

    def test_add_duplicate_url_different_id(self):
        db = InMemoryDB()
        db.add("b1", "http://a")
        assert db.add("b2", "http://a") == "service already exists"
        assert db.find_by_id("b2") is None

    def test_add_respects_max_backends(self):
        db = InMemoryDB(max_backends=2)
        assert db.add("b1", "http://a") is None
        assert db.add("b2", "http://b") is None
        assert db.add("b3", "http://c") == "max backends limit reached"
        assert db.find_by_id("b3") is None

    def test_add_allowed_after_removal_frees_slot(self):
        db = InMemoryDB(max_backends=1)
        db.add("b1", "http://a")
        assert db.add("b2", "http://b") == "max backends limit reached"
        db.remove("b1")
        assert db.add("b2", "http://b") is None

    def test_add_default_max_backends_is_10(self):
        db = InMemoryDB()
        for i in range(10):
            assert db.add(f"b{i}", f"http://host{i}") is None
        assert db.add("b10", "http://host10") == "max backends limit reached"


# ---------------------------------------------------------------------------
# remove
# ---------------------------------------------------------------------------

class TestRemove:
    def test_remove_existing_returns_none(self):
        db = InMemoryDB()
        db.add("b1", "http://a")
        assert db.remove("b1") is None
        assert db.find_by_id("b1") is None

    def test_remove_missing(self):
        db = InMemoryDB()
        assert db.remove("nope") == "service does not exist"

    def test_remove_twice(self):
        db = InMemoryDB()
        db.add("b1", "http://a")
        assert db.remove("b1") is None
        assert db.remove("b1") == "service does not exist"

    def test_remove_frees_url_for_new_service(self):
        db = InMemoryDB()
        db.add("b1", "http://a")
        db.remove("b1")
        assert db.add("b2", "http://a") is None


# ---------------------------------------------------------------------------
# acquire_next
# ---------------------------------------------------------------------------

class TestAcquireNext:
    def test_acquire_on_empty_db(self):
        db = InMemoryDB()
        assert db.acquire_next() is None

    def test_acquire_single_backend(self):
        db = InMemoryDB()
        db.add("b1", "http://a")
        backend_id, service_data = db.acquire_next()
        assert backend_id == "b1"
        assert service_data.requests_count == 1
        # counter mutation visible through the db (reference semantics)
        assert db.find_by_id("b1").requests_count == 1

    def test_acquire_picks_least_loaded(self):
        db = InMemoryDB()
        db.add("b1", "http://a")
        db.add("b2", "http://b")
        db.find_by_id("b1").requests_count = 5
        backend_id, _ = db.acquire_next()
        assert backend_id == "b2"

    def test_acquire_distribution_is_balanced(self):
        db = InMemoryDB()
        ids = [f"b{i}" for i in range(4)]
        for i, bid in enumerate(ids):
            db.add(bid, f"http://host{i}")

        for _ in range(100):
            db.acquire_next()

        counts = [db.find_by_id(bid).requests_count for bid in ids]
        assert sum(counts) == 100
        # least-loaded strategy => perfectly balanced
        assert counts == [25, 25, 25, 25]

    def test_acquire_ties_are_randomized(self):
        """При равной загрузке выбор должен быть случайным (random.tie-break)."""
        db = InMemoryDB()
        for i in range(5):
            db.add(f"b{i}", f"http://host{i}")

        first_picks = set()
        for _ in range(100):
            backend_id, _ = db.acquire_next()
            first_picks.add(backend_id)
            # сбрасываем счётчики, чтобы все бэкенды снова были в равных условиях
            for data in db._db.values():
                data.requests_count = 0

        # при чисто детерминированном min() всегда выбирался бы один и тот же id
        assert len(first_picks) > 1

    def test_acquire_skips_more_loaded_after_removal_of_hot_one(self):
        db = InMemoryDB()
        db.add("hot", "http://a")
        db.add("cold", "http://b")
        db.find_by_id("hot").requests_count = 1000
        for _ in range(10):
            backend_id, _ = db.acquire_next()
            assert backend_id == "cold"

    def test_acquire_returns_updated_counter_each_call(self):
        db = InMemoryDB()
        db.add("b1", "http://a")
        seen = []
        for _ in range(3):
            _, data = db.acquire_next()
            seen.append(data.requests_count)
        assert seen == [1, 2, 3]


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------

class TestThreadSafety:
    def test_concurrent_add_no_duplicates_and_within_limit(self):
        db = InMemoryDB(max_backends=50)
        errors = []

        def worker(i: int):
            try:
                db.add(f"b{i}", f"http://host{i}")
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(50)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors
        assert len(db._db) == 50

    def test_concurrent_add_over_limit_never_exceeds_max(self):
        db = InMemoryDB(max_backends=10)

        def worker(i: int):
            db.add(f"b{i}", f"http://host{i}")

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(30)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(db._db) == 10

    def test_concurrent_acquire_next_consistent_counts(self):
        db = InMemoryDB()
        for i in range(5):
            db.add(f"b{i}", f"http://host{i}")

        total_calls = 0
        calls_lock = threading.Lock()

        def worker():
            nonlocal total_calls
            local = 0
            for _ in range(100):
                if db.acquire_next() is not None:
                    local += 1
            with calls_lock:
                total_calls += local

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert total_calls == 800
        assert sum(d.requests_count for d in db._db.values()) == 800

    def test_concurrent_mixed_operations_no_crash(self):
        db = InMemoryDB(max_backends=20)

        def adder(i):
            db.add(f"a{i}", f"http://add{i}")

        def remover(i):
            db.remove(f"a{i}")

        def acquirer(_):
            for _ in range(50):
                db.acquire_next()

        threads = []
        for i in range(10):
            threads.append(threading.Thread(target=adder, args=(i,)))
            threads.append(threading.Thread(target=remover, args=(i,)))
            threads.append(threading.Thread(target=acquirer, args=(i,)))

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # every remaining entry must have consistent state
        for bid, data in db._db.items():
            assert bid.startswith("a")
            assert data.url == f"http://{bid}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
