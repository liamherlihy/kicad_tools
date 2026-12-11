"""Read immutable inputs from the open PCB Editor via KiCad IPC."""

from pathlib import Path

from kipy.board_types import Via as KiCadVia
from kipy.proto.board.board_pb2 import BSLT_COPPER, BSLT_DIELECTRIC
from kipy.proto.board.board_types_pb2 import PST_NORMAL, VT_THROUGH
from kipy.proto.common.types import KIID, KiCadObjectType

from .model import Copper, Dielectric, Via


def history_path(board):
    if not board.name:
        raise ValueError("Save the board before logging via impedance.")
    path = Path(board.name)
    if not path.is_absolute():
        project_path = Path(board.get_project().path)
        if project_path.suffix.lower() in {".kicad_pro", ".pro"}:
            project_path = project_path.parent
        path = project_path / path
    if not path.is_absolute() or path.suffix.lower() != ".kicad_pcb" or not path.is_file():
        raise ValueError("Save the board before logging via impedance.")
    return path.with_suffix(".via-impedance.sqlite3")


def read_stackup(board):
    copper = []
    dielectrics = []
    for layer in board.get_stackup().layers:
        if layer.type == BSLT_COPPER:
            name = layer.user_name or board.get_layer_name(layer.layer)
            copper.append(Copper(layer.layer, name, layer.thickness, tuple(dielectrics)))
            dielectrics.clear()
        elif layer.type == BSLT_DIELECTRIC and layer.dielectric is not None:
            dielectrics.extend(Dielectric(item.thickness, item.epsilon_r, item.material_name, item.loss_tangent)
                               for item in layer.dielectric.layers)
    if len(copper) < 2:
        raise ValueError("KiCad did not return a physical stackup with at least two copper layers.")
    return tuple(copper)


def snapshot(via):
    padstack = via.padstack
    drill = padstack.drill
    pad_layers = padstack.copper_layers
    pad_nm = pad_layers[0].size.x if pad_layers else 0
    supported = (via.type == VT_THROUGH and padstack.type == PST_NORMAL
                 and bool(pad_layers) and len({(pad.size.x, pad.size.y) for pad in pad_layers}) == 1
                 and pad_nm == pad_layers[0].size.y
                 and not padstack.proto.secondary_drill.diameter.x_nm
                 and not padstack.proto.tertiary_drill.diameter.x_nm)
    return Via(via.id.value, via.position.x, via.position.y, via.net.name, via.drill_diameter,
               pad_nm, drill.start_layer, drill.end_layer, supported)


def selected_vias(board):
    return [snapshot(via) for via in board.get_selection(KiCadObjectType.KOT_PCB_VIA)]


def read_vias(board, ids):
    items = board.get_items_by_id([KIID(value=uuid) for uuid in sorted(ids)])
    return {item.id.value: snapshot(item) for item in items if isinstance(item, KiCadVia)}
