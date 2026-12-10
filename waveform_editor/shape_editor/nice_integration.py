"""MUSCLE3/NICE orchestration with no GUI dependency."""

import asyncio
import multiprocessing
import multiprocessing.connection
import os
import signal
import subprocess
import tempfile
from collections.abc import Callable
from enum import Enum

import param
import ymmsl
from imas.ids_toplevel import IDSToplevel
from libmuscle import Instance, Message
from libmuscle.manager.manager import Manager
from ymmsl import Operator

from waveform_editor.settings import settings
from waveform_editor.shape_editor.nice_mesh import NiceMesh, has_grid

# YMMSL configuration for NICE inverse mode
_muscle3_inv_configuration = """
ymmsl_version: v0.2

models:
  shape_editor:
    components:
      shape_editor:
        description: Shape editor
        ports:
          o_i: [equilibrium_out, pf_active_out, pf_passive_out, wall_out, iron_core_out]
          s: [equilibrium_in, pf_active_in]
      nice_inv:
        description: NICE, inverse mode
        ports:
          f_init: [equilibrium_in, pf_active_in, pf_passive_in, wall_in, iron_core_in]
          o_f: [equilibrium_out, pf_active_out]

    conduits:
      shape_editor.equilibrium_out: nice_inv.equilibrium_in
      shape_editor.pf_passive_out: nice_inv.pf_passive_in
      shape_editor.pf_active_out: nice_inv.pf_active_in
      shape_editor.iron_core_out: nice_inv.iron_core_in
      shape_editor.wall_out: nice_inv.wall_in
      nice_inv.equilibrium_out: shape_editor.equilibrium_in
      nice_inv.pf_active_out: shape_editor.pf_active_in

settings:
  muscle_profile_level: none  # Disable profiling
  nice_inv.xml_path: {xml_path}
"""

# YMMSL configuration for NICE direct mode
_muscle3_dir_configuration = """
ymmsl_version: v0.2

models:
  shape_editor:
    components:
      shape_editor:
        description: Shape editor
        ports:
          o_i: [equilibrium_out, pf_active_out, pf_passive_out, wall_out, iron_core_out]
          s: [equilibrium_in]
      nice_dir:
        description: NICE, direct mode
        ports:
          f_init: [equilibrium_in, pf_active_in, pf_passive_in, wall_in, iron_core_in]
          o_f: [equilibrium_out]

    conduits:
      shape_editor.equilibrium_out: nice_dir.equilibrium_in
      shape_editor.pf_passive_out: nice_dir.pf_passive_in
      shape_editor.pf_active_out: nice_dir.pf_active_in
      shape_editor.iron_core_out: nice_dir.iron_core_in
      shape_editor.wall_out: nice_dir.wall_in
      nice_dir.equilibrium_out: shape_editor.equilibrium_in

settings:
  muscle_profile_level: none  # Disable profiling
  nice_dir.xml_path: {xml_path}
"""


def run_muscle3_communicator(
    server_location: str,
    pipe: multiprocessing.connection.Connection,
    is_direct_mode: bool,
):
    """Run MUSCLE3 actor for communicating with NICE."""
    os.environ["MUSCLE_INSTANCE"] = "shape_editor"
    os.environ["MUSCLE_MANAGER"] = server_location

    ports = {
        Operator.O_I: [
            "equilibrium_out",
            "pf_active_out",
            "pf_passive_out",
            "wall_out",
            "iron_core_out",
        ],
        Operator.S: ["equilibrium_in"],
    }
    if not is_direct_mode:
        ports[Operator.S].append("pf_active_in")

    instance = Instance(ports)

    while instance.reuse_instance():
        while True:
            data = pipe.recv()
            if data is None:  # data = None signals that we should stop
                break

            eq, pfa, pfp, wall, ic = data
            instance.send("equilibrium_out", Message(0.0, 0.0, data=eq))
            instance.send("pf_active_out", Message(0.0, 0.0, data=pfa))
            instance.send("pf_passive_out", Message(0.0, 0.0, data=pfp))
            instance.send("wall_out", Message(0.0, 0.0, data=wall))
            instance.send("iron_core_out", Message(0.0, 0.0, data=ic))

            # Wait for nice to process
            eq = instance.receive("equilibrium_in").data
            if not is_direct_mode:
                pfa = instance.receive("pf_active_in").data
            pipe.send((eq, pfa))


def run_muscle_manager(
    pipe: multiprocessing.connection.Connection, xml_path: str, is_direct_mode: bool
):
    """Run the muscle_manager with a given configuration."""
    config_str = (
        _muscle3_dir_configuration if is_direct_mode else _muscle3_inv_configuration
    )
    config = ymmsl.load(config_str.format(xml_path=xml_path))
    try:
        from ymmsl.v0_2 import resolve_timelines
    except ImportError:
        pass  # MUSCLE3 0.10 has no timelines
    else:
        # The manager of MUSCLE3 0.11 needs them, which muscle_manager resolves
        for model in config.models.values():
            resolve_timelines(model)
    manager = Manager(config)
    server_location = manager.get_server_location()
    pipe.send(server_location)
    pipe.recv()  # Blocks until we're instructed to stop
    pipe.close()
    manager.stop()


