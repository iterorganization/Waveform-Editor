import logging

import param

from waveform_editor.segments import Segments
from waveform_editor.util import AVAILABLE_DD_VERSIONS, LATEST_DD_VERSION

logger = logging.getLogger(__name__)


class YamlGlobals(param.Parameterized):
    dd_version = param.Selector(
        label="DD Version",
        default=LATEST_DD_VERSION,
        objects=AVAILABLE_DD_VERSIONS,
        doc="IMAS Data Dictionary version",
    )
    machine_description = param.Dict(
        label="Machine Description URIs",
        default={},
        doc="Machine description URIs for each IDS.",
    )
    segments = param.ClassSelector(
        class_=Segments,
        default=Segments(),
        label="Segments",
        doc="The segments of the pulse in time order.",
        precedence=-1,
    )

    def __init__(self, **params):
        super().__init__(**params)

    def set_globals(self, params):
        """Update globals from a dictionary."""
        self.segments.load(params.get("segments", []))
        self.param.update(**{k: v for k, v in params.items() if k != "segments"})

    def reset(self):
        """Reset all parameters to their default values."""
        for p in self.param:
            if p not in ("name", "segments"):
                setattr(self, p, self.param[p].default)
        self.segments.load([])

    def get(self):
        """Return all parameters wrapped under 'globals' key."""
        # TODO: Comments in the globals are lost on save, as they are rebuilt here
        names = [p for p in self.param if p not in ("name", "segments")]
        values = {p: getattr(self, p) for p in names}
        if self.segments.items:  # no empty segment list in files without segments
            values["segments"] = self.segments.dump()
        return {"globals": values}
