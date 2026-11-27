# Changelog

## 1.0.0

A fresh start: six jobs with one plain vocabulary (`Nesting`, `RectanglePacking`, `GuillotineCutting`,
`BarCutting`, `BoxPacking`, `BoxStacking`), your keys back on every placement, placed geometry on the
result. The 0.x modules are gone from the public API; the README maps each old call to its new form.
Only the jobs whose upstream builder reads a defects file (`RectanglePacking`, `GuillotineCutting`,
`BoxStacking`) take `load_csv(defects=)`. Solver: `packingsolver==0.1.1391`.
