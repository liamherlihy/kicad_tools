"""KiCad-independent via impedance estimates with board dimensions in nanometers."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import acosh, hypot, isfinite, log, sqrt

NM_PER_MM = 1_000_000
MODEL_VERSION = "layered-quasi-tem-v2"
MANUAL_MODEL_VERSION = "quasi-tem-v1"


@dataclass(frozen=True)
class Dielectric:
    thickness_nm: int
    epsilon_r: float
    material: str = ""
    loss_tangent: float = 0.0


@dataclass(frozen=True)
class Copper:
    layer_id: int
    name: str
    thickness_nm: int
    dielectric_above: tuple[Dielectric, ...] = ()


@dataclass(frozen=True)
class Via:
    uuid: str
    x_nm: int
    y_nm: int
    net: str
    drill_nm: int
    pad_nm: int
    first_layer: int
    last_layer: int
    supported: bool = True
    land_mode: str = "connected"


@dataclass(frozen=True)
class Antipad:
    layer_id: int
    net: str
    # Separate openings are ordered by via UUID. A shared opening has width and length instead.
    diameters_mm: tuple[float, ...] = ()
    width_mm: float | None = None
    length_mm: float | None = None
    profile_gaps_mm: tuple[tuple[float, float], ...] = ()


def stackup_geometry(stackup):
    """Return copper centers and dielectric intervals measured from the first copper center."""
    depths_nm = [0]
    dielectric_sections = []
    for upper, lower in zip(stackup, stackup[1:]):
        gap = sum(material.thickness_nm for material in lower.dielectric_above)
        if gap <= 0 or any(material.thickness_nm < 0 for material in lower.dielectric_above):
            raise ValueError(f"Enter the physical dielectric thickness above {lower.name} in KiCad.")
        bottom = depths_nm[-1] + upper.thickness_nm / 2
        for material in lower.dielectric_above:
            top = bottom
            bottom += material.thickness_nm
            if bottom > top:
                dielectric_sections.append((top, bottom, material))
        depths_nm.append(bottom + lower.thickness_nm / 2)
    return depths_nm, dielectric_sections


def estimate(stackup, vias, signal_layers, reference_layers, antipad_width_mm=None,
             antipad_length_mm=None, *, antipads=None):
    """Estimate a transition from measured openings or the legacy uniform clearance inputs."""
    vias = sorted(vias, key=lambda via: via.uuid)
    if len(vias) not in (1, 2) or len({via.uuid for via in vias}) != len(vias):
        raise ValueError("Select one via or two distinct differential vias.")
    if any(not via.supported for via in vias):
        raise ValueError("This model requires a uniform plated through-hole via without backdrilling.")

    layer_indexes = {layer.layer_id: index for index, layer in enumerate(stackup)}
    if len(signal_layers) != 2 or len(reference_layers) != 2:
        raise ValueError("Choose two signal layers and their two reference layers.")
    if any(layer not in layer_indexes for layer in (*signal_layers, *reference_layers)):
        raise ValueError("Choose copper layers present in the physical stackup.")
    if any(signal == reference for signal, reference in zip(signal_layers, reference_layers)):
        raise ValueError("Each signal layer needs a different layer as its reference.")
    start, end = sorted(layer_indexes[layer] for layer in signal_layers)
    if start == end:
        raise ValueError("Choose two distinct signal layers.")

    via = vias[0]
    if (via.first_layer, via.last_layer) != (stackup[0].layer_id, stackup[-1].layer_id):
        raise ValueError("The via drill must span the physical copper stackup.")
    if via.drill_nm <= 0 or via.pad_nm < via.drill_nm:
        raise ValueError("The via needs valid drill and pad diameters.")

    depths_nm, dielectric_sections = stackup_geometry(stackup)

    materials = [material for layer in stackup[start + 1:end + 1]
                 for material in layer.dielectric_above if material.thickness_nm > 0]
    if any(not isfinite(material.epsilon_r) or material.epsilon_r < 1 for material in materials):
        raise ValueError("Enter a valid dielectric constant for every layer in the signal span.")
    dielectric_nm = sum(material.thickness_nm for material in materials)
    epsilon_r = sum(material.thickness_nm * material.epsilon_r for material in materials) / dielectric_nm

    drill_mm = via.drill_nm / NM_PER_MM
    pad_mm = via.pad_nm / NM_PER_MM
    pitch_mm = None
    if len(vias) == 2:
        other = vias[1]
        if via.net and other.net and via.net == other.net:
            raise ValueError("Choose vias from the two different nets of the differential pair.")
        if (other.drill_nm, other.pad_nm, other.first_layer, other.last_layer) != (
                via.drill_nm, via.pad_nm, via.first_layer, via.last_layer):
            raise ValueError("The differential model requires identical via dimensions and spans.")
        pitch_mm = hypot(via.x_nm - other.x_nm, via.y_nm - other.y_nm) / NM_PER_MM
        if pitch_mm <= pad_mm:
            raise ValueError("Differential via pads must be spaced apart.")

    if antipads is None:
        if antipad_width_mm is None or not isfinite(antipad_width_mm) or antipad_width_mm <= pad_mm:
            raise ValueError(f"Antipad width must exceed the {pad_mm:g} mm pad diameter.")
        if pitch_mm is None:
            antipad_length_mm = None
            uniform = Antipad(0, "", (antipad_width_mm,))
        else:
            if (antipad_length_mm is None or not isfinite(antipad_length_mm)
                    or antipad_length_mm < antipad_width_mm or antipad_length_mm <= pitch_mm + pad_mm):
                raise ValueError("Shared antipad length must span both pads and be at least its width.")
            uniform = Antipad(0, "", width_mm=antipad_width_mm, length_mm=antipad_length_mm)
        impedances = [60 * sqrt(inductance * clearance / epsilon_r)
                      for inductance, clearance in plane_factors(uniform, drill_mm, pitch_mm)]
        model_version = MANUAL_MODEL_VERSION
    else:
        antipads = tuple(antipads)
        measured = {opening.layer_id: opening for opening in antipads}
        if len(measured) != len(antipads):
            raise ValueError("Use one antipad measurement per layer.")
        if not set(reference_layers) <= measured.keys() or not measured.keys() <= layer_indexes.keys():
            raise ValueError("Measure an antipad on each selected reference layer.")
        planes = [(depth, measured[layer.layer_id]) for depth, layer in zip(depths_nm, stackup)
                  if layer.layer_id in measured]
        impedances = layered_impedances(planes, dielectric_sections, depths_nm[start],
                                       depths_nm[end], drill_mm, pitch_mm)
        antipad_width_mm = antipad_length_mm = None
        model_version = MODEL_VERSION

    return {
        "model_version": model_version,
        "vias": [asdict(via) for via in vias],
        "stackup": stackup_snapshot(stackup),
        "signal_layers": list(signal_layers),
        "reference_layers": list(reference_layers),
        "antipad_width_mm": antipad_width_mm,
        "antipad_length_mm": antipad_length_mm,
        "plane_antipads": antipad_snapshot(antipads or ()),
        "profile_gaps_mm": {str(opening.layer_id): [list(gap) for gap in opening.profile_gaps_mm]
                            for opening in antipads or () if opening.profile_gaps_mm},
        "pitch_mm": pitch_mm,
        "epsilon_r": epsilon_r,
        "signal_length_mm": (depths_nm[end] - depths_nm[start]) / NM_PER_MM,
        "stub_lengths_mm": [depths_nm[start] / NM_PER_MM, (depths_nm[-1] - depths_nm[end]) / NM_PER_MM],
        "via_ohms": {via.uuid: impedance for via, impedance in zip(vias, impedances)},
        "per_via_ohms": sum(impedances) / len(impedances),
        "differential_ohms": sum(impedances) if pitch_mm is not None else None,
    }


def plane_factors(opening, drill_mm, pitch_mm):
    """Return one normalized inductance and inverse capacitance factor per via."""
    if opening.diameters_mm:
        if len(opening.diameters_mm) != (1 if pitch_mm is None else 2):
            raise ValueError("Antipad diameters must match the analyzed vias.")
        if any(not isfinite(diameter) or diameter <= drill_mm for diameter in opening.diameters_mm):
            raise ValueError("The measured antipad must be larger than the barrel.")
        log_clearances = [log(diameter / drill_mm) for diameter in opening.diameters_mm]
        return [(factor, factor) for factor in log_clearances]

    width, length = opening.width_mm, opening.length_mm
    if (pitch_mm is None or width is None or length is None or not isfinite(width)
            or not isfinite(length) or width <= drill_mm or length <= pitch_mm + drill_mm):
        raise ValueError("The shared antipad must enclose both barrels.")
    clearance = log((width + length) / (2 * drill_mm))
    return [(acosh(pitch_mm / drill_mm), clearance)] * 2


def layered_impedances(planes, sections, start_nm, end_nm, drill_mm, pitch_mm):
    # A plane represents its nearest part of the axial span. Integrate the local L' and C' over the dielectric.
    boundaries = [start_nm, *((first[0] + second[0]) / 2 for first, second in zip(planes, planes[1:])), end_nm]
    inductance = [0.0] * (1 if pitch_mm is None else 2)
    capacitance = inductance.copy()
    for left, right, (_, opening) in zip(boundaries, boundaries[1:], planes):
        layers = [(max(0, min(right, end_nm, end) - max(left, start_nm, start)), material.epsilon_r)
                  for start, end, material in sections if start >= start_nm and end <= end_nm]
        thickness = sum(length for length, _ in layers)
        dielectric = sum(length * er for length, er in layers)
        for index, (inductance_factor, clearance) in enumerate(plane_factors(opening, drill_mm, pitch_mm)):
            inductance[index] += thickness * inductance_factor
            capacitance[index] += dielectric / clearance
    return [60 * sqrt(series / shunt) for series, shunt in zip(inductance, capacitance)]


def antipad_snapshot(antipads):
    return [dict(layer_id=opening.layer_id, net=opening.net, diameters_mm=list(opening.diameters_mm),
                 width_mm=opening.width_mm, length_mm=opening.length_mm)
            for opening in sorted(antipads, key=lambda opening: opening.layer_id)]


def stackup_snapshot(stackup):
    return [{"layer_id": layer.layer_id, "name": layer.name, "thickness_nm": layer.thickness_nm,
             "dielectric_above": [asdict(material) for material in layer.dielectric_above]}
            for layer in stackup]


def stale_reasons(record, current_vias, stackup, antipads=None):
    reasons = []
    if record["model_version"] != MODEL_VERSION:
        reasons.append("impedance model changed")
    if record["stackup"] != stackup_snapshot(stackup):
        reasons.append("stackup changed")
    if antipads is not None and record.get("plane_antipads") != antipad_snapshot(antipads):
        reasons.append("plane antipads changed")
    for saved in record["vias"]:
        current = current_vias.get(saved["uuid"])
        label = saved["net"] or saved["uuid"][:8]
        if current is None:
            reasons.append(f"{label} via missing")
            continue
        if (saved["x_nm"], saved["y_nm"]) != (current.x_nm, current.y_nm):
            reasons.append(f"{label} via moved")
        if any(field in saved and saved[field] != getattr(current, field) for field in (
                "net", "drill_nm", "pad_nm", "first_layer", "last_layer", "supported", "land_mode")):
            reasons.append(f"{label} via geometry or net changed")
    return reasons
