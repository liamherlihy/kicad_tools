"""Via impedance calculator and monitor tab."""

import sqlite3

from kipy.errors import ApiError
from shapely.errors import GEOSException
import wx

from . import board_adapter, history
from .model import NM_PER_MM, estimate, stale_reasons
from .plane_geometry import measure_antipads, measurement_layers
from .profile_data import build_profile
from .profile_view import ViaProfileWindow

ERRORS = (ApiError, GEOSException, OSError, ValueError, sqlite3.Error)


def via_label(via):
    return (f"{via['net'] or 'Unassigned'} [{via['uuid'][:8]}]  "
            f"({via['x_nm'] / NM_PER_MM:.3f}, {via['y_nm'] / NM_PER_MM:.3f}) mm")


def result_label(record):
    per_via = record["per_via_ohms"]
    differential = record["differential_ohms"]
    if differential is None:
        return f"{per_via:.1f} Ω single-ended"
    impedances = record.get("via_ohms", {}).values()
    if impedances:
        return f"{differential:.1f} Ω differential ({' / '.join(f'{z:.1f} Ω' for z in impedances)} per via)"
    return f"{differential:.1f} Ω differential ({per_via:.1f} Ω odd mode per via)"


def opening_label(opening):
    if opening["diameters_mm"]:
        diameters = " / ".join(f"⌀{diameter:.3f}" for diameter in opening["diameters_mm"])
        return f"{diameters} mm equivalent"
    return f"{opening['width_mm']:.3f} × {opening['length_mm']:.3f} mm shared opening"


