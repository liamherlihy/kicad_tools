"""Cross-section geometry from the same board snapshot as the impedance result."""

from dataclasses import dataclass

from .model import NM_PER_MM, stackup_geometry


@dataclass(frozen=True)
class ProfileVia:
    name: str
    center_mm: float
    drill_mm: float
    pad_mm: float
    top_mm: float
    bottom_mm: float


@dataclass(frozen=True)
class ProfileLayer:
    name: str
    depth_mm: float
    thickness_mm: float
    signal_role: str
    reference_role: str
    plane_net: str
    gaps_mm: tuple[tuple[float, float], ...]
    land_indexes: tuple[int, ...]


@dataclass(frozen=True)
class ViaProfile:
    vias: tuple[ProfileVia, ...]
    layers: tuple[ProfileLayer, ...]
    dielectric_bands_mm: tuple[tuple[float, float], ...]
    board_thickness_mm: float


def build_profile(stackup, record):
    depths, dielectrics = stackup_geometry(stackup)
    shift = stackup[0].thickness_nm / 2
    layer_indexes = {layer.layer_id: index for index, layer in enumerate(stackup)}
    layer_depths = [(depth + shift) / NM_PER_MM for depth in depths]
    copper_thicknesses = [layer.thickness_nm / NM_PER_MM for layer in stackup]
    signal_in, signal_out = record["signal_layers"]
    ref_in, ref_out = record["reference_layers"]
    reference_roles = {ref_in: "Entry reference", ref_out: "Exit reference"}
    if ref_in == ref_out:
        reference_roles[ref_in] = "Entry and exit reference"
    plane_nets = {opening["layer_id"]: opening["net"] for opening in record["plane_antipads"]}

    vias = []
    lands = [[] for _ in stackup]
    for index, via in enumerate(record["vias"]):
        start, end = sorted(layer_indexes[layer] for layer in (via["first_layer"], via["last_layer"]))
        mode = via.get("land_mode", "connected")
        for copper_index in range(start, end + 1):
            selected = stackup[copper_index].layer_id in (signal_in, signal_out)
            physical_end = copper_index in (start, end)
            if (mode == "all" or (mode != "ends" and selected)
                    or (mode in ("ends", "ends-and-connected") and physical_end)):
                lands[copper_index].append(index)
        vias.append(ProfileVia(via["net"] or f"Via {index + 1}", 0 if index == 0 else record["pitch_mm"],
                               via["drill_nm"] / NM_PER_MM, via["pad_nm"] / NM_PER_MM,
                               layer_depths[start] - copper_thicknesses[start] / 2,
                               layer_depths[end] + copper_thicknesses[end] / 2))

    signal_roles = {signal_in: "Signal entry", signal_out: "Signal exit"}
    gaps = record.get("profile_gaps_mm", {})
    layers = tuple(ProfileLayer(layer.name, layer_depths[index], copper_thicknesses[index],
                                signal_roles.get(layer.layer_id, ""), reference_roles.get(layer.layer_id, ""),
                                plane_nets.get(layer.layer_id, ""),
                                tuple(tuple(gap) for gap in gaps.get(str(layer.layer_id), ())), tuple(lands[index]))
                   for index, layer in enumerate(stackup))
    bands = tuple(((top + shift) / NM_PER_MM, (bottom + shift) / NM_PER_MM)
                  for top, bottom, _ in dielectrics)
    return ViaProfile(tuple(vias), layers, bands, layer_depths[-1] + copper_thicknesses[-1] / 2)
