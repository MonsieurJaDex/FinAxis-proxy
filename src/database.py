import random
import threading
from dataclasses import dataclass
from typing import Generator


@dataclass
class ServiceData:
    """ServiceData represents a backend's data"""

    url: str
    requests_count: int = 0


class InMemoryDB:
    """Thread-safe, simple in-memory database imitation based on dictionary"""

    def __init__(self, max_backends: int = 10) -> None:
        self._db: dict[str, ServiceData] = {}
        self._max_backends = max_backends
        self._lock = threading.Lock()

    # Looking for existing service by id, complexity O(1) because of hash map
    def find_by_id(self, backend_id: str) -> ServiceData | None:
        return self._db.get(backend_id)

    # Looking for existing service by url, complexity O(N)
    def find_by_url(self, url: str) -> tuple[str, ServiceData] | None:
        for backend_id, service_data in self._db.items():
            if service_data.url == url:
                return backend_id, service_data
        return None

    # Adding new backend service in db
    def add(self, backend_id: str, url: str) -> str | None:
        with self._lock:
            if len(self._db) >= self._max_backends:
                return "max backends limit reached"

            service_exists = self.find_by_id(backend_id)
            url_exists = self.find_by_url(url)

            if service_exists or url_exists:
                return "service already exists"

            self._db[backend_id] = ServiceData(url)
            return None

    # Removing service from db
    def remove(self, backend_id: str) -> str | None:
        with self._lock:
            service_exists = self.find_by_id(backend_id)
            if not service_exists:
                return "service does not exist"

            del self._db[backend_id]
            return None

    # looking for next backend to proxy request
    def acquire_next(self) -> tuple[str, ServiceData] | None:
        with self._lock:
            if not self._db:
                return None

            backend_id, service_data = min(
                self._db.items(),
                key=lambda item: (item[1].requests_count, random.random()),  # noqa: S311
            )

            # we have service_data as reference to ServiceData,
            # so we can change its value
            service_data.requests_count += 1
            return backend_id, service_data

    def count(self) -> int:
        with self._lock:
            return len(self._db)

    def get_all(self) -> Generator[tuple[str, ServiceData], None, None] | None:
        with self._lock:
            for backend_id, service_data in self._db.items():
                yield backend_id, service_data
