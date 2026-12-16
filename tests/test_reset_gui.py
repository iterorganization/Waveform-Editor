import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import imas
import panel as pn
import pytest

from tests.conftest import TEST_DD_VERSION
from waveform_editor import settings
from waveform_editor.gui.main import WaveformEditorGui


@pytest.fixture
def editor(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "CONFIG_FILE", tmp_path / "waveform_editor.yaml")
    editor = WaveformEditorGui().shape_editor
    pf_active = imas.IDSFactory(TEST_DD_VERSION).pf_active()
    pf_active.coil.resize(2)
    for i, coil in enumerate(pf_active.coil):
        coil.name = f"PF{i}"
        coil.current.data = [1e3 * (i + 1)]
    editor.coil_currents.create_ui(pf_active)
    return editor


def test_reset_restores_session(editor):
    coils = editor.coil_currents
    coils.coils[0].current = 5e4
    coils.coils[0].fix_current = coils.coils[1].penalize_to_zero = True
    coils.reference_ip = -15e6
    editor.run_history = [None]
    editor.run_select.disabled = False
    with (
        patch.object(editor.communicator, "close", AsyncMock()) as close,
        patch.object(type(pn.state), "notifications", MagicMock()),
    ):
        asyncio.run(editor.reset_nice())
    close.assert_awaited_once()
    assert [c.current for c in coils.coils] == [1e3, 2e3]
    assert not any(c.fix_current or c.penalize_to_zero for c in coils.coils)
    assert coils.reference_ip is None
    assert editor.run_history == [] and editor.run_select.disabled
    assert editor.communicator.equilibrium is None
