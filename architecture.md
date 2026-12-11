# Architecture

## Project direction

Build KiCad analysis tools that can support an autorouting orchestrator informed by electrical constraints and board design data.

Maintain this inventory throughout feature-branch iterations so compatibility and reuse decisions are documented before a pull request is requested.

## Implemented features and integration

### KiCad Tools launcher

One PCB Editor action in `plugins/kicad_tools` opens a modeless window with a tab for each tool. The plugin registers as `com.liamherlihy.kicad-tools`. `plugin.py` owns the IPC connection and the tabbed window. Each analysis tab receives the open board from the launcher and owns its UI and calculation workflow. The first tab is Via Impedance.

KiCad version-specific integration issues and verified workarounds are recorded in [kicad_issues.md](kicad_issues.md).

### Via impedance

The Via Impedance tab in `plugins/kicad_tools/via_impedance` reads selected vias, the physical stackup, and filled zone contours over KiCad IPC. `board_adapter.py` maps KiCad items to immutable inputs. `plane_geometry.py` recovers enclosed voids from filled, same-net copper, including fractured KiCad contours. `model.estimate()` and `model.stale_reasons()` use standard Python and can run outside KiCad. A future routing service can pass candidate `Antipad`, `Via`, `Copper`, and `Dielectric` inputs to the same model.

`history.py` appends one calculation to `<board>.via-impedance.sqlite3` beside each saved board. SQLite schema version 1 uses `analyses(id, via_key, calculated_at_utc, inputs_and_result)`. The key is the sorted KiCad UUID or UUID pair. The JSON payload records each via's net, XY position in nanometers, drill, land and layer span, plus the copper and dielectric stackup, chosen signal and reference layers, measured antipads by layer and plane net, model version, impedance, and stub lengths. Pair records carry the differential estimate and one impedance estimate for each via. Runtime history files are excluded from Git.

The window checks the most recent record for each via or pair on open and every two seconds while open. It compares the saved UUIDs, locations, via geometry, nets, stackup, model version, and measured antipads with live input. A missing or changed member makes the pair result stale. The reading uses KiCad's current fill, so refill after layout edits before recalculating. Manual-input records remain in history and appear stale until remeasured. KiCad stays editable while the window is open.

### Via profile

The Via Impedance tab builds a cross-section from the current calculation and opens it in a resizable window. `profile_data.py` uses the same copper depths and dielectric intervals as the model. `plane_geometry.py` supplies the actual filled-plane cut limits along board X for a single via or along the axis between the two via centers. The calculation logs those cut limits beside the impedance inputs so display data and the estimate come from the same snapshot.

The drawing labels the selected signal entry and exit, the reference layers and zone nets, and the widths of the antipad cuts. It shows nominal lands at selected connected layers and retains additional lands when the KiCad via padstack specifies them. Barrel wall thickness is schematic, and the horizontal and depth scales fit the window independently. [KiCad PCB Editor guide, via padstacks](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.pdf#page=77)

### Impedance equations and references

Model `layered-quasi-tem-v2` estimates a lossless, quasi-static impedance for uniform plated through-hole vias. The two selected reference layers need enclosed openings in their filled copper. The tool also measures any enclosing plane openings between the selected signal layers. A differential pair can have two separate openings on one layer and a shared opening on another. A single opening uses radial clearances around the via barrel. A shared opening uses chords through the pair midpoint, along and perpendicular to the pair axis.

| Quantity | Implemented equation | Source |
| --- | --- | --- |
| Equivalent circular opening | `c = 1 / mean(1 / ln(2 r_k / d))` and `D = d exp(c)`, where `r_k` is the first copper edge distance on each of 64 evenly spaced rays from the barrel center | Coax sector approximation with angular capacitances in parallel |
| Single or separate pair openings | `ℓ = c = ln(D / d)` for each via | [Steer, Microwave and RF Design II, §2.9, Coaxial Line](https://eng.libretexts.org/Bookshelves/Electrical_Engineering/Electronics/Microwave_and_RF_Design_II_-_Transmission_Lines_%28Steer%29/02%3A_Transmission_Lines/2.09%3A_Coaxial_Line) |
| Shared pair opening | `ℓ = acosh(s / d)` and `c = ln((W + L) / (2d))` for each via in odd mode | [Simonovich, A Method of Modeling Differential Vias, eqs. 14–16](https://smtnet.com/library/files/upload/Method_of_Modeling_Differential_Vias-mod-Iss2.1-Jan25-11.pdf#page=13) |
| Combined transition estimate | `Zvia = 60 √[Σ(t_j ℓ_j) / Σ(t_j εr_j / c_j)]` and `Zdiff = Zvia1 + Zvia2`. The displayed bulk Dk is `Σ(t_j εr_j) / Σ(t_j)`. | Quasi-static integration of normalized series inductance and shunt capacitance |
| Span and stub lengths | Center-to-center copper depths accumulate each intervening dielectric thickness and half the copper thickness at each end of a gap. A stub runs from a signal endpoint to the corresponding physical barrel endpoint. | KiCad physical stackup and selected layers |

`d` is the KiCad drill diameter used as the barrel outside-diameter proxy, `s` is the center-to-center pair pitch, and `W` and `L` are the measured shared opening width and length. Each dielectric section `t_j` is assigned to its nearest measured plane in depth, splitting at the midpoint between planes when necessary. Its Dk is `εr_j`. The coax approximation for separate pair openings assumes weak coupling through the copper between the openings. The combined estimate is for electrically short transitions. Layer-to-layer reflections, return path discontinuities, and frequency-dependent behavior call for a field solver. [AMD, Via Impedance Optimization](https://docs.amd.com/r/en-US/xapp1392-pcb-chan-design-guidelines/Via-Impedance-Optimization)
