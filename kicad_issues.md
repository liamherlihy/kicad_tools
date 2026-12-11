# KiCad integration issues

## KiCad 10.0.7 on Windows

### Plugin JSON passes schema validation but the toolbar action is missing

- **Symptom** The plugin passed the official JSON schema, but the PCB Editor did not register it or create its Python environment.
- **Cause** KiCad also validates reverse-DNS identifiers at runtime. The JSON schema permits `_`, but the runtime accepts only letters, digits, and internal hyphens in namespace segments. [KiCad identifier validation](https://docs.kicad.org/doxygen/api__plugin_8cpp_source.html)
- **Fix and verification** Changed the ID to `com.liamherlihy.kicad-tools`. KiCad discovered it and created the managed Python environment. The manifest has a regression test for the runtime rule.

### Isolated PCB Editor starts a first-run wizard

- **Symptom** A temporary KiCad profile opened the first-run wizard and IPC returned `KiCad is not ready to reply`.
- **Fix and verification** Populate the temporary versioned configuration directory with `kicad_common.json`, `pcbnew.json`, `fp-lib-table`, `sym-lib-table`, and `design-block-lib-table` before opening the test copy. Adding the missing design-block table allowed the copied board to open and respond over IPC.

### Reopening a stopped test session leaves IPC unavailable

- **Symptom** After the temporary editor was stopped, its board and project `.lck` files remained. The next session on that copy returned `KiCad is not ready to reply`.
- **Workaround and verification** Open a fresh copy of the `.kicad_pcb` and matching `.kicad_pro` in a new test directory. The new session opened the board and responded over IPC. Keep the real project's files and locks intact during movement tests.

### KiCad's bundled Python lacks the Tk extension

- **Symptom** Python could locate `tkinter`, but importing it failed with `ModuleNotFoundError: No module named '_tkinter'`.
- **Fix and verification** Declare `wxPython` in the IPC plugin's `requirements.txt`. The Windows KiCad-managed environment installed its compatible wheel and imported it successfully.

### IPC `RunAction` returns `RAS_INVALID` for the installed plugin action

- **Symptom** The board responded over IPC and KiCad had provisioned the plugin, but `run_action('com.liamherlihy.kicad-tools.open-tools')` returned `RAS_INVALID`.
- **Workaround and verification** Launch plugins from the PCB Editor's toolbar or external plugins menu. For the scripted smoke test, running the entrypoint in KiCad's managed environment against the isolated editor socket opened the KiCad Tools window.

### A filled zone can carry its holes in the outline contour

- **Symptom** `Zone.filled_polygons` returned no explicit holes for the filled planes on the test board. The contour still encoded the via clearances as loops attached by doubled edges.
- **Fix and verification** Reconstruct valid polygon rings before measuring openings. Shapely's linework repair recovered 151 holes from the largest filled contour on the test copy. Keep only the polygon output and exclude KiCad teardrop zones from plane measurements.

### Board queries can remain busy after a zone refill

- **Symptom** `refill_zones(block=True)` returned on the test board, and the following board query still received `AS_BUSY`.
- **Workaround and verification** Wait for a board-specific read such as `get_zones()` to succeed, with a bounded retry on `AS_BUSY`. This allowed the smoke test to measure the new clearance. The tool's monitor retries its board reads on the next timer tick.
