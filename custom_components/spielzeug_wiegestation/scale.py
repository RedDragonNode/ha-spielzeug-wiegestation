"""Die Rechnung hinter der Waage, ohne Home Assistant: Eichen, Gewicht, Ruhe.

Jede Zelle liefert einen Rohwert (Zähler des HX711). Das Gewicht der Zelle ist
`faktor * (rohwert - nullpunkt)` in Gramm, das Gewicht der Platte die Summe der vier Zellen
abzüglich der Tara. Der Faktor kann negativ sein, wenn eine Zelle andersherum angeschlossen ist.

Mitte-Ausgleich: Eine Platte auf vier Zellen zeigt in der Mitte etwas weniger als direkt über einer Zelle
(gemessen an einem Aufbau etwa 0,8 %, vermutlich biegt sich die Platte). Wie sehr die Last verteilt ist, sieht die
Waage an den Zellen: `verteilt = summe - wurzel(summe der quadrate)` ist 0, wenn eine Zelle alles trägt, und die
halbe Last, wenn alle vier gleich viel tragen. Das Gewicht der Platte ist `summe + ausgleich * verteilt`.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from .const import CELL_COUNT, MAX_CENTRE_CORRECTION, MIN_LOAD_COUNTS

FIT_ROUNDS = 50  # Durchgänge beim Eichen mit Mitte-Ausgleich, meist reichen fünf


class CalibrationError(Exception):
    """Aus den Messungen lässt sich keine Eichung berechnen. `key` ist der Schlüssel des Fehlertexts."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


