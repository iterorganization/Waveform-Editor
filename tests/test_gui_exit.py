import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from waveform_editor import settings
from waveform_editor.gui.main import WaveformEditorGui


@pytest.fixture
def gui(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "CONFIG_FILE", tmp_path / "waveform_editor.yaml")
    return WaveformEditorGui()


def test_exit_asks_confirmation(gui):
    gui.exit()
    assert gui.confirm_modal.modal.open
    assert gui.confirm_modal.on_confirm == gui._shutdown


def test_shutdown_stops_servers(gui):
    with (
        patch.dict("panel.io.state.state._servers", {"id": None}),
        patch("panel.io.state.state.execute", side_effect=lambda cb: asyncio.run(cb())),
        patch("panel.io.state.state.kill_all_servers") as kill_all_servers,
        patch.object(gui.shape_editor, "stop_nice", AsyncMock()) as stop_nice,
    ):
        gui._shutdown()
    assert gui.exit_button.disabled
    stop_nice.assert_awaited_once()
    kill_all_servers.assert_called_once()
