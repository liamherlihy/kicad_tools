"""KiCad-independent via impedance estimates with board dimensions in nanometers."""

from dataclasses import asdict, dataclass
from math import acosh, hypot, isfinite, log, sqrt

NM_PER_MM = 1_000_000
MODEL_VERSION = "quasi-tem-v1"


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


def estimate(stackup, vias, signal_layers, reference_layers, antipad_width_mm,
             antipad_length_mm=None):
    """Return a portable calculation record for a via or symmetric via pair."""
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

    gaps_nm = [0]
    for upper, lower in zip(stackup, stackup[1:]):
        gap = sum(material.thickness_nm for material in lower.dielectric_above)
        if gap <= 0 or any(material.thickness_nm < 0 for material in lower.dielectric_above):
            raise ValueError(f"Enter the physical dielectric thickness above {lower.name} in KiCad.")
        gaps_nm.append(gaps_nm[-1] + gap + (upper.thickness_nm + lower.thickness_nm) / 2)

    materials = [material for layer in stackup[start + 1:end + 1]
                 for material in layer.dielectric_above if material.thickness_nm > 0]
    if any(not isfinite(material.epsilon_r) or material.epsilon_r < 1 for material in materials):
        raise ValueError("Enter a valid dielectric constant for every layer in the signal span.")
    dielectric_nm = sum(material.thickness_nm for material in materials)
    epsilon_r = sum(material.thickness_nm * material.epsilon_r for material in materials) / dielectric_nm

    drill_mm = via.drill_nm / NM_PER_MM
    pad_mm = via.pad_nm / NM_PER_MM
    if not isfinite(antipad_width_mm) or antipad_width_mm <= pad_mm:
        raise ValueError(f"Antipad width must exceed the {pad_mm:g} mm pad diameter.")
    factor = 60 / sqrt(epsilon_r)
    pitch_mm = None
    if len(vias) == 1:
        per_via_ohms = factor * log(antipad_width_mm / drill_mm)
        differential_ohms = None
        antipad_length_mm = None
    else:
        other = vias[1]
        if via.net and other.net and via.net == other.net:
            raise ValueError("Choose vias from the two different nets of the differential pair.")
        if (other.drill_nm, other.pad_nm, other.first_layer, other.last_layer) != (
                via.drill_nm, via.pad_nm, via.first_layer, via.last_layer):
            raise ValueError("The differential model requires identical via dimensions and spans.")
        pitch_mm = hypot(via.x_nm - other.x_nm, via.y_nm - other.y_nm) / NM_PER_MM
        if pitch_mm <= pad_mm:
            raise ValueError("Differential via pads must be spaced apart.")
        if (antipad_length_mm is None or not isfinite(antipad_length_mm)
                or antipad_length_mm < antipad_width_mm or antipad_length_mm <= pitch_mm + pad_mm):
            raise ValueError("Shared antipad length must span both pads and be at least its width.")
        clearance = log((antipad_width_mm + antipad_length_mm) / (2 * drill_mm))
        per_via_ohms = factor * sqrt(acosh(pitch_mm / drill_mm) * clearance)
        differential_ohms = 2 * per_via_ohms

    return {
        "model_version": MODEL_VERSION,
        "vias": [asdict(via) for via in vias],
        "stackup": stackup_snapshot(stackup),
        "signal_layers": list(signal_layers),
        "reference_layers": list(reference_layers),
        "antipad_width_mm": antipad_width_mm,
        "antipad_length_mm": antipad_length_mm,
        "pitch_mm": pitch_mm,
        "epsilon_r": epsilon_r,
        "signal_length_mm": (gaps_nm[end] - gaps_nm[start]) / NM_PER_MM,
        "stub_lengths_mm": [gaps_nm[start] / NM_PER_MM, (gaps_nm[-1] - gaps_nm[end]) / NM_PER_MM],
        "per_via_ohms": per_via_ohms,
        "differential_ohms": differential_ohms,
    }


def stackup_snapshot(stackup):
    return [{"layer_id": layer.layer_id, "name": layer.name, "thickness_nm": layer.thickness_nm,
             "dielectric_above": [asdict(material) for material in layer.dielectric_above]}
            for layer in stackup]


def stale_reasons(record, current_vias, stackup):
    reasons = []
    if record["model_version"] != MODEL_VERSION:
        reasons.append("impedance model changed")
    if record["stackup"] != stackup_snapshot(stackup):
        reasons.append("stackup changed")
    for saved in record["vias"]:
        current = current_vias.get(saved["uuid"])
        label = saved["net"] or saved["uuid"][:8]
        if current is None:
            reasons.append(f"{label} via missing")
            continue
        if (saved["x_nm"], saved["y_nm"]) != (current.x_nm, current.y_nm):
            reasons.append(f"{label} via moved")
        if any(saved[field] != getattr(current, field) for field in (
                "net", "drill_nm", "pad_nm", "first_layer", "last_layer", "supported")):
            reasons.append(f"{label} via geometry or net changed")
    return reasons
