import importlib.resources
import logging
import os
from pathlib import Path

import param
import yaml

logger = logging.getLogger(__name__)

_xdg = os.environ.get("XDG_CONFIG_HOME")
_config_home = Path(_xdg) if _xdg else Path.home() / ".config"
CONFIG_FILE = _config_home / "waveform_editor.yaml"


class MachineDescription(param.Parameterized):
    """Holds the URI and load state for a single machine description IDS."""

    uri = param.String()
    loaded = param.Boolean(default=False, precedence=-1)

    def __init__(self, ids_name: str, required=True, **params):
        super().__init__(**params)
        self.ids_name = ids_name
        self.required = required
        self.param.uri.label = f"'{ids_name}' machine description URI"
        self.custom_uri = ""


class NiceSettings(param.Parameterized):
    INVERSE_MODE = "NICE Inverse"
    DIRECT_MODE = "NICE Direct"
    PRESET_ITER = "ITER"
    PRESET_WEST = "WEST"
    CLUSTER_SDCC = "SDCC"
    CLUSTER_CEA = "WEST Partner Zone"
    CUSTOM = "Custom"

    # Machine description URIs of the presets, on each cluster
    # ruff: disable[E501]
    # TODO: Update URIs so they are from the MD database
    PRESET_URIS = {
        CLUSTER_SDCC: {
            PRESET_ITER: {
                "pf_active": "imas:hdf5?path=/home/ITER/schneim/public/imasdb/ITER_MD/4/666666/3",
                "pf_passive": "imas:hdf5?path=/home/ITER/schneim/public/imasdb/ITER_MD/4/666666/3",
                "wall": "imas:hdf5?path=/home/ITER/schneim/public/imasdb/ITER_MD/4/666666/3",
                "tf": "imas:hdf5?path=/home/ITER/schneim/public/imasdb/ITER_MD/4/666666/3",
            },
            PRESET_WEST: {
                "pf_active": "imas:hdf5?path=/home/ITER/schneim/public/imasdb/WEST_MD/4/555/1",
                "pf_passive": "imas:hdf5?path=/home/ITER/schneim/public/imasdb/WEST_MD/4/555/1",
                "wall": "imas:hdf5?path=/home/ITER/schneim/public/imasdb/WEST_MD/4/555/1",
                "iron_core": "imas:hdf5?path=/home/ITER/schneim/public/imasdb/WEST_MD/4/555/1",
            },
        },
        CLUSTER_CEA: {
            PRESET_ITER: {
                "pf_active": "imas:hdf5?path=/home/MS013565/public/imasdb/ITER/4/666666/3",
                "pf_passive": "imas:hdf5?path=/home/MS013565/public/imasdb/ITER/4/666666/3",
                "wall": "imas:hdf5?path=/home/MS013565/public/imasdb/ITER/4/666666/3",
                "tf": "imas:hdf5?path=/home/MS013565/public/imasdb/ITER/4/666666/3",
            },
            PRESET_WEST: {
                "pf_active": "imas:hdf5?path=/home/MS013565/public/imasdb/WEST_MD/4/555/1",
                "pf_passive": "imas:hdf5?path=/home/MS013565/public/imasdb/WEST_MD/4/555/1",
                "wall": "imas:hdf5?path=/home/MS013565/public/imasdb/WEST_MD/4/555/1",
                "iron_core": "imas:hdf5?path=/home/MS013565/public/imasdb/WEST_MD/4/555/1",
            },
        },
    }
    # ruff: enable[E501]

    # The NICE parameters of each preset
    PRESET_PARAM_XML = {PRESET_ITER: "param_iter.xml", PRESET_WEST: "param_west.xml"}

    cluster = param.Selector(
        default=CUSTOM,
        objects=[CLUSTER_SDCC, CLUSTER_CEA, CUSTOM],
        label="Cluster",
        doc="The cluster the machine description data of the presets is read on",
    )
    machine_preset = param.Selector(default=CUSTOM, label="Machine Preset")
    inv_executable = param.String(
        default="nice_imas_inv_muscle3",
        label="NICE inverse executable path",
        doc="Path to NICE inverse IMAS MUSCLE3 executable",
    )
    dir_executable = param.String(
        default="nice_imas_dir_muscle3",
        label="NICE direct executable path",
        doc="Path to NICE direct IMAS MUSCLE3 executable",
    )
    environment = param.Dict(
        default={},
        label="NICE environment variables",
        doc="Environment variables for NICE",
    )

    md_pf_active = param.ClassSelector(
        class_=MachineDescription,
        default=MachineDescription("pf_active"),
        precedence=-1,
    )
    md_pf_passive = param.ClassSelector(
        class_=MachineDescription,
        default=MachineDescription("pf_passive"),
        precedence=-1,
    )
    md_wall = param.ClassSelector(
        class_=MachineDescription,
        default=MachineDescription("wall"),
        precedence=-1,
    )
    md_iron_core = param.ClassSelector(
        class_=MachineDescription,
        default=MachineDescription("iron_core", required=False),
        precedence=-1,
    )
    md_tf = param.ClassSelector(
        class_=MachineDescription,
        default=MachineDescription("tf", required=False),
        precedence=-1,
    )

    custom_param_xml = param.String(
        default="",
        label="NICE parameter file",
        doc="Path to the NICE parameter file of the Custom machine preset",
    )
    xml_parameters = param.Dict(
        default={},
        label="NICE parameters",
        doc="Values to set in NICE's parameter file, by machine preset and by "
        "parameter name. The parameters the shape editor computes itself are not "
        "among them",
    )
    extract_linear_model = param.Boolean(
        default=False,
        label="Extract linear model",
        doc="Let NICE write the matrices of the linearized model to disk. The matrices "
        "are stored in the 'output/' directory in the current working directory.",
    )
    mode = param.Selector(
        objects=[INVERSE_MODE, DIRECT_MODE], default=INVERSE_MODE, precedence=-1
    )
    are_required_filled = param.Boolean(precedence=-1)
    is_direct_mode = param.Boolean(precedence=-1)
    is_inverse_mode = param.Boolean(precedence=-1)

    def __init__(self, **params):
        super().__init__(**params)
        self.machine_descriptions = (
            self.md_pf_active,
            self.md_pf_passive,
            self.md_wall,
            self.md_iron_core,
            self.md_tf,
        )

        for md in self.machine_descriptions:
            md.param.watch(self._check_required_params_filled, ["uri", "loaded"])
            md.param.watch(self._sync_custom_uri, ["uri"])
        self.param.watch(
            self._check_required_params_filled,
            [
                "inv_executable",
                "dir_executable",
                "mode",
                "machine_preset",
                "custom_param_xml",
            ],
        )
        self._update_presets()

    @param.depends("cluster", watch=True)
    def _update_presets(self):
        """Offer the presets of the cluster, with their URIs on it."""
        self._available_presets = self.PRESET_URIS.get(self.cluster, {})
        presets = [*self._available_presets, self.CUSTOM]
        if not self._available_presets:
            presets = [*self.PRESET_PARAM_XML, self.CUSTOM]
        self.param.machine_preset.objects = presets
        if self.machine_preset not in self._available_presets:
            self.machine_preset = presets[0]
        # Also when the preset is unchanged, its URIs are those of the new cluster
        self.set_machine_preset()

    @param.depends("mode", watch=True, on_init=True)
    def set_mode_flags(self):
        self.is_direct_mode = self.mode == self.DIRECT_MODE
        self.is_inverse_mode = self.mode == self.INVERSE_MODE

    @param.depends("machine_preset", watch=True)
    def set_machine_preset(self):
        preset = self._available_presets.get(self.machine_preset)
        for md in self.machine_descriptions:
            md.uri = md.custom_uri if preset is None else preset.get(md.ids_name, "")

    def has_custom_uris(self):
        """Whether the machine descriptions are the user's, not those of a cluster."""
        return self.machine_preset not in self._available_presets

    def param_xml(self):
        """The NICE parameters of the selected machine preset, as XML text."""
        if self.machine_preset == self.CUSTOM:
            return Path(self.custom_param_xml).read_text()
        return (
            importlib.resources.files("waveform_editor.shape_editor.xml_param")
            .joinpath(self.PRESET_PARAM_XML[self.machine_preset])
            .read_text()
        )

    def missing_param_xml(self):
        """Whether the Custom machine preset has no NICE parameter file set."""
        return self.machine_preset == self.CUSTOM and not self.custom_param_xml

    def preset_xml_parameters(self):
        """The NICE parameters set for the selected machine preset, by name."""
        return self.xml_parameters.get(self.machine_preset, {})

    def set_preset_xml_parameters(self, parameters):
        """Set the NICE parameters of the selected machine preset, by name."""
        self.xml_parameters = {**self.xml_parameters, self.machine_preset: parameters}

    def _check_required_params_filled(self, *events):
        if self.missing_param_xml() or not all(
            md.uri and md.loaded for md in self.machine_descriptions if md.required
        ):
            self.are_required_filled = False
            return

        if self.mode == self.INVERSE_MODE:
            self.are_required_filled = bool(self.inv_executable)
        else:
            self.are_required_filled = bool(self.dir_executable)

    def apply_settings(self, params):
        """Update parameters from a dictionary, skipping unknown keys."""
        for md in self.machine_descriptions:
            md_name = f"md_{md.ids_name}"
            if md_name in params:
                md.uri = md.custom_uri = params.pop(md_name)
        if "cluster" in params:  # First, as the presets on offer depend on it
            self.cluster = params.pop("cluster")
        for key in list(params):
            if key not in self.param or key == "name":
                logger.warning(f"Removing unknown NICE setting: {key}")
                params.pop(key)
        self.param.update(**params)

    def _sync_custom_uri(self, event):
        if self.has_custom_uris():
            event.obj.custom_uri = event.new

    def to_dict(self):
        """Returns a dictionary representation of current parameter values, excluding
        params with a precendence of -1."""
        result = {}
        for p in self.param:
            param_obj = self.param[p]
            if p != "name" and param_obj.precedence != -1:
                result[p] = getattr(self, p)

        for md in self.machine_descriptions:
            result[f"md_{md.ids_name}"] = md.custom_uri

        return result


