"""Local checks for Export Desk."""
from exports import export_file


def check_success():
    calls = []
    assert export_file(lambda: None, calls.append) == {"state": "completed"}
    assert calls == ["completed"]


def check_failure_state():
    def fail():
        raise OSError("synthetic write failure")

    assert export_file(fail, lambda _event: None)["state"] == "failed"


if __name__ == "__main__":
    check_success()
    check_failure_state()
    print("2 checks passed")
