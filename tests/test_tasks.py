from custody_report_service import tasks
from custody_report_service.llm import GeminiExtractor


def test_worker_passes_a_real_extractor(monkeypatch):
    calls = []
    monkeypatch.setattr(tasks, "get_engine", lambda: None)
    monkeypatch.setattr(
        tasks.uploads_service, "process_upload", lambda *args: calls.append(args)
    )

    tasks.process_upload_job(7)

    _, job_id, extractor = calls[0]
    assert job_id == 7
    assert isinstance(extractor, GeminiExtractor)