class DisplaySettings(param.Parameterized):
    """Display setting that determine what is visualized in the plotting window."""

    show_contour = param.Boolean(default=True, label="Show contour lines")
    levels = param.Integer(
        default=20, bounds=(1, 200), label="Number of contour levels"
    )
    show_heatmap = param.Boolean(default=False, label="Show heatmap")
    show_mesh = param.Boolean(default=False, label="Show mesh")
    show_colorbar = param.Boolean(default=False, label="Show colorbar")
    heatmap_alpha = param.Number(
        default=0.7, bounds=(0.0, 1.0), step=0.05, label="Heatmap opacity"
    )
    show_coils = param.Boolean(default=True, label="Show coils")
    show_wall = param.Boolean(default=True, label="Show limiter and divertor")
    show_vacuum_vessel = param.Boolean(
        default=True, label="Show inner and outer vacuum vessel"
    )
    show_passive_structures = param.Boolean(
        default=True, label="Show passive structures"
    )
    show_iron_core = param.Boolean(default=True, label="Show iron core")
    show_plasma_facing_components = param.Boolean(
        default=True, label="Show plasma facing components"
    )
    show_xo = param.Boolean(default=True, label="Show x-point and o-point")
    show_strike_points = param.Boolean(default=True, label="Show strike points")
    show_separatrix = param.Boolean(default=True, label="Show separatrix")
    show_target_shape = param.Boolean(default=True, label="Show target shape")
    show_target_gaps = param.Boolean(default=True, label="Show target shape gaps")
    show_result_gaps = param.Boolean(default=True, label="Show resulting shape gaps")
    show_reference_shape = param.Boolean(default=True, label="Show reference shape")

    def apply_settings(self, params):
        """Update parameters from a dictionary, skipping unknown keys."""
        for key in list(params):
            if key not in self.param or key == "name":
                logger.warning(f"Removing unknown display setting: {key}")
                params.pop(key)
        self.param.update(**params)

    def to_dict(self):
        """Returns a dictionary representation of current parameter values."""
        return {p: getattr(self, p) for p in self.param if p != "name"}


