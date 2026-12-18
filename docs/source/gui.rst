.. _gui:

========================
Graphical User Interface
========================

The Waveform Editor provides a Graphical User Interface (GUI), with which you can:

* Create, load, edit, and save waveform configurations from YAML files.
* View plots of one or multiple waveforms simultaneously for comparison.
* Edit waveforms through a text editor with live plot updates and error
  highlighting.
* Export waveform data to various formats, including IDS, CSV, PNG, and PCSSP XML.
* Graphically edit and design the target plasma shape using NICE.

Launching the GUI
-----------------

The GUI can be launched using the following command in your terminal:

.. code-block:: bash

    waveform-editor gui


You can also optionally specify a YAML file to load on startup:

.. code-block:: bash

    waveform-editor gui /path/to/your/waveforms.yaml

.. note::

  This normally opens automatically in your default web browser. If it does not, 
  you can manually open the app in a web browser by going to the address printed in the terminal.
  For example, when the ``waveform-editor gui`` command has the following output, the app is running
  on the web address ``http://localhost:38895``.

  .. code-block:: console

      $ waveform-editor gui
      [...]
      Launching server at http://localhost:38895

Running on a remote machine
^^^^^^^^^^^^^^^^^^^^^^^^^^^

To run the GUI on a remote machine, such as a login node of a cluster, and use it
in the browser on your own machine, serve it on a unix socket and forward that over
SSH. 

.. code-block:: text

    Host cluster
        HostName login01.cluster.org
        LocalForward 127.0.0.1:5006 /home/%r/.waveform-editor.sock
        ExitOnForwardFailure no

Then log in with ``ssh cluster``, start the GUI on the socket, and open
``http://localhost:5006`` on your own machine:

.. code-block:: bash

    waveform-editor gui --socket

The socket is ``~/.waveform-editor.sock``, unless you give another path, as in
``--socket /path/to/my.sock``. If you forward another local port than 5006, pass it
as ``--local-port``, as the GUI only accepts connections from that port.

File Handling
-------------

All file operations are managed through the **File** menu located at the top of the
sidebar. This menu allows you to create, open, save, and export waveform
configurations. The name of the currently open file is displayed next to the menu.
An asterisk (``*``) next to the filename indicates that there are unsaved changes.

.. figure:: images/gui/file_menu.png

   File Menu Interface



Opening a Configuration file
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

You can start a new configuration or open an existing one from the sidebar's
**File** menu.

* To start a new, empty waveform configuration, click **File > ✏️ New**. 

* To load an existing waveform configuration from a YAML file, click
  **File > 📁 Open...**. This will open a file dialog where you can navigate to and
  select your ``.yaml`` file.

.. _saving_config:

Saving a Configuration
^^^^^^^^^^^^^^^^^^^^^^

You can save your work in two ways:

* **File > 💾 Save**: This option saves the current configuration to the currently
  open file. If you are working on a new, untitled configuration, it will trigger
  the "Save As" dialog instead.
* **File > 💾 Save As...**: This opens a file dialog, allowing you to save the
  current configuration to a new file or overwrite an existing one.

.. _export_config:

Exporting a Configuration
^^^^^^^^^^^^^^^^^^^^^^^^^

To export the waveform data, click **File > 📤 Export...**. This opens the export
dialog, which provides several options:

1.  **Output type**: Choose the desired format for the export.

    * **IDS**: Exports the data to an IMAS database entry. You must provide a valid
      IMAS URI.
    * **CSV**: Exports all waveforms into a single CSV file, with a time column
      and a column for each waveform. You must provide a valid output file path.
    * **PNG**: Exports a plot of each waveform as a separate PNG image file. You
      must provide a path to an output directory.
    * **PCSSP XML**: Exports the data into the PCSSP XML format.

