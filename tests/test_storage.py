"""Tests für den FileStorage."""

from app.storage.file_storage import FileStorage


async def test_write_and_read_json(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    data = {"name": "Testregion", "land": "Norwegen"}
    await tmp_storage.write_json("profile", "test_entry", data)

    loaded = await tmp_storage.read_json("profile", "test_entry")
    assert loaded == data


async def test_write_and_read_markdown(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    content = "# Test\n\nInhalt hier."
    await tmp_storage.write_markdown("logs", "test_log", content)

    loaded = await tmp_storage.read_markdown("logs", "test_log")
    assert loaded == content


async def test_read_nonexistent_returns_none(tmp_storage: FileStorage):
    assert await tmp_storage.read_json("profile", "gibts_nicht") is None
    assert await tmp_storage.read_markdown("profile", "gibts_nicht") is None


async def test_list_entries(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    await tmp_storage.write_json("sessions", "2026-04-01", {"a": 1})
    await tmp_storage.write_json("sessions", "2026-04-02", {"b": 2})
    await tmp_storage.write_json("sessions", "2026-04-03", {"c": 3})

    entries = await tmp_storage.list_entries("sessions")
    assert entries == ["2026-04-01", "2026-04-02", "2026-04-03"]


async def test_list_entries_empty_category(tmp_storage: FileStorage):
    entries = await tmp_storage.list_entries("sessions")
    assert entries == []


async def test_write_dual(tmp_storage: FileStorage):
    await tmp_storage.ensure_dirs()
    data = {"status": "ok"}
    md = "# Status\n\nAlles gut."
    await tmp_storage.write_dual("logs", "dual_test", data, md)

    assert await tmp_storage.read_json("logs", "dual_test") == data
    assert await tmp_storage.read_markdown("logs", "dual_test") == md
