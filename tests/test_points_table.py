from waveform_editor.gui.shape_editor.plasma_shape import PlasmaShape


def test_selection_follows_tabulator():
    # PlasmaShape holds deep copies of its tables, which must still follow their own
    # Tabulator rather than that of the table they were copied from
    table = PlasmaShape().points_table
    table.set_points([5, 6, 7], [0, 1, 2], [1, 2, 1])

    table.__panel__().selection = [2]  # as a click on a row does
    assert table.selection == [2]
    assert table.selected_points() == [2]

    table.select([0, 1])
    assert table.selection == [0, 1]


def test_add_point():
    # An added row only counts as a point once its R and Z are filled in
    table = PlasmaShape().points_table
    table.set_points([5], [0], [2])
    table.add_point()
    assert len(table.__panel__().value) == 2
    assert table.get_points() == ([5], [0], [2])
