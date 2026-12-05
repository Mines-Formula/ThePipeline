import os
from pathlib import Path
import subprocess
import sys

import pytest


FILENAME = "capture & track.data"


def note_request(client, method="GET", file_type="raw", filename=FILENAME, **kwargs):
    return client.open(
        "/files/note", method=method,
        query_string={"type": file_type, "filename": filename}, **kwargs
    )


def test_note_lifecycle_and_restart(note_files):
    app, data_dir = note_files
    client = app.test_client()
    files = [data_dir / kind / FILENAME for kind in ("raw", "csv", "rerun")]
    other = data_dir / "raw" / "capture & track 2.data"
    other.write_bytes(b"another capture")
    files.append(other)
    before = [(path.read_bytes(), path.stat().st_mtime_ns) for path in files]
    listed = client.get("/files?type=raw").json
    assert listed and all(entry["has_note"] is False for entry in listed)
    assert note_request(client).json == {"note": "", "has_note": False}

    original = "  <script>alert(1)</script>\nsecond line  "
    assert note_request(client, "PUT", json={"note": original}).json == {
        "note": original, "has_note": True
    }
    assert client.get("/files?type=raw").json == [
        {**entry, "has_note": entry["name"] == FILENAME} for entry in listed
    ]
    for kind in ("csv", "rerun"):
        assert note_request(client, file_type=kind).json["note"] == ""
    assert note_request(client, filename=other.name).json["note"] == ""
    assert note_request(client, filename=FILENAME.upper()).status_code == 404
    assert [(path.read_bytes(), path.stat().st_mtime_ns) for path in files] == before

    edited = "edited\nplain text"
    assert note_request(client, "PUT", json={"note": edited}).json["note"] == edited
    subprocess.run(
        [
            sys.executable, "-c",
            "from app.app import app; import sys; "
            "response = app.test_client().get('/files/note', "
            "query_string={'type': 'raw', 'filename': sys.argv[1]}); "
            "assert response.json == {'note': sys.argv[2], 'has_note': True}, response.json",
            FILENAME, edited,
        ],
        cwd=Path(__file__).resolve().parents[2] / "src",
        env={**os.environ, "DATA_DIR": str(data_dir)},
        check=True,
        timeout=30,
    )
    files[0].write_bytes(b"replacement upload")
    replacement_mtime = files[0].stat().st_mtime_ns
    assert note_request(client).json["note"] == edited
    assert note_request(client, "DELETE").json == {"note": "", "has_note": False}
    assert note_request(client).json == {"note": "", "has_note": False}
    assert client.get("/files?type=raw").json[0]["has_note"] is False
    assert files[0].read_bytes() == b"replacement upload"
    assert files[0].stat().st_mtime_ns == replacement_mtime
    assert [(path.read_bytes(), path.stat().st_mtime_ns) for path in files[1:]] == before[1:]


def test_note_rejects_invalid_requests(note_files):
    app, _ = note_files
    client = app.test_client()
    assert note_request(client, file_type="unknown").status_code == 400
    for name in ("", "..", "../csv/capture & track.data", r"..\csv\file", "/abs", "null\x00"):
        assert note_request(client, filename=name).status_code == 400
    for method in ("GET", "PUT", "DELETE"):
        assert note_request(client, method, filename="missing.data").status_code == 404
    for payload in ([], {}, {"note": 12}, {"note": " \t\n"}, {"note": "\ud800"}):
        assert note_request(client, "PUT", json=payload).status_code == 400
    assert note_request(client, "PUT", data="{", content_type="application/json").status_code == 400
    assert note_request(client).json["has_note"] is False


def test_notes_reject_symlink_targets_outside_file_directory(note_files):
    app, data_dir = note_files
    link = data_dir / "raw" / "external.data"
    try:
        link.symlink_to(data_dir / "csv" / FILENAME)
    except OSError as error:
        pytest.skip(f"File symlinks unavailable: {error}")
    for method in ("GET", "PUT", "DELETE"):
        assert note_request(app.test_client(), method, filename=link.name).status_code == 404
