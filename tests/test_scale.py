"""Die Rechnung hinter der Waage: Gewicht, Eichen, Ruhe."""

from __future__ import annotations

import math

import pytest

from custom_components.spielzeug_wiegestation import scale
from custom_components.spielzeug_wiegestation.scale import Calibration, CalibrationError, StabilityTracker

TRUE_FACTORS = [0.0023, 0.0021, 0.0025, -0.0022]  # g je Zähler, die vierte Zelle ist andersherum angeschlossen
SHARES = [  # Anteil des Gewichts, den jede Zelle trägt: Mitte, dann je ein Gewicht über jeder Zelle
    [0.25, 0.25, 0.25, 0.25],
    [0.7, 0.1, 0.1, 0.1],
    [0.1, 0.7, 0.1, 0.1],
    [0.1, 0.1, 0.7, 0.1],
    [0.1, 0.1, 0.1, 0.7],
]


def observations(weight: float = 500.0) -> list[tuple[list[float], float]]:
    """Messwerte, wie sie eine Waage mit den echten Faktoren liefern würde."""
    return [([share * weight / f for share, f in zip(row, TRUE_FACTORS, strict=True)], weight) for row in SHARES]


def model_observations(centre: float, weight: float = 500.0) -> list[tuple[list[float], float]]:
    """Messwerte einer Platte, die in der Mitte weniger zeigt, so viel, wie der Mitte-Ausgleich `centre` ausgleicht."""
    result = []
    for row in SHARES:
        shown = weight / (1 + centre * scale.spread(row))  # spread der Anteile: 0 über einer Zelle, 0,5 in der Mitte
        result.append(([share * shown / f for share, f in zip(row, TRUE_FACTORS, strict=True)], weight))
    return result


def test_calibration_roundtrip() -> None:
    cal = Calibration(
        zero=[1.0, 2.0, 3.0, 4.0], factor=[0.1, 0.2, 0.3, 0.4], tare_g=12.5, calibrated=True, centre=0.016
    )
    assert Calibration.from_dict(cal.to_dict()) == cal


def test_a_calibration_from_before_0_5_has_no_centre_correction() -> None:
    cal = Calibration.from_dict({"zero": [1] * 4, "factor": [0.002] * 4, "tare_g": 3.0, "calibrated": True})
    assert cal.calibrated
    assert cal.centre == 0.0


@pytest.mark.parametrize(
    "stored",
    [
        None,
        {},
        {"zero": [1, 2], "factor": [1, 2]},
        {"zero": "x", "factor": "y"},
        {"zero": [1] * 4, "factor": [None] * 4},
    ],
)
def test_broken_storage_means_not_calibrated(stored) -> None:
    cal = Calibration.from_dict(stored)
    assert not cal.calibrated
    assert cal.tare_g == 0.0


def test_weights_use_zero_factor_and_tare() -> None:
    cal = Calibration(zero=[100, 200, 300, 400], factor=[0.5, 1.0, 2.0, -1.0], tare_g=10.0, calibrated=True)
    raws = [110, 230, 305, 380]
    assert scale.cell_weights(cal, raws) == [5.0, 30.0, 10.0, 20.0]
    assert scale.gross_weight(cal, raws) == 65.0
    assert scale.net_weight(cal, raws) == 55.0
    assert scale.deltas(cal, raws) == [10, 30, 5, -20]


def test_spread_says_how_evenly_the_load_lies() -> None:
    assert scale.spread([125.0] * 4) == pytest.approx(250.0)  # alle vier tragen gleich: die halbe Last
    assert scale.spread([500.0, 0.0, 0.0, 0.0]) == pytest.approx(0.0)  # eine Zelle trägt alles
    assert 0 < scale.spread([0.7, 0.1, 0.1, 0.1]) < 0.5


def test_the_centre_correction_adds_to_an_even_load_only() -> None:
    cal = Calibration(zero=[0.0] * 4, factor=[1.0] * 4, tare_g=5.0, calibrated=True, centre=0.02)
    assert scale.gross_weight(cal, [125.0] * 4) == pytest.approx(505.0)
    assert scale.net_weight(cal, [125.0] * 4) == pytest.approx(500.0)
    assert scale.gross_weight(cal, [500.0, 0.0, 0.0, 0.0]) == pytest.approx(500.0)
    assert scale.cell_weights(cal, [125.0] * 4) == [125.0] * 4  # die Zellen zeigen ohne Ausgleich


def test_common_factor() -> None:
    assert scale.common_factor([1000, 1000, 1000, 1000], 100.0) == pytest.approx(0.025)