2.  **Time Options**: Define the time points at which the waveforms will be
    evaluated. This is required for all export types except PNG with the "Default"
    option.

    * **Default** (only when exporting to PNG): Each waveform is plotted using its own automatically
      determined time array.
    * **Linspace**: Creates a linearly spaced time array from a **Start** time,
      **Stop** time, and the **Number of points**.
    * **CSV File**: Upload a CSV file containing a single row of comma-separated
      time values.
    * **Manual**: Manually enter a comma-separated list of time values (e.g.
      ``0, 0.5, 1.0``).


.. figure:: images/gui/export_dialog.png
   :width: 400px

   The export dialog

.. _edit_config:

Editing Configuration
---------------------

The main interface is divided into a sidebar for selection and a tabbed area for
viewing and editing. The workflow involves selecting waveforms in the sidebar and
then using the tabs to view or modify them.

.. |add_waveform_icon| image:: images/gui/add_waveform_icon.png
   :height: 24px
.. |remove_waveform_icon| image:: images/gui/remove_waveform_icon.png
   :height: 24px
.. |rename_waveform_icon| image:: images/gui/rename_waveform_icon.png
   :height: 24px
.. |select_all_icon| image:: images/gui/select_all_icon.png
   :height: 24px
.. |deselect_all_icon| image:: images/gui/deselect_all_icon.png
   :height: 24px
.. |add_group_icon| image:: images/gui/add_group_icon.png
   :height: 24px
.. |remove_group_icon| image:: images/gui/remove_group_icon.png
   :height: 24px
.. |clear_filter_icon| image:: images/gui/clear_filter_icon.png
   :height: 24px
.. |point_draw_tool| image:: images/gui/point_draw_tool.png
   :height: 24px

Waveform Selection Options
^^^^^^^^^^^^^^^^^^^^^^^^^^

The waveforms in the configuration are organized into hierarchical structure of groups,
For more details on the file format, see the :ref:`YAML File Format <yaml_format>` section.
This structure is visualized in the sidebar of the GUI.

For each group, a row of buttons provides several actions:

* |add_waveform_icon| **(Add new waveform)**: Creates a new, empty waveform within that group.
* |remove_waveform_icon| **(Remove selected waveforms)**: Deletes all selected waveforms within that
  group.
* |add_group_icon| **(Add new group)**: Creates a new subgroup.
* |select_all_icon| **(Select all)**: Selects all waveforms in the group (only available in the
  "View Waveforms" tab).
* |deselect_all_icon| **(Deselect all)**: Deselects all waveforms in the group.
* |remove_group_icon| **(Remove this group)**: Deletes the group and all its contents (waveforms and
  subgroups).
* |rename_waveform_icon| **(Rename waveform)**: Renames the single selected waveform in that group.


Filtering Waveforms
^^^^^^^^^^^^^^^^^^^

To quickly find specific waveforms in large configurations, a filter bar is
available at the top of the waveform selector sidebar.

As you type into the "Filter waveforms..." box, the waveforms will be filtered based on 
whether the names contain the typed text. The search is case-insensitive.

To return to the tree view, you can either clear the text from the filter bar
manually or click the **Clear filter** (|clear_filter_icon|) icon that appears next to it.

.. figure:: images/gui/waveform_filtering.png

   Filtering waveforms containing ``ec_launchers`` 
   for :ref:`this example configuration <example_config>`

Viewing and Editing Waveforms
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

The GUI provides two main tabs for working with waveforms: **View Waveforms**, and **Edit Waveforms**.

The **View Waveforms** tab allows you to plot multiple waveforms on the same axes
for comparison. In this mode, you can select multiple waveforms from the sidebar, 
and they will be displayed in the plot on the right.

The **Edit Waveforms** tab is designed for modifying a single, selected waveform.
This view is split into two sections:

* **Code Editor**: The YAML definition for the selected waveform is displayed here.
  You can directly edit the text, and the plot will update automatically. If
  there are syntax errors or inconsistencies in the waveform logic, an error or
  warning message will appear below the editor, and annotations will highlight
  the problematic lines.

.. figure:: images/gui/editor.png

   Example of an nbi waveform, showing the code editor containing the waveform YAML defition, 
   and the plot showing the waveform currently being editted.