class Start(Enum):
    """The initial guess of a NICE run."""

    SCRATCH = "scratch"  # No initial, NICE starts from scratch
    MEMORY = "memory"  # The result of NICE's last run, still in its memory
    DATA = "data"  # A previous result, sent to NICE with the inputs


class NiceIntegration(param.Parameterized):
    """Core API for running NICE, submitting problems and getting the resulting
    equilibrium back.
    """

    muscle_manager_running = param.Boolean(doc="muscle_manager process is running")
    nice_running = param.Boolean(doc="NICE process is running")
    communicator_running = param.Boolean(
        doc="The process for communicating with NICE is running"
    )
    any_running = param.Boolean(doc="Any of the processes above is running")
    equilibrium = param.ClassSelector(class_=IDSToplevel)
    pf_active = param.ClassSelector(class_=IDSToplevel)
    mesh = param.ClassSelector(class_=NiceMesh, doc="The mesh the equilibrium lies on")

    processing = param.Boolean(doc="NICE is processing an equilibrium")
    converged = param.Boolean(
        default=False, doc="Whether the last run converged, so it can be warm started"
    )

    def __init__(
        self,
        imas_factory,
        on_output: Callable[[str | bytes], None],
        on_run_finished: Callable[[int | None], None],
    ):
        super().__init__()
        self.imas_factory = imas_factory
        self.on_output = on_output
        self.on_run_finished = on_run_finished
        self.last_run_successful = False
        self.running = False
        self.closing = False
        self.pf_active = None
        self._poll_task = None
        self._last_result = None

    def start_mode(self, is_direct_mode, warm_start):
        """What the next run starts from. A converged result NICE still holds is
        reused from memory, any other is sent to NICE, but only in direct mode.

        Args:
            is_direct_mode: Whether the next run is in direct mode.
            warm_start: Whether to start from the last converged result at all.
        """
        if not warm_start or not self.converged:
            return Start.SCRATCH
        if self.running and not self.closing and self.equilibrium is self._last_result:
            return Start.MEMORY
        return Start.DATA if is_direct_mode else Start.SCRATCH

    def _write_output(self, text: str | bytes):
        self.on_output(text)

    def create_communicator_protocol(self):
        """Instantiate protocol to handle NICE subprocess output."""
        return OutputCommunicatorProtocol(self._write_output)

    async def close(self):
        """Shutdown all running subprocesses and close any open files."""
        if not self.running or self.closing:
            return
        self.closing = True
        self.xml_config_file.close()

        if self._poll_task is not None:
            self._poll_task.cancel()
            self._poll_task = None

        # Stop communicator
        if self.communicator.is_alive():
            self.communicator_pipe.send(None)
        for _ in range(10):  # Wait at most 1 second before killing
            if not self.communicator.is_alive():
                break
            await asyncio.sleep(0.1)
        else:  # Kill the communicator if it didn't stop after 1 second
            self.communicator.kill()

        # Stop NICE
        if self.nice_transport is not None:
            if self.nice_transport.get_returncode() is None:
                self.nice_transport.send_signal(signal.SIGINT)  # Send Ctrl+C signal
            for _ in range(10):
                if self.nice_transport.get_returncode() is not None:
                    break
                await asyncio.sleep(0.1)
            else:  # Kill NICE if it didn't stop after 1 second
                self.nice_transport.kill()

        # Stop MUSCLE Manager
        self.manager_pipe.send(None)
        for _ in range(10):
            if not self.manager.is_alive():
                break
            await asyncio.sleep(0.1)
        else:  # Kill the muscle_manager if it didn't stop after 1 second
            self.manager.kill()

        # Cleanup
        self.processing = False
        self.communicator_pipe.close()
        self.manager_pipe.close()
        self.closing = self.running = False
        self._update_state()

    async def run(self, is_direct_mode=False):
        """Start NICE and the controlling processes."""
        if self.running:
            raise RuntimeError("Already running!")
        self.running = True
        self._last_result = None

        self.xml_config_file = tempfile.NamedTemporaryFile()  # noqa: SIM115

        # MUSCLE manager
        self.manager_pipe, pipe = multiprocessing.Pipe()
        self.manager = multiprocessing.Process(
            target=run_muscle_manager,
            args=[pipe, self.xml_config_file.name, is_direct_mode],
            name="MUSCLE Manager",
        )
        self.manager.start()
        manager_location = self.manager_pipe.recv()

        # MUSCLE3 communicator
        self.communicator_pipe, pipe = multiprocessing.Pipe()
        self.communicator = multiprocessing.Process(
            target=run_muscle3_communicator,
            args=[manager_location, pipe, is_direct_mode],
            name="NICE Communicator",
        )
        self.communicator.start()

        # NICE
        nice_env = os.environ.copy()
        nice_env.update(settings.nice.environment)
        nice_env["MUSCLE_MANAGER"] = manager_location

        if is_direct_mode:
            executable = settings.nice.dir_executable
            nice_env["MUSCLE_INSTANCE"] = "nice_dir"
        else:
            executable = settings.nice.inv_executable
            nice_env["MUSCLE_INSTANCE"] = "nice_inv"

        self._write_output(f"{os.getcwd()}$ {executable}\n")

        loop = asyncio.get_running_loop()
        try:
            self.nice_transport, self.nice_protocol = await loop.subprocess_exec(
                self.create_communicator_protocol,
                executable,
                env=nice_env,
                stdin=subprocess.DEVNULL,
            )
        except Exception as exc:
            self._write_output(str(exc) + "\n")
            self.nice_transport = self.nice_protocol = None
            self._update_state()
            await self.close()
            raise

        self._poll_task = asyncio.create_task(self._poll_state())
        self._update_state()

    async def _poll_state(self):
        """Periodically check subprocess state to keep param attributes up to date."""
        while self.running:
            self._update_state()
            await asyncio.sleep(0.5)

    def _update_state(self):
        """Check if subprocesses are still running."""
        self.muscle_manager_running = self.manager.is_alive()
        self.communicator_running = self.communicator.is_alive()
        self.nice_running = (
            self.nice_transport is not None
            and self.nice_transport.get_returncode() is None
        )
        self.any_running = (
            self.muscle_manager_running
            or self.communicator_running
            or self.nice_running
        )

    @param.depends("equilibrium", watch=True)
    def _update_converged(self):
        """Sets whether a NICE run has converged or not."""
        self.converged = bool(
            self.equilibrium is not None
            and self.equilibrium.code.output_flag[0] == 0
            and self.has_flux_map
        )

    @property
    def has_flux_map(self):
        """Whether the result has a poloidal flux and a mesh it lies on."""
        psi = self.equilibrium.time_slice[0].ggd[0].psi[0].values
        return self.mesh is not None and len(psi) > 0

    @param.depends("nice_running", watch=True)
    async def _nice_running_changed(self):
        if not self.nice_running:  # figure out why:
            retcode = self.nice_transport.get_returncode()
            # When not running, NICE was stopped on purpose, for instance by
            # pressing stop or by switching mode
            if self.running:
                self.last_run_successful = retcode == 0
                if not self.last_run_successful:
                    self.converged = False
                    self.on_run_finished(retcode)
            # Bold green on success, bold red on failure:
            color = "\033[32;1m" if retcode == 0 else "\033[31;1m"
            # Add signal description (if relevant), e.g. 'Segmentation fault'
            reason = f" ({signal.strsignal(-retcode)})" if retcode < 0 else ""
            self._write_output(
                f"{color}NICE exited with status={retcode}{reason}\033[0m\n"
            )
            # Cleanup after a crash
            await self.close()

    async def submit(
        self,
        xml_params: str,
        equilibrium: bytes,
        pf_active: bytes,
        pf_passive: bytes,
        wall: bytes,
        iron_core: bytes,
    ):
        """Submit a new equilibrium reconstruction job to NICE.

        Args:
            xml_params: NICE XML parameters
            equilibrium: Serialized equilibrium IDS
            pf_active: Serialized pf_active IDS
            pf_passive: Serialized pf_passive IDS
            wall: Serialized wall IDS
            iron_core: Serialized iron_core IDS
        """
        if self.processing:
            raise RuntimeError(
                "NICE is already processing an equilibrium reconstruction"
            )

        # Overwrite config file with new parameters
        self.xml_config_file.seek(0)
        self.xml_config_file.truncate()
        self.xml_config_file.write(xml_params.encode())
        self.xml_config_file.flush()

        # Push IDSs to NICE
        self.communicator_pipe.send(
            (equilibrium, pf_active, pf_passive, wall, iron_core)
        )
        self.processing = True

        # Wait until we have a result, or the communicator has stopped
        loop = asyncio.get_running_loop()
        readable = asyncio.Event()
        pipe_fd = self.communicator_pipe.fileno()
        loop.add_reader(pipe_fd, readable.set)
        try:
            await readable.wait()
        finally:
            loop.remove_reader(pipe_fd)
        try:
            eq, pfa = self.communicator_pipe.recv()
        except (EOFError, ConnectionResetError):  # NICE or communicator crashed
            self.processing = False
            return

        # Set output
        equilibrium = self.imas_factory.new("equilibrium")
        equilibrium.deserialize(eq)
        self._last_result = equilibrium
        pf_active = self.imas_factory.new("pf_active")
        pf_active.deserialize(pfa)
        # A warm started result has no grid, its mesh is that of the last result
        mesh = NiceMesh(equilibrium.grids_ggd) if has_grid(equilibrium) else self.mesh
        self.param.update(mesh=mesh, equilibrium=equilibrium, pf_active=pf_active)
        self.on_run_finished(None)
        self.processing = False


class OutputCommunicatorProtocol(asyncio.SubprocessProtocol):
    """Routes subprocess stdout/stderr to an output callback."""

    def __init__(self, on_output: Callable[[str | bytes], None]):
        self.on_output = on_output

    def pipe_data_received(self, fd, data):
        self.on_output(data)
