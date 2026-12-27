import pytest

from metac import validation as v


@pytest.mark.parametrize("p, expected", [(0.0, 0.02), (0.5, 0.5), (1.0, 0.98), (0.01, 0.02)])
def test_clamp_binary(p, expected):
    assert v.clamp_binary(p) == expected


def test_clamp_binary_rejects_out_of_range():
    with pytest.raises(v.ValidationError):
        v.clamp_binary(1.5)


def test_percentiles_must_increase():
    assert v.validate_percentiles([1, 2, 3, 4, 5]) == [1, 2, 3, 4, 5]
    with pytest.raises(v.ValidationError):
        v.validate_percentiles([1, 2, 2, 4, 5])
    with pytest.raises(v.ValidationError):
        v.validate_percentiles([1, 2, 3])


def test_options_get_floor_and_sum_to_one():
    out = v.normalize_options({"a": 0.9, "b": 0.1, "c": 0.0})
    assert abs(sum(out.values()) - 1) < 1e-9
    assert min(out.values()) > 0.009


def test_comment_needs_enough_words():
    with pytest.raises(v.ValidationError):
        v.check_comment("te kort")
    assert v.check_comment("woord " * 50)


# ---------- geen geheimen in opmerkingen ----------


def test_comment_with_env_token_value_is_refused(monkeypatch):
    import pytest

    from metac.validation import ValidationError, check_comment

    monkeypatch.setenv("METACULUS_TOKEN", "abcdefabcdefabcdef123")
    text = "This forecast rests on a base rate and recent news. " * 6 + " abcdefabcdefabcdef123"
    with pytest.raises(ValidationError, match="METACULUS_TOKEN"):
        check_comment(text)


def test_comment_with_token_shape_is_refused():
    import pytest

    from metac.validation import ValidationError, check_comment

    base = "This forecast rests on a base rate and recent news. " * 6
    for leak in ("0123456789abcdef0123456789abcdef01234567", "sk-ant-api03-AAAAAAAAAAAAAAAA", "ghp_" + "a" * 30):
        with pytest.raises(ValidationError):
            check_comment(base + leak)
    assert check_comment(base + " See https://www.metaculus.com/questions/43322/.")
