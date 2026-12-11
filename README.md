# KiCad Tools

## Via Impedance

Estimate single-ended and differential impedance for plated through-hole vias from the open board's physical stackup and filled copper. The calculator saves results beside the board and flags them when a via moves or when its geometry, net, plane openings, or stackup change.

### Install on Windows

1. Use KiCad 10.0.6 or newer. Enable **Preferences → Preferences → Plugins → Enable KiCad API**.
2. Copy the `plugins/kicad_tools` directory into `Documents\KiCad\10.0\plugins` under your Windows user profile. Use the corresponding `plugins` directory if you have customized KiCad's user data location.
3. Reopen the PCB Editor and let KiCad install the Python dependencies. Press the **KiCad Tools** toolbar button or choose **KiCad Tools** from the external plugins menu. The **Via Impedance** tab opens in the tools window.

### Calculate and monitor

1. Save the board. Set the dielectric thicknesses and Dk values in **Board Setup → Physical Stackup**. Fill copper zones with **B** before calculating and refill them after layout edits.
2. In the editor, select one via or two matching vias from a differential pair. Open **KiCad Tools** or click **Read selected vias** in the existing window.
3. Choose the signal entry and exit layers and their corresponding reference layers.
4. Click **Calculate and save**. The result lists each measured layer, its zone net, and its equivalent circular diameter or shared opening dimensions in millimeters. A selected reference layer needs a filled copper zone that encloses the via clearance.
5. Click **View via profile…** to open the cross-section for that calculation. It shows the drill, plated barrel, lands, signal entry and exit, and the measured openings in the reference planes. A single via is cut along the board X axis. A pair is cut through both via centers.
6. The lower panel shows the latest result per via or pair and checks its status while the window is open. Reopen the tool to catch changes made while it was closed. For a stale result, refill the zones, reload the via selection, and recalculate.

The history file is `BoardName.via-impedance.sqlite3` beside `BoardName.kicad_pcb`. The estimate uses the currently filled zone outlines. Use a 3D field solver for signoff when the exact return path or frequency response matters. The equations and supported geometry are in [architecture.md](architecture.md).

### Run the model and history tests

```powershell
python -m pip install "shapely>=2.1,<3"
python -m unittest discover -s tests -v
```
