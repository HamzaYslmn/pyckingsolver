# Changelog

## 1.0.7

Solver: `packingsolver==0.1.1410` (upstream `1501aa9d`). Upstream merged its sequential single knapsack into
the sequential value correction, so the options follow upstream's:

- Removed (now a `TypeError` in `solve(**options)`): `use_sequential_single_knapsack`, every
  `*_sequential_single_knapsack_subproblem_*` option (renamed `*_sequential_value_correction_subproblem_*`),
  `sequential_value_correction_subproblem_tree_search[_maximal_spaces]_queue_size`, and in `BoxStacking`
  `use_sequential_value_correction` and the three `many_item*` thresholds.
- Added: `sequential_value_correction_initial_profit_relative_space_factor`,
  `sequential_value_correction_maximum_number_of_iterations_without_improvement` and
  `sequential_value_correction_minimum_fill_rate_spread`.

Where upstream's auto-selection picked the sequential single knapsack (bin packing, leftovers), it now runs the
sequential value correction. The tree searches with maximal spaces and periodic packing keep the better solutions
they see on the way (Knapsack and Feasibility in `Nesting`). `Objective.VariableSizedBinPackingCuttingCost` is
upstream's new objective for bars with a cost per cutting pattern; no job takes it yet.

## 1.0.6

Leaner code, same results and options. `load()` no longer pads keys for a file's types up front (they are
padded when a later type is added), so a JSON file missing `item_types` or `bin_types` now fails at the first
`add_*` instead of inside `load()`. `Result(...)` lost its `certificate` argument (the output already carries it).

## 1.0.5

A solve no longer touches the disk. This replaces 1.0.4's hand-off through a temporary folder (instance,
calls and parameters files, a `<n>.sol` file per new best renamed into place, a `<pid>.pid` file) and with
it every retry for a file a virus scanner holds. The job goes to the child as one JSON document on its
stdin; the child sends its pid and each new best as one-line frames on its stdout, and the parent keeps the
newest in memory. `Result.save()` is the only write, unchanged. No option or API change.

## 1.0.4

Fix: in 1.0.3 too, a virus scanner or indexer holding a fresh solution file as the child renamed it into place
ended the solve (`PermissionError`, then "packingsolver.irregular failed (exit 1)"). The rename now retries for
up to 5 s, as long as the final read waits.

`Result.save()` writes the same file as before, but builds it only when called, so reading a result parses the
certificate once. Each new best is one `<n>.sol` file (the metrics line, then the certificate) instead of a
`.cert` and `.json` pair.

## 1.0.3

Fix: 1.0.1's retry gave up after 1 s and raised, and a Windows CI runner held a solution file longer while
the child was paused. A held file now never ends the solve: the watcher keeps the last solution read and
tries again on its next poll, and the final read after the child exits waits up to 5 s.

## 1.0.2 (never published: its Windows CI run hit the fix above)

Solver: `packingsolver==0.1.1396` (upstream `3b545e55`). columngenerationsolver bumped: its limited
discrepancy search takes a stop factor instead of an on/off automatic stop, and upstream sets the factor
that matches the old stop, so the column generations stop as before. No option or API change.

## 1.0.1

Solver: `packingsolver==0.1.1395` (upstream `2e388626`). Upstream's irregular HiGHS solves (anchor,
separation model, relative-position tree search) run on one thread instead of building a thread pool per
solve; columngenerationsolver and mathoptsolverscmake bumped. No option or API change.

Fix: on Windows a solve could die with `PermissionError` when a virus scanner or indexer held a fresh
solution file open as the watcher read it (2 of about 52 nests). The read now retries for up to 1 s, and
removing an old solution file that is held open no longer raises.

## 1.0.0

A fresh start: six jobs with one plain vocabulary (`Nesting`, `RectanglePacking`, `GuillotineCutting`,
`BarCutting`, `BoxPacking`, `BoxStacking`), your keys back on every placement, placed geometry on the
result. The 0.x modules are gone from the public API; the README maps each old call to its new form.
Only the jobs whose upstream builder reads a defects file (`RectanglePacking`, `GuillotineCutting`,
`BoxStacking`) take `load_csv(defects=)`. Solver: `packingsolver==0.1.1391`.
