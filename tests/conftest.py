import pytest

from custody_report_service.api import app
from custody_report_service.queue import get_fast_redis
from custody_report_service.services import uploads as uploads_service


class FakeRedis:
    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, ex=None):
        self.data[key] = value

    def incr(self, key):
        self.data[key] = int(self.data.get(key, 0)) + 1

    def eval(self, script, numkeys, key, capacity, refill):
        used = self.data.get(key, 0)
        if used >= capacity:
            return [0, 1]
        self.data[key] = used + 1
        return [1, 0]


@pytest.fixture(autouse=True)
def fake_redis(monkeypatch):
    # Every test gets an empty cache and never touches a real Redis through it.
    fake = FakeRedis()
    app.dependency_overrides[get_fast_redis] = lambda: fake
    monkeypatch.setattr(uploads_service, "get_redis", lambda: fake)
    yield fake
    app.dependency_overrides.pop(get_fast_redis, None)
