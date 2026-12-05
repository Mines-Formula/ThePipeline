from datetime import datetime
import os
import threading

import pytest
from playwright.sync_api import expect
from werkzeug.serving import make_server


FILENAME = "capture & track.data"


@pytest.fixture
def notes_url(note_files):
    app, data_dir = note_files
    noon = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
    raw = data_dir / "raw"
    for index in range(15):
        (raw / f"run{index}.data").write_bytes(b"telemetry")
    for file in raw.iterdir():
        timestamp = noon.timestamp() if file.name == FILENAME else noon.timestamp() + 60
        os.utime(file, (timestamp, timestamp))

    with make_server("127.0.0.1", 0, app) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", noon.date().isoformat()
        finally:
            server.shutdown()
            worker.join()


def test_shared_note_dialog(page, browser, notes_url):
    url, file_date = notes_url
    page.goto(url)
    day = page.locator(f'.heatmap-day[data-date="{file_date}"]')
    day.click()
    raw_list = page.locator("#rawfileList")
    action = page.get_by_role("button", name=f"Actions for {FILENAME}")
    row = raw_list.get_by_role("listitem").filter(has=action)
    trigger = row.get_by_role("button", name=f"Actions for {FILENAME}")
    dot = row.get_by_role("img", name="Has note")
    trigger.scroll_into_view_if_needed()
    scroll = raw_list.evaluate("(list) => list.scrollTop")
    assert scroll > 0

    trigger.focus()
    trigger.press("Enter")
    add = page.get_by_role("menuitem", name="Add note")
    expect(add).to_be_focused()
    add.press("Escape")
    expect(trigger).to_be_focused()
    trigger.press("Enter")
    add.press("Enter")
    dialog = page.get_by_role("dialog", name="File note")
    expect(dialog.get_by_text(FILENAME, exact=True)).to_be_visible()
    note = dialog.get_by_role("textbox", name="Note")
    save = dialog.get_by_role("button", name="Save")
    expect(save).to_be_enabled()
    original = '<img src=x onerror="window.noteExecuted=true">\nsecond line'
    note.fill(original)

    def reject_save(route):
        if route.request.method == "PUT":
            route.fulfill(status=500, json={"error": "Test write failure."})
        else:
            route.continue_()

    page.route("**/files/note?*", reject_save)
    save.click()
    expect(dialog.get_by_role("alert")).to_have_text("Could not save note. Test write failure.")
    expect(note).to_have_value(original)
    expect(dot).to_have_count(0)
    page.unroute("**/files/note?*", reject_save)
    save.click()
    expect(dialog).to_be_hidden()
    expect(dot).to_be_visible()
    expect(page.locator("#rawFilteredDate")).to_have_text(file_date)
    assert raw_list.evaluate("(list) => list.scrollTop") == scroll
    expect(page.locator("#csvfileList").get_by_role("img", name="Has note")).to_have_count(0)
    expect(row.get_by_role("link", name="Download")).to_have_attribute(
        "href", "/files/download/capture%20%26%20track.data?type=raw"
    )

    fresh = browser.new_context()
    try:
        reader = fresh.new_page()
        reader.goto(url)
        reader.get_by_role("img", name="Has note").wait_for()
        reader.locator("#rawfileList").get_by_role("button", name=f"Actions for {FILENAME}").click()
        reader.get_by_role("menuitem", name="View / edit note").click()
        reader_note = reader.get_by_role("textbox", name="Note")
        expect(reader_note).to_have_value(original)
        expect(reader.get_by_role("dialog").locator("img")).to_have_count(0)
        assert reader.evaluate("window.noteExecuted") is None
        reader_note.fill("edited\nsecond line")
        reader.get_by_role("button", name="Save").click()
        expect(reader.get_by_role("dialog")).to_be_hidden()
    finally:
        fresh.close()

    trigger.click()
    page.get_by_role("menuitem", name="View / edit note").click()
    expect(note).to_have_value("edited\nsecond line")
    note.fill("discard this")
    dialog.get_by_role("button", name="Cancel").click()
    expect(trigger).to_be_focused()
    trigger.click()
    page.get_by_role("menuitem", name="View / edit note").click()
    expect(note).to_have_value("edited\nsecond line")
    dialog.get_by_role("button", name="Remove note").click()
    expect(dialog).to_be_hidden()
    expect(dot).to_have_count(0)
    expect(page.locator("#rawFilteredDate")).to_have_text(file_date)
    assert raw_list.evaluate("(list) => list.scrollTop") == scroll