@dataclass(slots=True)
class Calibration:
    """Nullpunkt und Faktor je Zelle, der Mitte-Ausgleich und die Tara in Gramm."""

    zero: list[float] = field(default_factory=lambda: [0.0] * CELL_COUNT)
    factor: list[float] = field(default_factory=lambda: [1.0] * CELL_COUNT)
    tare_g: float = 0.0
    calibrated: bool = False
    centre: float = 0.0  # Mitte-Ausgleich, 0 = keiner (Eichung vor 0.5.0 oder nur mit der Mitte)

    def to_dict(self) -> dict[str, Any]:
        return {
            "zero": self.zero,
            "factor": self.factor,
            "tare_g": self.tare_g,
            "calibrated": self.calibrated,
            "centre": self.centre,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Calibration:
        """Liest gespeicherte Werte, ein kaputter oder fremder Stand ergibt eine ungeeichte Waage."""
        try:
            zero = [float(v) for v in data["zero"]]  # type: ignore[index]
            factor = [float(v) for v in data["factor"]]  # type: ignore[index]
            if len(zero) != CELL_COUNT or len(factor) != CELL_COUNT:
                raise ValueError
            return cls(
                zero,
                factor,
                float(data.get("tare_g", 0.0)),  # type: ignore[union-attr]
                bool(data.get("calibrated")),  # type: ignore[union-attr]
                float(data.get("centre", 0.0)),  # type: ignore[union-attr]
            )
        except (KeyError, TypeError, ValueError):
            return cls()


def cell_weights(cal: Calibration, raws: Sequence[float]) -> list[float]:
    """Gewicht jeder Zelle in Gramm, ohne Tara und ohne Mitte-Ausgleich."""
    return [f * (r - z) for f, r, z in zip(cal.factor, raws, cal.zero, strict=True)]


def spread(weights: Sequence[float]) -> float:
    """Wie verteilt die Last liegt: 0, wenn eine Zelle alles trägt, die halbe Last, wenn alle vier gleich tragen."""
    return sum(weights) - math.sqrt(sum(w * w for w in weights))


def gross_weight(cal: Calibration, raws: Sequence[float]) -> float:
    """Gewicht auf der Platte in Gramm, mit Mitte-Ausgleich, ohne Tara."""
    weights = cell_weights(cal, raws)
    return sum(weights) + cal.centre * spread(weights)


def net_weight(cal: Calibration, raws: Sequence[float]) -> float:
    """Gewicht in Gramm nach Abzug der Tara."""
    return gross_weight(cal, raws) - cal.tare_g


def deltas(cal: Calibration, raws: Sequence[float]) -> list[float]:
    """Änderung der Rohwerte gegenüber dem Nullpunkt, je Zelle."""
    return [r - z for r, z in zip(raws, cal.zero, strict=True)]


def same_direction(delta: Sequence[float]) -> bool:
    """Reagieren alle belasteten Zellen in dieselbe Richtung? Sonst ist eine Zelle andersherum angeschlossen."""
    largest = max(abs(v) for v in delta)
    big = [d for d in delta if abs(d) >= 0.1 * largest]
    return all(d >= 0 for d in big) or all(d <= 0 for d in big)


def common_factor(delta: Sequence[float], weight_g: float) -> float:
    """Ein Faktor für alle vier Zellen aus einem Gewicht, das in der Mitte der Platte liegt."""
    total = sum(delta)
    if abs(total) < MIN_LOAD_COUNTS or weight_g <= 0:
        raise CalibrationError("no_load")
    if not same_direction(delta):
        raise CalibrationError("mixed_signs")
    return weight_g / total


def fit_factors(observations: Sequence[tuple[Sequence[float], float]]) -> list[float]:
    """Faktor je Zelle aus mehreren Messungen (Änderung der Rohwerte je Zelle, aufgelegtes Gewicht).

    Kleinste Quadrate über `sum(faktor_i * delta_i) = gewicht`. Die Messungen müssen die Last verschieden auf die Zellen
    verteilen, zum Beispiel Mitte und je ein Gewicht über jeder Zelle.
    """
    if len(observations) < CELL_COUNT:
        raise CalibrationError("not_enough_positions")
    return _least_squares([list(delta) for delta, _ in observations], [weight for _, weight in observations])


def fit_with_centre(observations: Sequence[tuple[Sequence[float], float]]) -> tuple[list[float], float]:
    """Faktor je Zelle und Mitte-Ausgleich aus der Mitte und je einem Gewicht über jeder Zelle.

    Gesucht sind f_i und k in `gewicht = (1 + k) * summe(f_i * d_i) - k * wurzel(summe((f_i * d_i)²))`. Ist die Wurzel
    bekannt, ist das linear in a_i = (1 + k) * f_i und k. Die Wurzel kommt darum aus den Faktoren des vorigen
    Durchgangs, angefangen bei der Eichung ohne Ausgleich. Sie hängt kaum von kleinen Änderungen der Faktoren ab, nach
    wenigen Durchgängen ändert sich nichts mehr. Gibt es keine Lösung oder ist der Ausgleich größer, als eine Eichung
    ohne Ausgleich überhaupt durchgehen ließe, bleibt es bei der Eichung ohne Ausgleich (k = 0).
    """
    plain = fit_factors(observations)
    if len(observations) <= CELL_COUNT:
        return plain, 0.0  # fünf Unbekannte brauchen fünf Messungen
    targets = [weight for _, weight in observations]
    factors, centre = plain, 0.0
    for _ in range(FIT_ROUNDS):
        rows = [[*delta, -_root(factors, delta)] for delta, _ in observations]
        try:
            *scaled, centre = _least_squares(rows, targets)
        except CalibrationError:
            return plain, 0.0
        if abs(centre) > MAX_CENTRE_CORRECTION:
            return plain, 0.0
        new = [a / (1 + centre) for a in scaled]
        largest = max(abs(f) for f in new)
        settled = max(abs(n - f) for n, f in zip(new, factors, strict=True)) <= 1e-12 * largest
        factors = new
        if settled:
            break
    return factors, centre


def _root(factors: Sequence[float], delta: Sequence[float]) -> float:
    return math.sqrt(sum((f * d) ** 2 for f, d in zip(factors, delta, strict=True)))


def _least_squares(rows: list[list[float]], targets: list[float]) -> list[float]:
    """Kleinste Quadrate über `zeile · x = ziel`. Jede Spalte wird auf eine ähnliche Größe skaliert, damit der Pivot
    vergleichbar bleibt (Rohwerte gehen in die Hunderttausende, Gramm in die Hunderte)."""
    size = len(rows[0])
    scales = [max(abs(row[j]) for row in rows) or 1.0 for j in range(size)]
    matrix = [[0.0] * size for _ in range(size)]
    vector = [0.0] * size
    for row, target in zip(rows, targets, strict=True):
        scaled = [v / s for v, s in zip(row, scales, strict=True)]
        for i in range(size):
            vector[i] += scaled[i] * target
            for j in range(size):
                matrix[i][j] += scaled[i] * scaled[j]
    solved = _solve(matrix, vector)
    return [value / s for value, s in zip(solved, scales, strict=True)]


def _solve(matrix: list[list[float]], vector: list[float]) -> list[float]:
    """Gauß-Verfahren mit Spaltenpivot für ein kleines Gleichungssystem."""
    size = len(vector)
    rows = [[*matrix[i], vector[i]] for i in range(size)]
    for col in range(size):
        pivot = max(range(col, size), key=lambda r: abs(rows[r][col]))
        if abs(rows[pivot][col]) < 1e-9:
            raise CalibrationError("not_enough_positions")
        rows[col], rows[pivot] = rows[pivot], rows[col]
        for r in range(col + 1, size):
            ratio = rows[r][col] / rows[col][col]
            for c in range(col, size + 1):
                rows[r][c] -= ratio * rows[col][c]
    result = [0.0] * size
    for r in range(size - 1, -1, -1):
        result[r] = (rows[r][size] - sum(rows[r][c] * result[c] for c in range(r + 1, size))) / rows[r][r]
    return result


def fit_error_percent(
    factors: Sequence[float], observations: Sequence[tuple[Sequence[float], float]], centre: float = 0.0
) -> float:
    """Größte Abweichung der Eichung von den aufgelegten Gewichten, in Prozent des jeweiligen Gewichts."""
    worst = 0.0
    for delta, weight in observations:
        weights = [f * d for f, d in zip(factors, delta, strict=True)]
        predicted = sum(weights) + centre * spread(weights)
        worst = max(worst, abs(predicted - weight) / weight * 100)
    return worst


def centre_percent(centre: float) -> float:
    """Um so viel Prozent wich die Mitte ohne Ausgleich ab (alle vier Zellen tragen gleich: verteilt = halbe Last)."""
    return centre / 2 / (1 + centre / 2) * 100


class StabilityTracker:
    """Sagt, ob das Gewicht ruhig ist: In den letzten `seconds` Sekunden schwankte es höchstens um `tolerance`.

    Die Zellen melden nur, wenn sich etwas ändert. Der letzte Wert gilt darum weiter, bis ein neuer kommt.
    """

    def __init__(self, seconds: float, tolerance: float) -> None:
        self.seconds = seconds
        self.tolerance = tolerance
        self._samples: deque[tuple[float, float]] = deque()

    def reset(self) -> None:
        self._samples.clear()

    def add(self, now: float, value: float) -> None:
        self._samples.append((now, value))
        self._prune(now)

    def _prune(self, now: float) -> None:
        """Alles vor dem letzten Wert, der das Fenster eröffnet, wird nicht mehr gebraucht."""
        start = now - self.seconds
        while len(self._samples) >= 2 and self._samples[1][0] <= start:
            self._samples.popleft()

    def stable(self, now: float) -> bool:
        if not self._samples:
            return False
        self._prune(now)
        start = now - self.seconds
        if self._samples[0][0] > start:
            return False  # wir beobachten noch nicht lange genug
        values = [value for _, value in self._samples]
        return max(values) - min(values) <= self.tolerance

    def mean(self, now: float) -> float:
        """Mittelwert der letzten `seconds` Sekunden, jeder Wert so lange gewichtet, wie er galt."""
        self._prune(now)
        start = now - self.seconds
        points = [(max(t, start), value) for t, value in self._samples]
        ends = [t for t, _ in points[1:]] + [now]
        span = now - points[0][0]
        if span <= 0:
            return points[-1][1]
        return sum(value * (end - t) for (t, value), end in zip(points, ends, strict=True)) / span