* **Interactive Plot**: For waveforms with ``piecewise`` tendencies, the waveform can be
  updated by interacting with the plot. All changes are instantly reflected in the YAML code. 
  To interact with the plot, ensure you enable the **Point Draw Tool** (|point_draw_tool|). 
  You can:

  * **Add Points**: Click anywhere on the plot to add a new point. Note: it is not 
    possible to interactively add points before a piecewise tendency, or between two
    different piecewise tendencies.
  * **Move Points**: Select one or more point and drag to change their time and
    value.
  * **Remove Points**: Select one or more points and press **Backspace**.

Editing Global Properties
^^^^^^^^^^^^^^^^^^^^^^^^^

The **Edit Global Properties** tab allows you to configure settings that apply to
the entire configuration. Changing these updates the global properties
of the configuration. Information about the avilable properties can be found in the 
:ref:`Global properties <global_properties>` section.

.. figure:: images/gui/global_properties.png

   Example showing how to set the global properties

.. _plasma_shape_editor:

Plasma Shape Editor
-------------------

The Plasma Shape Editor provides an interactive interface for running the 
`NICE <https://gitlab.inria.fr/blfauger/nice>`__ (Newton direct and Inverse Computation 
for Equilibrium) solver. This allows you to design and analyze plasma equilibria by 
either specifying a target shape and finding the necessary coil currents (Inverse Mode) 
or by providing coil currents and calculating the resulting plasma shape (Direct Mode).

The interface is divided into two sections: a plotting area on the left that displays
the machine geometry and equilibrium results, with the metrics of the result below it,
and a control panel on the right with the run controls and the configuration options.

The zoom tool (magnifier) in the toolbar of the plot zooms the plot in on the limiter,
and out again on the whole machine. It is shown when the loaded wall has a limiter.

.. figure:: images/gui/plasma_shape_editor.png

   Overview of the Plasma Shape Editor

Operating Modes
^^^^^^^^^^^^^^^

NICE can be run in two modes, which can be selected using the toggle at the top 
of the control panel:

* **Inverse Mode**: You define a target plasma shape and properties, and NICE calculates 
  the required coil currents to achieve this equilibrium. You can also choose to 
  fix the current in a subset of coils.
* **Direct Mode**: You specify the currents for all coils, and NICE 
  calculates the resulting plasma equilibrium.

At the top of the control panel, you'll find **Run** and **Stop** buttons to start and 
terminate the NICE simulation.
If required inputs are missing, **Run** is disabled and a warning icon (⚠️) is shown next to
it: hover over it to see what is missing. The live output of NICE is shown in the
**Logging** tab.

Starting from the previous equilibrium
""""""""""""""""""""""""""""""""""""""

After a converged run, NICE starts the next run from its previous equilibrium to
improve convergence in many cases. However, sometimes the previous equilibrium is
in a bad state (too far from the desired output of the new run), which may cause NICE 
to not converge at all. In this case, you can choose **Run from scratch** from the 
dropdown next to the **Run** button to let NICE solve from scratch in this case.