class UserSettings(param.Parameterized):
    gs_solver = param.Selector(objects=["NICE"], default="NICE")

    nice = param.ClassSelector(class_=NiceSettings, default=NiceSettings())
    display = param.ClassSelector(class_=DisplaySettings, default=DisplaySettings())

    def __init__(self, **params):
        super().__init__(**params)
        self._load_settings()
        self._save_settings()
        self.param.watch(self._save_settings, list(self.param))
        self.nice.param.watch(self._save_settings, list(self.nice.param))
        self.display.param.watch(self._save_settings, list(self.display.param))
        for md in self.nice.machine_descriptions:
            md.param.watch(self._save_settings, ["uri"])

    def _load_settings(self):
        """Load settings from disk and apply them to the current instance."""
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE) as f:
                settings = yaml.safe_load(f) or {}
        else:
            settings = {}

        if "nice" in settings:
            self.nice.apply_settings(settings["nice"])

        if "display" in settings:
            self.display.apply_settings(settings["display"])

        base_settings = {
            k: v for k, v in settings.items() if k not in ("nice", "display")
        }
        for key in list(base_settings):
            if key not in self.param or key in ("name", "nice", "display"):
                logger.warning(f"Removing unknown setting: {key}")
                base_settings.pop(key)
        self.param.update(**base_settings)

    def _save_settings(self, event=None):
        """Serialize current configuration to disk in YAML format."""
        config = {
            p: getattr(self, p)
            for p in self.param
            if p not in ("name", "nice", "display")
        }
        config["display"] = self.display.to_dict()

        if self.gs_solver == "NICE":
            config["nice"] = self.nice.to_dict()

        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_FILE, "w") as f:
            yaml.safe_dump(config, f)
        logger.debug(f"Saved options to {CONFIG_FILE}")


settings = UserSettings()  # Global config object
