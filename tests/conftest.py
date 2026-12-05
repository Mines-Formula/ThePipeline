import pathlib
import sys
import pytest


SRC_DIR = pathlib.Path(__file__).parent.parent / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


@pytest.fixture
def note_files(tmp_path, monkeypatch):
    import app.app as pipeline

    monkeypatch.setattr(pipeline, "DATA_DIR", tmp_path)
    for file_type in ("raw", "csv", "rerun"):
        directory = tmp_path / file_type
        directory.mkdir()
        monkeypatch.setattr(pipeline, f"{file_type.upper()}_DIR", directory)
        (directory / "capture & track.data").write_bytes(file_type.encode())
    return pipeline.app, tmp_path