@pytest.mark.parametrize("delta", [[0, 0, 0, 0], [10, 10, 10, 10], [500, -500, 0, 0]])
def test_common_factor_needs_a_load(delta) -> None:
    with pytest.raises(CalibrationError) as err:
        scale.common_factor(delta, 500.0)
    assert err.value.key == "no_load"


def test_common_factor_refuses_a_cell_that_points_the_other_way() -> None:
    with pytest.raises(CalibrationError) as err:
        scale.common_factor([100000, 98000, 101000, -99000], 500.0)
    assert err.value.key == "mixed_signs"


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        ([1000, 1100, 900, 1050], True),
        ([-1000, -1100, -900, -1050], True),
        ([1000, 1100, 900, -1050], False),
        ([1000, 1100, 900, 20], True),  # eine Zelle ohne Last zählt nicht
        ([1000, 1100, 900, -20], True),
    ],
)
def test_same_direction(delta, expected) -> None:
    assert scale.same_direction(delta) is expected


def test_fit_recovers_the_factors_of_every_cell_including_a_reversed_one() -> None:
    factors = scale.fit_factors(observations())
    assert factors == pytest.approx(TRUE_FACTORS, rel=1e-6)
    assert scale.fit_error_percent(factors, observations()) < 1e-6


def test_fit_with_noise_stays_close() -> None:
    noisy = [
        ([v * (1 + 0.004 * ((i + j) % 3 - 1)) for j, v in enumerate(delta)], w)
        for i, (delta, w) in enumerate(observations())
    ]
    factors = scale.fit_factors(noisy)
    assert factors == pytest.approx(TRUE_FACTORS, rel=0.05)
    assert scale.fit_error_percent(factors, noisy) < 1.0


def test_fit_needs_four_positions() -> None:
    with pytest.raises(CalibrationError) as err:
        scale.fit_factors(observations()[:3])
    assert err.value.key == "not_enough_positions"


def test_fit_rejects_identical_positions() -> None:
    same = [observations()[0]] * 5
    with pytest.raises(CalibrationError) as err:
        scale.fit_factors(same)
    assert err.value.key == "not_enough_positions"


def test_fit_error_shows_an_inconsistent_measurement() -> None:
    bad = observations()
    bad[2] = ([v * 1.5 for v in bad[2][0]], bad[2][1])
    factors = scale.fit_factors(bad)
    assert scale.fit_error_percent(factors, bad) > 3.0


def test_fit_with_centre_finds_the_factors_and_how_much_lighter_the_middle_is() -> None:
    measured = model_observations(0.016)
    assert scale.fit_error_percent(scale.fit_factors(measured), measured) > 0.1  # ohne Ausgleich passt es nicht
    factors, centre = scale.fit_with_centre(measured)
    assert factors == pytest.approx(TRUE_FACTORS, rel=1e-9)
    assert centre == pytest.approx(0.016, rel=1e-6)
    assert scale.fit_error_percent(factors, measured, centre) < 1e-6
    assert scale.centre_percent(centre) == pytest.approx(0.8 / 1.008)


def test_fit_with_centre_on_a_plate_without_the_effect_finds_none() -> None:
    factors, centre = scale.fit_with_centre(observations())
    assert factors == pytest.approx(TRUE_FACTORS, rel=1e-9)
    assert abs(centre) < 1e-9


def test_fit_with_centre_needs_a_fifth_measurement() -> None:
    factors, centre = scale.fit_with_centre(model_observations(0.016)[:4])
    assert centre == 0.0
    assert factors == scale.fit_factors(model_observations(0.016)[:4])


def test_an_implausibly_large_centre_correction_is_not_used() -> None:
    measured = model_observations(0.2)  # Mitte 9 % zu leicht: das ist kein Biegen der Platte mehr
    factors, centre = scale.fit_with_centre(measured)
    assert centre == 0.0
    assert factors == scale.fit_factors(measured)


# Messungen an der echten Platte (OSB 53 × 53 cm auf vier 5-kg-Zellen) am 01.12.2026, Gramm je Zelle mit den Faktoren
# der damaligen Eichung. Geeicht mit 500 g in der Mitte und am Fußende jeder Zelle, geprüft mit einem Spielzeug von etwa
# 3,17 kg an sechs Stellen und mit 500 g an der Kante der Platte, schräg und in der Mitte.
REAL_FACTORS = [0.0026633, 0.0025324, 0.0026220, 0.0023734]
REAL_CALIBRATION = [
    [126.1, 118.6, 126.7, 125.7],
    [480.5, 19.5, -8.9, 9.7],
    [10.1, 485.6, 10.8, -5.8],
    [-11.1, 12.4, 489.3, 10.3],
    [8.2, -9.8, 14.5, 487.8],
]
REAL_HEAVY = [
    [792.9, 826.7, 802.6, 733.1],
    [745.8, 786.4, 850.8, 772.1],
    [2514.2, 356.6, -6.3, 301.9],
    [244.2, 2499.0, 409.5, 13.4],
    [-19.8, 308.8, 2572.0, 307.9],
    [364.8, -22.1, 302.9, 2522.4],
]
REAL_500 = [
    [126.7, 119.8, 125.8, 124.9],
    [82.3, 16.8, 82.6, 317.0],
    [561.7, -20.4, -19.2, -19.2],
    [-16.7, -18.7, -32.6, 569.5],
    [-22.6, -22.9, 548.4, -1.6],
    [-33.6, 568.6, -20.3, -11.9],
    [12.2, -8.3, 13.7, 483.0],
]


