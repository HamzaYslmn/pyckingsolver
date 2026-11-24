"""The CSV certificate of box and onedimensional."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pyckingsolver.wrapper.instance import Instance


def csv_rows(text: str) -> list[list[str]]:
    """A box or onedimensional certificate: upstream's CSV, a header then one row per bin and per item."""
    return [line.split(",") for line in text.splitlines()[1:] if line]


class CsvSolution:
    """A box or onedimensional certificate with upstream's accessors. The metrics come from the child's output; a
    solution with none (nothing found) answers 0. Subclasses give `_bin` and `_item(row)`."""

    def __init__(self, certificate: str | None, metrics: dict[str, Any], instance: Instance):
        self._csv = certificate or ""
        self._metrics = metrics
        self.objective = instance.objective()
        self.bins = []
        for r in csv_rows(self._csv):
            if r[0] == "BIN":
                self.bins.append(self._bin(int(r[1]), int(r[2]), []))
            else:
                self.bins[-1].items.append(self._item(r))

    def number_of_bins(self) -> int:
        return sum(b.copies for b in self.bins)

    def number_of_different_bins(self) -> int:
        return len(self.bins)

    def bin(self, bin_pos: int):
        return self.bins[bin_pos]

    def number_of_items(self) -> int:
        return sum(len(b.items) * b.copies for b in self.bins)

    def item_copies(self, item_type_id: int) -> int:
        return sum(b.copies for b in self.bins for i in b.items if i.item_type_id == item_type_id)

    def to_csv(self) -> str:
        return self._csv

    def write(self, certificate_path: str | Path) -> None:
        Path(certificate_path).write_text(self._csv, encoding="utf-8")

    def _metric(self, key: str) -> float:
        return self._metrics.get(key, 0)

    def cost(self): return self._metric("BinCost")
    def profit(self): return self._metric("ItemProfit")
    def waste(self): return self._metric("Waste")
    def waste_percentage(self): return self._metric("WastePercentage")
    def full_waste(self): return self._metric("FullWaste")
    def full_waste_percentage(self): return self._metric("FullWastePercentage")

    def __repr__(self) -> str:
        return f"Solution({self.number_of_bins()} bins, {self.number_of_items()} items)"