Run history
"""""""""""

Every converged NICE result is stored in the session's run history. This allows 
you to return to a previous result that you were happy with. To do so, select a run in 
the **Run history** dropdown to restore it. This may be useful when you are iterating 
on the plasma shape using the direct mode, and NICE fails to converge. You can then load
the last valid result and retry a new configuration.

.. warning::
    The session history will only be stored for as long as the waveform editor server is alive.
    Whenever you close the server, the session history will be lost. The history is also cleared
    whenever the machine preset or a machine description URI changes.

Auto run
""""""""

With the **Auto run** switch on, NICE runs by itself whenever the plasma shape, plasma
properties or coil currents change. While auto run is enabled, the **Run** button is disabled.
Only the latest auto run of a series is kept in the run history.

.. _shape_metrics:

Metrics
"""""""

Below the plot, a table compares the shape of the result to the target shape: the
elongation, triangularity, upper and lower triangularity, edge safety factor, major
radius, vertical position and minor radius.

The table has three rows:

* **Target**: the metrics of the target shape.
* **Result**: the metrics of the equilibrium NICE calculated.
* **Difference**: the result minus the target.

In direct mode, which has no target shape, only the **Result** row is shown.

For the ITER and WEST :ref:`machine presets <machine_presets>`, the gaps between
the plasma and the machine are shown alongside them:

* **ITER**: the gaps g₁, g₂, g₄ and g₅, and the inboard and outboard boundary radius
  Rₘᵢₙ and Rₘₐₓ. Gaps g₁ and g₂ are distances from reference points
  on the divertor to the separatrix legs, so they are only measured for a diverted plasma.
* **WEST**: the radial outer gaps UROG, EROG and LROG, the inner gaps RIG and TIG, the
  top outer gap TOG, the distances of the x-points to the divertor dXlow and dXup, the
  distance to the baffle dbaffle, and the distance between the first and second
  separatrix on the outboard midplane dRsep.


.. _store_to_waveforms:

Store as waveforms
""""""""""""""""""

The table export button at the top of the control panel, next to the settings button,
stores the results of the last run in waveforms, at a time of your choosing. It shows
every quantity that is sent and stores each one in the waveform named after its IDS
path, for example ``pf_active/coil(1)/current/data`` or
``equilibrium/time_slice/boundary/elongation``. 

Each value is stored as a point in a :ref:`piecewise-linear-tendency` at the end of its
waveform, so the time must come after the last point of the waveforms it stores in.

Configuration Options
^^^^^^^^^^^^^^^^^^^^^

The inputs of a run are given in the tabs of the control panel:

* **Plasma Shape**: Target plasma shape when running NICE in **Inverse Mode**.
* **Plasma Properties**: Plasma characteristics, such as plasma current and p' / ff' profiles.
* **Coil Currents**: The currents through the active field coils.

The settings of the Plasma Shape Editor itself are in the **Settings menu**, opened
with the gear button at the top of the control panel. It has the following tabs:

* **Display**: Configuration for the plot.
* **Machine Presets**: The machine to run NICE for, and its machine description.
* **NICE Configuration**: The NICE executables, environment and parameters.

These are explained in detail in the sections below.

Display
"""""""
This contains options to change the visualization in the plotting area.
You can show or hide each plotting element: the contour lines and heatmap of the
poloidal flux, the mesh of NICE, the coils, the limiter and divertor, the vacuum
vessel, the passive structures, the iron core, the plasma facing components, the
x-point and o-point, the strike points, the separatrix and the target shape. For the ITER and WEST
presets, you can also show the gaps, of the target shape and of the resulting
shape. You can also choose how many contour levels to plot, and the opacity of the
heatmap. The display settings are kept between sessions.

.. _machine_presets:

Machine Presets
"""""""""""""""
This contains preset options for the ITER and WEST tokamaks. You can select the compute 
cluster that you're using, and then the tokamak to run NICE for. Note that these presets 
depend on machine description data that is (presently) available on the SDCC or WEST 
Partner Zone compute clusters. On any other compute environment, you can keep the default 
Custom and provide the URIs of the machine description yourself. The ITER and WEST presets
use their own NICE parameter file on any cluster. The Custom machine preset needs the path
to a NICE parameter file of your own.

NICE Configuration
""""""""""""""""""
This is where you set up the core parameters for NICE.

This section includes settings for:

* The file paths to the NICE executables for both *inverse* and *direct* modes.
  If you are using the NICE module, you can leave these at their default values: 
  ``nice_imas_inv_muscle3`` and ``nice_imas_dir_muscle3``.
  If you manually built NICE, these should point to the executables that were built in :ref:`this section <installing_nice>`. For example:
  ``path/to/nice/run/nice_imas_inv_muscle3`` and ``path/to/nice/run/nice_imas_dir_muscle3``
  for the inverse mode and direct mode executable paths respectively.
* Any environment variables that NICE requires. These are stored as a dictionary of strings.
  For example: ``{'LD_LIBRARY_PATH': '/home/user/.local/lib'}``

