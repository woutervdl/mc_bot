import pytest

from metac.forecast import Scaling, build_payload, check_cdf, parse_options, percentiles_to_cdf
from metac.validation import ValidationError


def _at(cdf, s, value):
    """CDF-hoogte bij een echte waarde (dichtstbijzijnde punt)."""
    n = len(cdf)
    i = round(s.to_location(value) * (n - 1))
    return cdf[i]


@pytest.mark.parametrize("lower_open", [True, False])
@pytest.mark.parametrize("upper_open", [True, False])
def test_cdf_respects_metaculus_rules(lower_open, upper_open):
    s = Scaling(0, 100, None, lower_open, upper_open)
    cdf = percentiles_to_cdf([10, 30, 50, 70, 90], s)
    check_cdf(cdf, s)  # gooit een fout als een regel geschonden is
    assert _at(cdf, s, 50) == pytest.approx(0.5, abs=0.03)
    assert _at(cdf, s, 10) == pytest.approx(0.05, abs=0.03)
    assert _at(cdf, s, 90) == pytest.approx(0.95, abs=0.03)


def test_log_scale_median_lands_in_place():
    s = Scaling(1, 10000, 0, False, True)
    cdf = percentiles_to_cdf([5, 20, 100, 500, 3000], s)
    check_cdf(cdf, s)
    assert _at(cdf, s, 100) == pytest.approx(0.5, abs=0.03)


def test_narrow_distribution_is_capped():
    s = Scaling(0, 100, None, True, True)
    cdf = percentiles_to_cdf([49.9, 49.95, 50, 50.05, 50.1], s)
    check_cdf(cdf, s)


def test_percentiles_beyond_open_bounds_are_extrapolated():
    s = Scaling(0, 100, None, True, True)
    cdf = percentiles_to_cdf([-50, -20, 10, 120, 300], s)
    check_cdf(cdf, s)


def test_percentiles_beyond_closed_bounds_are_clamped():
    s = Scaling(0, 100, None, False, False)
    cdf = percentiles_to_cdf([-50, -20, 10, 120, 300], s)
    check_cdf(cdf, s)
    assert cdf[0] == 0.0 and cdf[-1] == 1.0


def test_rejects_value_below_log_zero_point():
    s = Scaling(1, 1000, 0, True, True)
    with pytest.raises(ValidationError):
        percentiles_to_cdf([-5, 2, 3, 4, 5], s)


def test_check_cdf_catches_bad_cdf():
    s = Scaling(0, 1, None, False, False, cdf_size=3)
    with pytest.raises(ValidationError):
        check_cdf([0.0, 0.0, 1.0], s)  # eerste stap 0 en tweede stap te groot


def test_build_payload_needs_exactly_one():
    with pytest.raises(ValidationError):
        build_payload()
    with pytest.raises(ValidationError):
        build_payload(binary=0.5, options={"a": 1, "b": 1})
    assert build_payload(binary=0.001)["probability"] == 0.02


def test_parse_options_keeps_equals_in_names():
    assert parse_options("x = 1=0.3; y=0.7") == {"x = 1": 0.3, "y": 0.7}
    with pytest.raises(ValidationError):
        parse_options("geen kans")


def test_far_open_bounds_get_little_mass():
    # Smalle verdeling ver van beide open grenzen: vrijwel niets erbuiten.
    s = Scaling(-35, 0, None, True, True)
    cdf = percentiles_to_cdf([-26.8, -24.8, -23.8, -22.8, -20.8], s)
    check_cdf(cdf, s)
    assert cdf[0] < 0.005
    assert 1 - cdf[-1] < 0.005
    assert _at(cdf, s, -26.8) == pytest.approx(0.05, abs=0.02)
    assert _at(cdf, s, -20.8) == pytest.approx(0.95, abs=0.02)


def test_near_open_bound_keeps_tail_mass():
    # P5 vlak bij de open ondergrens: er blijft echte kans onder de grens.
    s = Scaling(0, 100, None, True, True)
    cdf = percentiles_to_cdf([1, 20, 40, 60, 80], s)
    check_cdf(cdf, s)
    assert cdf[0] > 0.02


def test_far_closed_bound_gets_no_tail_mass():
    # Gesloten ondergrens ver onder P5 (zoals een datumvraag die in 2022 begint):
    # de staart loopt dood vlak onder P5 in plaats van lineair tot de grens.
    s = Scaling(0, 100, None, False, True)
    cdf = percentiles_to_cdf([80, 85, 90, 95, 99], s)
    check_cdf(cdf, s)
    assert _at(cdf, s, 50) < 0.015
    assert _at(cdf, s, 80) == pytest.approx(0.05, abs=0.02)


def test_log_scale_near_closed_bound_keeps_percentiles():
    # De marge bij een gesloten grens was 1% van het bereik in eenheden: op een log-as schoof P25 zo flink op.
    s = Scaling(0.01, 10, 0, False, False)
    values = [0.012, 0.02, 0.05, 0.08, 0.3]
    cdf = percentiles_to_cdf(values, s)
    for level, value in zip((0.05, 0.25, 0.5, 0.75, 0.95), values):
        assert _at(cdf, s, value) == pytest.approx(level, abs=0.02)


def test_p95_just_inside_open_bound_leaves_almost_five_percent_outside():
    s = Scaling(0, 100, None, True, True)
    inside = 1 - percentiles_to_cdf([20, 40, 60, 80, 99.9], s)[-1]
    outside = 1 - percentiles_to_cdf([20, 40, 60, 80, 100.1], s)[-1]
    assert inside == pytest.approx(outside, abs=0.005)
    assert inside > 0.045


def test_capped_bucket_spills_to_neighbours_not_across_the_axis():
    # 25% op de gesloten grens past niet in één vak; de rest van de verdeling blijft staan.
    s = Scaling(0, 100, None, False, True)
    cdf = percentiles_to_cdf([0, 0.1, 3, 8, 20], s)
    check_cdf(cdf, s)
    assert _at(cdf, s, 3) == pytest.approx(0.5, abs=0.02)
    assert _at(cdf, s, 20) == pytest.approx(0.95, abs=0.02)


def test_mass_on_closed_upper_bound_stays_there():
    s = Scaling(0, 100, None, False, False)
    cdf = percentiles_to_cdf([10, 30, 60, 100, 120], s)
    check_cdf(cdf, s)
    assert _at(cdf, s, 60) == pytest.approx(0.5, abs=0.02)
    assert 1 - _at(cdf, s, 99) > 0.2
