from duck_decoder.models import DecodeTask, TaskStatus
from duck_decoder.worker import DecodeWorker
from tests.fixture_factory import make_duck_png


def test_worker_continues_after_a_bad_file(qtbot, tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not a png")
    good = make_duck_png(tmp_path / "good.png", b"ok", "txt", 2)
    tasks = [DecodeTask(bad), DecodeTask(good)]
    worker = DecodeWorker(tasks, "")
    updates = []
    worker.task_updated.connect(
        lambda index, task: updates.append((index, task.status))
    )
    worker.run()
    assert (0, TaskStatus.FAILED) in updates
    assert (1, TaskStatus.SUCCESS) in updates
    assert tasks[1].output.read_bytes() == b"ok"


def test_worker_marks_wrong_password_for_individual_retry(qtbot, tmp_path):
    secret = make_duck_png(tmp_path / "secret.png", b"ok", "txt", 6, "right")
    task = DecodeTask(secret)
    worker = DecodeWorker([task], "wrong")
    worker.run()
    assert task.status is TaskStatus.WRONG_PASSWORD


def test_worker_marks_missing_password_separately(qtbot, tmp_path):
    secret = make_duck_png(tmp_path / "secret.png", b"ok", "txt", 8, "right")
    task = DecodeTask(secret)
    worker = DecodeWorker([task], "")
    worker.run()
    assert task.status is TaskStatus.PASSWORD_REQUIRED