Below these, **NICE parameters** lists the parameters NICE is run with, alongside
the value it is shipped with. Edit a value there and it is kept between sessions and
applied to every run.

.. note::

  With ``outputForControl`` set to 1, NICE writes the A, B and C matrices of the
  linearized model as text files, relative to the directory the waveform editor was
  started from. In direct mode these are ``output/linModA.txt``, ``output/linModB.txt``
  and ``output/linModC.txt``, which are overwritten on every run. In inverse mode they
  are placed in a per-time subdirectory: ``output/linearModel_t<time>/linModA.txt``,
  and so on.

.. note::

  The settings in the NICE Configuration section are **persistent**. They are 
  automatically saved to a configuration file (by default located in ``$HOME/.config/waveform_editor.yaml``) 
  and will be reloaded each time you start the application.

Plasma Shape
""""""""""""
This tab is **only available in Inverse Mode** and is used to define the target
plasma boundary. You start from a reference shape, and then edit the target shape
from it.

**Reference shape**

Choose where the reference shape comes from, and press **Set reference shape**:

* **Machine default**: A typical shape of the selected :ref:`machine preset
  <machine_presets>`. Not available for a custom machine.
* **Equilibrium IDS**: The boundary outline of a time slice of an `equilibrium` IDS.
  Provide its URI, select a :ref:`time slice <equilibrium_time_slice>` and press
  **Load**.
* **NICE result**: The boundary outline of the last converged run.

Once set, the reference shape is drawn dashed in grey on the plot while you edit the 
target shape, which you can turn off with **Show reference shape**. 

**Target shape**

Once a reference shape is set, choose how to edit the target shape before you start a NICE run:

* **Reference shape**: The target shape is the reference shape itself, as it is.
* **Shape parameterisation**: Generates the shape from a set of geometric parameters:
  the minor radius, the plasma center, the elongation, the triangularity and the
  x-point. Alternatively, you can enable **Second x-point** for a double null shape with 
  an upper x-point as well, or disable **First x-point** for a limiter shape, whose
  lower half mirrors the upper half. When you first switch to it or to **Target gaps**, the
  parameters are fitted to the reference shape of an equilibrium. A notification warns
  you when the fit misses the reference shape by more than 0.5 cm.
* **Target gaps**: Only for the ITER and WEST presets. Edits the shape through
  sliders for its :ref:`gaps <shape_metrics>`, which start at the gaps of the
  current shape. Moving a slider fits the shape parameters to match the set gaps, and a
  notification warns you if the closest shape misses a gap. For ITER, the **Inner** and
  **Outer strike point** can be prescribed as well, starting at the reference points
  g₁ and g₂ are measured from: when enabled, they are given to NICE as extra points of
  the boundary, repeated **Strike-point weight** times, in every mode of the target
  shape, and the target g₁ and g₂ are their distances from the reference points.
  Without the **First x-point**, a limiter shape has no strike points: their inputs
  are hidden and they are not used, and they come back as they were with the x-point.
* **Edit as free points**: Turns the current target shape, including its weights and
  extra points, into a table of free points with their R, Z and weight, which you can
  then move, add and delete. **Fit parameterisation to points** goes back to
  the shape parameterisation, fitted to the weighted points. **Clear points** removes 
  all points.
  The weight of a point is the number of times it is repeated in the boundary given to
  NICE, so a higher weight pulls NICE more strongly towards it. Points can also be edited
  on the plot, using the **Point Draw Tool** (|point_draw_tool|): click to add a point,
  drag a point to move it, and select a point and press backspace to delete it.

**Fine tuning**

Except for free points, the boundary given to NICE can be refined further:

* **Boundary points**: The number of points the parameterised shape is made of. Not
  shown for the reference shape itself, which keeps its own points.
* **Emphasize a region**: Gives the boundary points a weight that follows a region
  along the boundary, set by its **Position** and **Spread** in degrees and its
  **Max weight**. The target shape is then colored by weight in the plot.