class ViaImpedancePanel(wx.Panel):
    def __init__(self, parent, board):
        super().__init__(parent)
        self.board = board
        try:
            self.log_path = board_adapter.history_path(board)
        except ValueError:
            self.log_path = None
        self.stackup = ()
        self.vias = {}
        self.plane_cache = {}
        self.profile = None
        layout = wx.BoxSizer(wx.VERTICAL)

        load = wx.Button(self, label="Read selected vias")
        load.Bind(wx.EVT_BUTTON, self.load_selection)
        layout.Add(load, 0, wx.LEFT | wx.TOP, 12)
        self.selection = wx.StaticText(self, label="Select one via or a differential pair in the PCB Editor.")
        layout.Add(self.selection, 0, wx.EXPAND | wx.ALL, 12)

        form = wx.FlexGridSizer(cols=2, vgap=6, hgap=12)
        form.AddGrowableCol(1)
        self.layers = [wx.Choice(self) for _ in range(4)]
        for label, control in zip(("Signal entry layer", "Signal exit layer", "Entry reference layer",
                                   "Exit reference layer"), self.layers):
            form.Add(wx.StaticText(self, label=label), 0, wx.ALIGN_CENTER_VERTICAL)
            form.Add(control, 1, wx.EXPAND)
        layout.Add(form, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)

        layout.Add(wx.StaticText(self, label="Refill copper zones after layout changes before measuring."),
                   0, wx.LEFT | wx.TOP, 12)

        self.calculate_button = wx.Button(self, label="Calculate and save")
        self.calculate_button.Disable()
        self.calculate_button.Bind(wx.EVT_BUTTON, self.calculate)
        self.profile_button = wx.Button(self, label="View via profile…")
        self.profile_button.Disable()
        self.profile_button.Bind(wx.EVT_BUTTON, self.show_profile)
        actions = wx.BoxSizer(wx.HORIZONTAL)
        actions.Add(self.calculate_button, 0, wx.RIGHT, 8)
        actions.Add(self.profile_button, 0)
        layout.Add(actions, 0, wx.ALL, 12)
        self.result = wx.TextCtrl(self, style=wx.TE_READONLY | wx.TE_MULTILINE, size=(-1, 140))
        layout.Add(self.result, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)

        self.status = wx.StaticText(self, label="Checking saved results…")
        self.status.SetFont(self.status.GetFont().Bold())
        layout.Add(self.status, 0, wx.EXPAND | wx.ALL, 12)
        self.saved = wx.TextCtrl(self, style=wx.TE_READONLY | wx.TE_MULTILINE, size=(-1, 125))
        layout.Add(self.saved, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
        if self.log_path is not None:
            self.saved.SetToolTip(str(self.log_path))
        layout.Add(wx.StaticText(self, label="Saved results are checked while this window is open."),
                   0, wx.ALL, 12)
        self.SetSizer(layout)

        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.refresh_history, self.timer)
        self.Bind(wx.EVT_WINDOW_DESTROY, self.on_destroy)
        self.load_selection()
        self.refresh_history()
        if self.log_path is not None:
            self.timer.Start(2000)

    def load_selection(self, event=None):
        self.calculate_button.Disable()
        self.profile_button.Disable()
        self.profile = None
        self.result.ChangeValue("")
        self.vias = {}
        if self.log_path is None:
            self.selection.SetLabel("Save the board and reopen KiCad Tools to calculate and save results.")
            return
        try:
            vias = board_adapter.selected_vias(self.board)
            if len(vias) not in (1, 2):
                self.selection.SetLabel("Select one via or a differential pair in the PCB Editor.")
                return
            self.stackup = board_adapter.read_stackup(self.board)
            self.vias = {via.uuid: via for via in vias}
            saved = next((record for record in history.latest(self.log_path)
                          if {via["uuid"] for via in record["vias"]} == self.vias.keys()), None)
            first = vias[0]
            layers = (*saved["signal_layers"], *saved["reference_layers"]) if saved else (
                first.first_layer, first.last_layer, None, None)
            choices = {layer.layer_id: index for index, layer in enumerate(self.stackup)}
            for control, layer_id in zip(self.layers, layers):
                control.SetItems([layer.name for layer in self.stackup])
                control.SetSelection(choices.get(layer_id, wx.NOT_FOUND))

            self.selection.SetLabel("\n".join(via_label(vars(via)) for via in vias))
            self.calculate_button.Enable()
        except ERRORS as error:
            self.selection.SetLabel("Could not read the current via selection.")
            self.result.ChangeValue(str(error))
        finally:
            self.Layout()

    def calculate(self, event=None):
        self.profile_button.Disable()
        self.profile = None
        try:
            current = board_adapter.read_vias(self.board, self.vias)
            stackup = board_adapter.read_stackup(self.board)
            if current != self.vias or stackup != self.stackup:
                raise ValueError("The loaded vias or stackup changed. Read the selection again and review the inputs.")
            indexes = [control.GetSelection() for control in self.layers]
            if wx.NOT_FOUND in indexes:
                raise ValueError("Choose the entry and exit signal and reference layers.")
            entry, exit, entry_reference, exit_reference = [stackup[index].layer_id for index in indexes]
            signal = (entry, exit)
            references = (entry_reference, exit_reference)
            layers = measurement_layers(stackup, signal, references)
            plane_holes = board_adapter.read_plane_holes(self.board, layers, self.plane_cache)
            antipads = measure_antipads(plane_holes, stackup, current.values(), signal, references, include_profile=True)
            record = estimate(stackup, current.values(), signal, references, antipads=antipads)
            profile = build_profile(stackup, record)
            history.append(self.log_path, record)
        except ERRORS as error:
            self.result.ChangeValue(str(error))
            return
        self.profile = profile
        self.profile_button.Enable()
        top, bottom = record["stub_lengths_mm"]
        layer_openings = {opening["layer_id"]: opening for opening in record["plane_antipads"]}
        measurements = [f"{layer.name} ({layer_openings[layer.layer_id]['net']})  ·  "
                        f"{opening_label(layer_openings[layer.layer_id])}"
                        for layer in stackup if layer.layer_id in layer_openings]
        self.result.ChangeValue(f"Estimated {result_label(record)}\n"
                                f"Signal span {record['signal_length_mm']:.3f} mm  ·  "
                                f"Stubs {top:.3f} / {bottom:.3f} mm  ·  εr {record['epsilon_r']:.3f}\n\n"
                                + "\n".join(measurements))
        self.refresh_history(plane_holes=plane_holes, measured_layers=layers)

    def show_profile(self, _event):
        if self.profile is not None:
            ViaProfileWindow(self.GetTopLevelParent(), self.profile).Show()

    def refresh_history(self, event=None, *, plane_holes=None, measured_layers=()):
        if self.log_path is None:
            self.set_history("Via history is available after the board is saved.", "")
            return
        try:
            records = history.latest(self.log_path)
            if not records:
                self.set_history("No saved via calculations.", "")
                return
            ids = {via["uuid"] for record in records for via in record["vias"]}
            vias = board_adapter.read_vias(self.board, ids)
            stackup = board_adapter.read_stackup(self.board)
            checks = [(record, stale_reasons(record, vias, stackup)) for record in records]
            required = {layer for record, reasons in checks if not reasons
                        for layer in measurement_layers(stackup, record["signal_layers"], record["reference_layers"])}
            if required and not required.issubset(measured_layers):
                plane_holes = board_adapter.read_plane_holes(self.board, required, self.plane_cache)
            lines = []
            stale = 0
            for record, reasons in checks:
                if not reasons:
                    members = [vias[via["uuid"]] for via in record["vias"]]
                    try:
                        antipads = measure_antipads(plane_holes, stackup, members, record["signal_layers"],
                                                   record["reference_layers"])
                        reasons = stale_reasons(record, vias, stackup, antipads)
                    except ValueError as error:
                        reasons = [str(error)]
                if reasons:
                    stale += 1
                lines.append((not reasons, f"{'Stale' if reasons else 'Current'}  ·  {result_label(record)}\n"
                              + "\n".join(via_label(via) for via in record["vias"])
                              + ("\n" + "; ".join(reasons) if reasons else "")))
            status = f"Warning: {stale} saved result(s) need recalculation." if stale else "Saved results are current."
            self.set_history(status, "\n\n".join(line for _, line in sorted(lines)), warning=bool(stale))
        except ERRORS as error:
            message = f"Could not verify saved results: {error}"
            self.set_history("Saved result check unavailable. Retrying…", message, warning=True)

    def set_history(self, status, content, warning=False):
        self.status.SetLabel(status)
        self.status.SetForegroundColour(wx.Colour("#a53414") if warning else wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT))
        if self.saved.GetValue() != content:
            self.saved.ChangeValue(content)

    def on_destroy(self, event):
        if event.GetEventObject() is self:
            self.timer.Stop()
        event.Skip()
