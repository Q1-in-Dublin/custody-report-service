from types import SimpleNamespace

import pytest
from sqlalchemy.exc import OperationalError

from custody_report_service import cli


def test_deliver_keeps_running_after_a_database_error(monkeypatch):
    rounds = []

    def fake_deliver_due(session):
        rounds.append(1)
        if len(rounds) == 1:
            raise OperationalError("select 1", {}, Exception("database down"))
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "get_settings", lambda: SimpleNamespace(log_level="INFO"))
    monkeypatch.setattr(cli, "get_engine", lambda: None)
    monkeypatch.setattr(cli.deliveries_service, "deliver_due", fake_deliver_due)

    with pytest.raises(KeyboardInterrupt):
        cli.deliver(interval=0, once=False)

    assert len(rounds) == 2
