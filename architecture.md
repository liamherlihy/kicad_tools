# Architecture

## Project direction

Build KiCad analysis tools that can support an autorouting orchestrator informed by electrical constraints and board design data.

Maintain this inventory throughout feature-branch iterations so compatibility and reuse decisions are documented before a pull request is requested.

## Implemented features and integration

### KiCad Tools launcher

One PCB Editor action in `plugins/kicad_tools` opens a modeless window with a tab for each tool. The plugin registers as `com.liamherlihy.kicad-tools`. `plugin.py` owns the IPC connection and the tabbed window. Each analysis tab receives the open board from the launcher and owns its UI and calculation workflow. The first tab is Via Impedance.

KiCad version-specific integration issues and verified workarounds are recorded in [kicad_issues.md](kicad_issues.md).

### Via impedance

The Via Impedance tab in `plugins/kicad_tools/via_impedance` reads selected vias and the live board stackup over KiCad IPC. `board_adapter.py` maps KiCad items to immutable `Via`, `Copper`, and `Dielectric` inputs. `model.estimate()` and `model.stale_reasons()` use standard Python and can run outside KiCad. A future routing service can pass candidate geometry to the same model and use the result and its assumptions to compare transitions.

`history.py` appends one calculation to `<board>.via-impedance.sqlite3` beside each saved board. SQLite schema version 1 uses `analyses(id, via_key, calculated_at_utc, inputs_and_result)`. The key is the sorted KiCad UUID or UUID pair. The JSON payload records each via's net, XY position in nanometers, drill, land and layer span, plus the copper and dielectric stackup, chosen signal and reference layers, antipad dimensions, model version, impedance, and stub lengths. Pair records carry the differential impedance and the odd-mode impedance of each symmetric via. Runtime history files are excluded from Git.

The window checks the most recent record for each via or pair on open and every two seconds while open. It compares the saved UUIDs, locations, via geometry, nets, full stackup snapshot, and model version with live input. A missing or changed member makes the pair result stale. Recalculation appends a record after the engineer reviews the inputs again. KiCad stays editable while the window is open.

### Impedance equations and references

Model `quasi-tem-v1` estimates a lossless, quasi-static impedance for uniform plated through-hole vias. The engineer supplies a circular antipad diameter for a single via or the width and full length of a shared oval for a symmetric pair. The selected reference layers document the return path used to choose those dimensions. The model uses the same clearance in its equivalent geometry and does not extract plane voids from zone shapes.

| Quantity | Implemented equation | Source |
| --- | --- | --- |
| Equivalent bulk relative permittivity | `εr = Σ(t_i εr_i) / Σ(t_i)` for the dielectric sublayers between the chosen signal layers | Thickness-weighted approximation of the stackup for this model |
| Single-ended estimate | `Zse = (60 / √εr) ln(D / d)` | [Steer, Microwave and RF Design II, §2.9, Coaxial Line](https://eng.libretexts.org/Bookshelves/Electrical_Engineering/Electronics/Microwave_and_RF_Design_II_-_Transmission_Lines_%28Steer%29/02%3A_Transmission_Lines/2.09%3A_Coaxial_Line) |
| Symmetric differential estimate | `Zodd = (60 / √εr) √[acosh(s / d) · ln((W + L) / (2d))]` and `Zdiff = 2 Zodd` | [Simonovich, A Method of Modeling Differential Vias, eqs. 14–16](https://smtnet.com/library/files/upload/Method_of_Modeling_Differential_Vias-mod-Iss2.1-Jan25-11.pdf#page=13) |
| Span and stub lengths | Center-to-center copper depths accumulate each intervening dielectric thickness and half the copper thickness at each end of a gap. A stub runs from a signal endpoint to the corresponding physical barrel endpoint. | KiCad physical stackup and selected layers |

`d` is the KiCad drill diameter used as the barrel outside-diameter proxy, `D` is the circular antipad diameter, `s` is the measured center-to-center pair pitch, and `W` and `L` are the shared oval width and full length. The differential estimate uses the paper's twin-rod inductance and elliptic coax capacitance approximation. The first version reports stub lengths separately. Layer-specific antipads, reference discontinuities, return-via geometry, copper plating tolerances, loss, launch fringing, and stub resonance require a richer model. [AMD, Via Impedance Optimization](https://docs.amd.com/r/en-US/xapp1392-pcb-chan-design-guidelines/Via-Impedance-Optimization)
