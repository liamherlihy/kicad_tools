# Project log

## 2026-12-11

- Initialized the KiCad tools repository with `master` as the base for feature pull requests.
- Kept the Altium autorouter product brief local as a reference for future KiCad tool design and added a repository ignore rule for it.
- Established `architecture.md` as the inventory of implemented tools and their integration. Added a design review before feature work to check compatibility, identify reuse opportunities, and recommend design changes.
- Added a KiCad IPC tool for single-ended and differential via impedance. Kept the estimator callable outside KiCad, recorded the model and references in `architecture.md`, and used a per-board SQLite history to flag results after a via move or stackup change.
- Added the KiCad Tools toolbar launcher and hosted Via Impedance in its first tab so future tools can share the window and board connection. Added a regression check for the plugin identifier rules used by KiCad at registration.
- Started a KiCad integration issue log and added a workflow rule to consult and maintain it during future tool development.
- Updated the workflow to iterate on feature branches and open pull requests, including drafts, only on explicit request.
- Replaced manual antipad inputs with per-layer measurements from filled copper. Added a layered quasi-static estimate and made stored results stale when the measured plane openings change.
- Added the Via Profile window to show the calculated stackup, signal entry and exit, through-hole barrels, retained lands, and asymmetric or shared antipad cuts.
