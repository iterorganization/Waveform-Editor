from types import SimpleNamespace

import holoviews as hv
import imas
import numpy as np
import panel as pn
import pytest

from tests.conftest import TEST_DD_VERSION
from waveform_editor.configuration import WaveformConfiguration
from waveform_editor.gui.shape_editor.reference_shape import ReferenceShape
from waveform_editor.gui.shape_editor.shape_editor import ShapeEditor

hv.extension("bokeh")
pn.config.notifications = True


@pytest.fixture
def uri(tmp_path):
    eq = imas.IDSFactory(TEST_DD_VERSION).equilibrium()
    eq.ids_properties.homogeneous_time = 1
    eq.time = [10.0]
    eq.vacuum_toroidal_field.r0 = 6.2
    eq.vacuum_toroidal_field.b0 = [-5.3]
    eq.time_slice.resize(1)
    ts = eq.time_slice[0]
    ts.global_quantities.ip = -1.76e6
    ts.profiles_1d.psi = np.linspace(0, 1, 5)
    ts.profiles_1d.dpressure_dpsi = np.ones(5)
    ts.profiles_1d.f_df_dpsi = np.ones(5)
    theta = np.linspace(0, 2 * np.pi, 20, endpoint=False)
    ts.boundary.outline.r = 6.2 + 2 * np.cos(theta)
    ts.boundary.outline.z = 3 * np.sin(theta)
    uri = f"imas:hdf5?path={tmp_path}/eq"
    with imas.DBEntry(uri, "w") as entry:
        entry.put(eq)
    return uri


@pytest.fixture
def editor():
    pn.state.notifications.clear()
    return ShapeEditor(SimpleNamespace(config=WaveformConfiguration()))


def messages(kind):
    return [
        n.message
        for n in pn.state.notifications.notifications
        if n.notification_type == kind
    ]


def set_reference(editor, uri, load_properties):
    reference = editor.plasma_shape.reference
    reference.load_properties = load_properties
    reference.source = ReferenceShape.SOURCE_IDS
    reference.input_outline.param.update(uri=uri, time=10.0)
    reference.set()
    assert reference.ip == -1.76e6


def test_reference_loads_properties(editor, uri):
    properties = editor.plasma_properties
    assert properties.scale_coil_currents
    set_reference(editor, uri, True)
    assert (properties._ids_source.uri, properties._ids_source.time) == (uri, 10.0)
    assert (properties.ip, properties.r0, properties.b0) == (-1.76e6, 6.2, -5.3)
    assert len(properties.psi_norm) == 5 and properties._ip.input_state == "from_ids"
    assert messages("warning") == []

    properties._ip.value = -1.5e7
    assert messages("warning") == [
        "Plasma current -15 MA differs from the reference equilibrium's -1.76 MA"
    ]
    properties._ip.value = -1.6e6
    assert len(messages("warning")) == 1


def test_reference_without_properties(editor, uri):
    set_reference(editor, uri, False)
    assert editor.plasma_properties.ip == -1.5e7
    assert messages("warning") == [
        "Plasma current -15 MA differs from the reference equilibrium's -1.76 MA"
    ]
    assert messages("info") == []  # no coil currents to scale before a NICE run


def test_limit_alert_names_ip(editor):
    pf_active = imas.IDSFactory(TEST_DD_VERSION).pf_active()
    pf_active.coil.resize(1)
    pf_active.coil[0].name = "PF1"
    pf_active.coil[0].current.data = [5e4]
    pf_active.coil[0].current_limit_max = [[2e4]]
    coils = editor.coil_currents
    coils.create_ui(pf_active)
    assert "at Ip" not in coils.limit_alert.object
    coils.sync_ui_with_pf_active(pf_active, -1.5e7)
    assert coils.limit_alert.object.startswith(
        "**The following coils are beyond their current limit at Ip = -15 MA:**"
    )
    assert messages("error")[-1].startswith(
        "Some coils are beyond their current limit at Ip = -15 MA,"
    )
    editor.plasma_properties._ip.value = -1.5e6
    assert (
        coils.coils[0].current == pytest.approx(5e3) and not coils.limit_alert.visible
    )
    assert messages("info") == [
        "Scaled the coil currents by 0.1 with the plasma current."
    ]
