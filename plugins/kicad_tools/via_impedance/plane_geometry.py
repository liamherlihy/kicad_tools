"""Recover openings from the filled contours of connected copper zones."""

from collections import defaultdict
from math import cos, exp, hypot, log, sin, tau

from shapely import (GeometryCollection, LineString, MultiPolygon, Point, Polygon, distance, get_parts,
                     intersection, linestrings, make_valid, union_all)

from .model import Antipad, NM_PER_MM

RAY_DIRECTIONS = tuple((cos(tau * index / 64), sin(tau * index / 64)) for index in range(64))


def filled_plane_holes(contours):
    """Index openings by layer, plane net, and connected piece of copper."""
    copper_by_net = defaultdict(list)
    for layer_id, net, outline, holes in contours:
        shape = Polygon(outline, holes)
        # KiCad can encode a hole as a loop joined to the outline by a doubled edge.
        copper_by_net[layer_id, net].extend(polygons(shape if shape.is_valid else make_valid(shape)))

    layers = defaultdict(list)
    for (layer_id, net), copper in copper_by_net.items():
        for plane in polygons(union_all(copper)):
            if plane.interiors:
                layers[layer_id].append((net, tuple(Polygon(ring) for ring in plane.interiors)))
    return layers


def polygons(shape):
    if isinstance(shape, Polygon) and not shape.is_empty:
        yield shape
    elif isinstance(shape, (MultiPolygon, GeometryCollection)):
        for part in shape.geoms:
            yield from polygons(part)


def measurement_layers(stackup, signal_layers, reference_layers):
    layer_indexes = {layer.layer_id: index for index, layer in enumerate(stackup)}
    start, end = sorted(layer_indexes[layer] for layer in signal_layers)
    return set(reference_layers) | {layer.layer_id for layer in stackup[start + 1:end]}


def measure_antipads(plane_holes, stackup, vias, signal_layers, reference_layers, *, include_profile=False):
    """Measure the two selected reference planes and any enclosing planes between signal layers."""
    vias = sorted(vias, key=lambda via: via.uuid)
    centers = [Point(via.x_nm, via.y_nm) for via in vias]
    axis = section_axis(vias)
    required = set(reference_layers)
    candidate_layers = measurement_layers(stackup, signal_layers, reference_layers)
    openings = []
    for layer in stackup:
        if layer.layer_id not in candidate_layers:
            continue
        options = []
        for net, holes in plane_holes.get(layer.layer_id, ()):
            if any(net == via.net for via in vias):
                continue
            enclosed = [next((hole for hole in holes if hole.contains(center)
                              and hole.boundary.distance(center) > via.drill_nm / 2), None)
                        for center, via in zip(centers, vias)]
            if all(hole is not None for hole in enclosed):
                options.append((sum(hole.area for hole in enclosed), net, enclosed))
        if not options:
            if layer.layer_id in required:
                raise ValueError(f"No filled plane on {layer.name} encloses the selected via clearance. "
                                 "Refill the zones and check the selected reference layer.")
            continue

        _, net, holes = min(options, key=lambda option: (option[0], option[1]))
        if len(holes) == 2 and holes[0] is holes[1]:
            width, chord = shared_opening(holes[0], centers, axis)
            gaps = (chord_interval(chord, centers[0], axis),) if include_profile else ()
            openings.append(Antipad(layer.layer_id, net, width_mm=width, length_mm=mm(chord.length),
                                    profile_gaps_mm=gaps))
        else:
            diameters = tuple(equivalent_diameter(hole, center, via.drill_nm)
                              for hole, center, via in zip(holes, centers, vias))
            gaps = tuple(chord_interval(local_chord(hole, center, axis), centers[0], axis)
                         for hole, center in zip(holes, centers)) if include_profile else ()
            openings.append(Antipad(layer.layer_id, net, diameters_mm=diameters, profile_gaps_mm=gaps))
    return openings


def equivalent_diameter(hole, center, drill_nm):
    reach = ray_length(hole)
    origin = (center.x, center.y)
    rays = linestrings([(origin, (center.x + dx * reach, center.y + dy * reach)) for dx, dy in RAY_DIRECTIONS])
    radii = distance(center, intersection(rays, hole.boundary))
    # Angular sectors contribute to capacitance in parallel. Use the nearest edge on each ray.
    inverse_clearance = sum(1 / log(2 * radius / drill_nm) for radius in radii) / len(RAY_DIRECTIONS)
    return mm(drill_nm * exp(1 / inverse_clearance))


def section_axis(vias):
    if len(vias) == 1:
        return 1, 0
    first, second = vias
    dx, dy = second.x_nm - first.x_nm, second.y_nm - first.y_nm
    pitch = hypot(dx, dy)
    if pitch == 0:
        raise ValueError("Differential vias need distinct positions.")
    return dx / pitch, dy / pitch


def shared_opening(hole, centers, axis):
    first, second = centers
    midpoint = Point((first.x + second.x) / 2, (first.y + second.y) / 2)
    along = local_chord(hole, midpoint, axis)
    if any(along.distance(center) > 0.5 for center in centers):
        raise ValueError("The shared antipad has copper between the vias along their centerline.")
    across = local_chord(hole, midpoint, (-axis[1], axis[0]))
    return mm(across.length), along


def chord_interval(chord, origin, axis):
    start, end = (mm((x - origin.x) * axis[0] + (y - origin.y) * axis[1])
                  for x, y in (chord.coords[0], chord.coords[-1]))
    return min(start, end), max(start, end)


def local_chord(hole, center, axis):
    reach = ray_length(hole)
    dx, dy = (component * reach for component in axis)
    line = LineString([(center.x - dx, center.y - dy), (center.x + dx, center.y + dy)])
    chord = next((part for part in get_parts(hole.intersection(line)) if part.distance(center) <= 0.5), None)
    if chord is None:
        raise ValueError("The shared antipad has no continuous opening through the pair midpoint.")
    return chord


def ray_length(hole):
    left, bottom, right, top = hole.bounds
    return hypot(right - left, top - bottom) + 1


def mm(nanometers):
    return round(nanometers / NM_PER_MM, 6)