def test_on_the_real_plate_the_same_thing_weighs_the_same_everywhere() -> None:
    def raws(grams):
        return [g / f for g, f in zip(grams, REAL_FACTORS, strict=True)]

    factors, centre = scale.fit_with_centre([(raws(g), 500.0) for g in REAL_CALIBRATION])
    assert 0.01 < centre < 0.02
    plain = Calibration(zero=[0.0] * 4, factor=list(REAL_FACTORS), calibrated=True)
    cal = Calibration(zero=[0.0] * 4, factor=factors, calibrated=True, centre=centre)
    heavy_before = [scale.gross_weight(plain, raws(g)) for g in REAL_HEAVY]
    heavy = [scale.gross_weight(cal, raws(g)) for g in REAL_HEAVY]
    assert max(heavy_before) - min(heavy_before) > 12  # ohne Ausgleich: die Mitte zeigt etwa 13 g weniger
    assert max(heavy) - min(heavy) < 5
    assert all(math.isclose(scale.gross_weight(cal, raws(g)), 500.0, abs_tol=1.2) for g in REAL_500)


class TestStability:
    def test_not_stable_before_it_was_watched_long_enough(self) -> None:
        tracker = StabilityTracker(2.0, 1.0)
        assert not tracker.stable(0.0)
        tracker.add(0.0, 100.0)
        assert not tracker.stable(1.9)
        assert tracker.stable(2.0)

    def test_the_last_value_holds_until_a_new_one_comes(self) -> None:
        tracker = StabilityTracker(2.0, 1.0)
        tracker.add(0.0, 100.0)
        assert tracker.stable(600.0)

    def test_a_jump_is_unsteady_until_the_old_value_leaves_the_window(self) -> None:
        tracker = StabilityTracker(2.0, 1.0)
        tracker.add(0.0, 0.0)
        tracker.add(10.0, 100.0)
        assert not tracker.stable(10.5)
        assert not tracker.stable(11.9)
        assert tracker.stable(12.1)

    def test_small_wobble_within_the_tolerance_is_steady(self) -> None:
        tracker = StabilityTracker(2.0, 1.0)
        for t, value in enumerate([100.0, 100.4, 99.8, 100.3, 100.1, 99.9]):
            tracker.add(float(t), value)
        assert tracker.stable(5.0)

    def test_drift_over_the_tolerance_is_unsteady(self) -> None:
        tracker = StabilityTracker(3.0, 1.0)
        for t, value in enumerate([100.0, 100.6, 101.2, 101.8, 102.4]):
            tracker.add(float(t), value)
        assert not tracker.stable(4.0)

    def test_reset_starts_the_observation_again(self) -> None:
        tracker = StabilityTracker(2.0, 1.0)
        tracker.add(0.0, 100.0)
        tracker.reset()
        assert not tracker.stable(10.0)
        tracker.add(10.0, 100.0)
        assert tracker.stable(12.0)

    def test_mean_weights_each_value_by_how_long_it_held(self) -> None:
        tracker = StabilityTracker(4.0, 10.0)
        tracker.add(0.0, 100.0)
        tracker.add(3.0, 104.0)
        assert tracker.mean(4.0) == pytest.approx(101.0)

    def test_mean_only_counts_the_window(self) -> None:
        tracker = StabilityTracker(2.0, 20.0)
        tracker.add(0.0, 100.0)
        tracker.add(5.0, 110.0)
        assert tracker.mean(6.0) == pytest.approx(105.0)  # 100 gilt ab Sekunde 4 noch eine Sekunde, 110 eine Sekunde

    def test_mean_of_a_single_value_is_that_value(self) -> None:
        tracker = StabilityTracker(2.0, 1.0)
        tracker.add(0.0, 42.5)
        assert tracker.mean(0.0) == 42.5
        assert tracker.mean(30.0) == 42.5
