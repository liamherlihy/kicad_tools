# KiCad Tools

## Via Impedance

Estimate single-ended and differential impedance for plated through-hole vias from the open board's physical stackup. The calculator saves results beside the board and flags them when a via moves, is deleted, or changes geometry or net, or when the physical stackup changes.

### Install on Windows

1. Use KiCad 10.0.6 or newer. Enable **Preferences → Preferences → Plugins → Enable KiCad API**.
2. Copy the `plugins/kicad_tools` directory into `Documents\KiCad\10.0\plugins` under your Windows user profile. Use the corresponding `plugins` directory if you have customized KiCad's user data location.
3. Reopen the PCB Editor and let KiCad install the Python dependencies. Press the **KiCad Tools** toolbar button or choose **KiCad Tools** from the external plugins menu. The **Via Impedance** tab opens in the tools window.

### Calculate and monitor

1. Save the board. Set the dielectric thicknesses and Dk values in **Board Setup → Physical Stackup**.
2. In the editor, select one via or two matching vias from a differential pair. Open **KiCad Tools** or click **Read selected vias** in the existing window.
3. Choose the signal entry and exit layers and their corresponding reference layers. Enter the circular antipad diameter for a single via or the shared oval width and full length for a pair, in millimeters.
4. Click **Calculate and save**. The lower panel shows the latest result per via or pair and updates its status while the window is open. Reopen the tool to catch changes made while it was closed. For a stale result, select that via or pair again, reload the selection, review the clearances and layers, and recalculate.

The history file is `BoardName.via-impedance.sqlite3` beside `BoardName.kicad_pcb`. Use a 3D field solver for signoff and review the clearance inputs after changes to nearby copper or return paths. The equations and supported geometry are in [architecture.md](architecture.md).

### Run the model and history tests

```powershell
python -m unittest discover -s tests -v
```