* **Add additional weighted points**: Adds points on top of the shape, for example to
  pin the strike points, in a table with their R, Z and weight. These can also be
  edited on the plot with the Point Draw Tool.

.. _equilibrium_time_slice:

When loading from an `equilibrium` IDS, here and in the Plasma Properties, the slider
shows the times the IDS holds a slice for. Select a time with the slider, or type it in the input next to it, which snaps to
the closest slice, and press **Load**.

.. _abg_parameterisation:

Plasma Properties
"""""""""""""""""
This contains settings for configuring the plasma's physical properties: the plasma
current (`Ip`), the reference major radius (`R0`), the toroidal field (`B0`), and the
p' and ff' profiles. They start at defaults for the selected :ref:`machine preset
<machine_presets>`, and can be set manually or loaded from an existing equilibrium.

* **Loading from an equilibrium IDS**: Provide the URI of an `equilibrium` IDS, select
  a :ref:`time slice <equilibrium_time_slice>` and press **Load**. All properties are
  then taken from the IDS and marked **from IDS**. A value you change afterwards is
  marked **edited**, and **Reset to IDS** puts it back. **Use parametric** replaces the
  profiles of the IDS by the parameterised profiles below.
* **Manually**: Set `Ip`, `R0`, and `B0` in their fields. The p' and ff' profiles
  are configured using the **alpha**, **beta**, and **gamma** parameters as described below.

.. math::

   \begin{aligned}
   p'(\psi_N) &\propto \frac{\beta}{r_0} \big(1 - \psi_N^\alpha\big)^\gamma \\
   ff'(\psi_N) &\propto (1 - \beta) \mu_0 r_0 \big(1 - \psi_N^\alpha\big)^\gamma
   \end{aligned}

Here, :math:`\psi_N` is the normalized poloidal magnetic flux, :math:`r_0` is the major 
radius of the vacuum chamber, and :math:`\mu_0` is constant magnetic permeability of vacuum.
Note, the actual p' and ff' will be scaled by NICE to satisfy the required total plasma current Ip.

The parameter **beta** is related to the poloidal beta, whereas **alpha** and **gamma** 
describe the peakage of the current profile. See equation 2.11 in `B. Cédric, et al. "CÉDRÈS: a free-boundary solver 
for the Grad–Shafranov equation." (2014) <https://inria.hal.science/hal-01088772/file/CedresRefPaper.pdf>`_

When a `tf` machine description is provided, **Set toroidal field by TF coil current**
is on by default: instead of `B0`, you set the current in the TF coils, and `B0` is
computed from it as :math:`B_0 = \mu_0 N I / (2 \pi R_0)`, with :math:`N` the total
number of turns of the TF coils in the `tf` IDS and :math:`I` the current in each turn.

**Scale coil currents with the plasma current** multiplies all coil currents by the
ratio of the new to the previous plasma current whenever you change `Ip`. For the same
profiles, this keeps the plasma shape, which is useful in direct mode. The currents are
scaled from the plasma current of the last NICE run, so NICE must have run first.

Coil Currents
"""""""""""""
This shows the coils defined in the `pf_active` IDS in a table, one row per coil. The
**Coil current [A]** cell is editable, and **Previous current [A]** shows the current
that went into the previous run. **Current limit [A]** is taken from the machine
description, the row will be highlighted if the coil current surpasses the allowed 
current limit. 

In **Inverse Mode**, each coil has a **Fix** checkbox. If you check it, the coil's
current is fixed to the value in its cell. Unchecked coils are free to change and
their currents will be calculated by NICE, starting from the value in the cell. After
a successful run, the table is updated to show the calculated currents.

Additionally, two more columns control how NICE penalizes the free coil currents:

* **Penalize to 0**: by default a coil is penalized towards the current it was loaded
  with, so NICE stays close to that current. Check this box to penalize it towards 0
  instead.
* **Penalty weight**: scales how far this coil's current may stray from what it is
  penalized towards. The default is 1. A value below 1 holds the current closer, a
  value above 1 lets it drift further.


