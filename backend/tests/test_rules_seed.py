"""WO-03: the seed must reproduce the mapping workbook's 'RuleEngine키' sheet, and lookups must resolve."""

import re
from datetime import date
from decimal import Decimal

import openpyxl
import pytest

from ieqas.rules.engine import Rule, RuleNotFound, RuleSet
from ieqas.rules.loader import load_seed_cell_map, load_seed_rules, seed_ruleset


@pytest.fixture(scope="module")
def seed() -> list[Rule]:
    return load_seed_rules(2026)


@pytest.fixture(scope="module")
def workbook_rows(mapping_workbook_path) -> list[dict]:
    wb = openpyxl.load_workbook(mapping_workbook_path, data_only=True, read_only=True)
    ws = wb["RuleEngine키"]
    rows = []
    for key, indicator, track, school, course, year, cond, judgment, value, unit, *_ in ws.iter_rows(
        min_row=2, values_only=True
    ):
        if key:
            rows.append({"key": key, "cond": cond, "value": value, "unit": unit, "year": year})
    return rows


def by_key(seed: list[Rule]) -> dict[str, list[Rule]]:
    out: dict[str, list[Rule]] = {}
    for rule in seed:
        if rule.mapping_key:
            out.setdefault(rule.mapping_key, []).append(rule)
    return out


def test_every_workbook_key_is_seeded_and_no_unknown_keys(seed, workbook_rows) -> None:
    workbook_keys = {r["key"] for r in workbook_rows}
    assert len(workbook_keys) == 85
    seeded_keys = set(by_key(seed))
    assert workbook_keys - seeded_keys == set(), "keys in the workbook but not seeded"
    assert seeded_keys - workbook_keys == set(), "seeded mapping_key that the workbook does not have"


def test_numeric_values_and_units_match_workbook(seed, workbook_rows) -> None:
    index = by_key(seed)
    checked = 0
    for row in workbook_rows:
        value = row["value"]
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            rules = index[row["key"]]
            for rule in rules:
                assert rule.value == Decimal(str(value)), row["key"]
                assert rule.unit == row["unit"], row["key"]
                assert rule.year == row["year"] == 2026
            checked += 1
    assert checked >= 60


def test_text_values_match_workbook(seed, workbook_rows) -> None:
    index = by_key(seed)
    for row in workbook_rows:
        key, value = row["key"], row["value"]
        if not isinstance(value, str):
            continue
        rules = index[key]
        if m := re.fullmatch(r"(\d+)급", value):  # TOPIK grades
            assert {r.value for r in rules} == {Decimal(m.group(1))}, key
        elif m := re.search(r"중 (\d+)%p", value):  # 자체평가 cap
            assert {r.value for r in rules} == {Decimal(m.group(1))}, key
            assert all(r.status.startswith("미확정") for r in rules)
        elif key == "LANG.EN.TOEFL_IBT":
            assert {r.value for r in rules} == {Decimal("3.5"), Decimal("59")}
        elif key == "LANG.EN.NEW_TEPS":
            assert {r.value for r in rules} == {Decimal("202")}  # 재단 회신 2026-12-28; the workbook lists 326 too
        elif key.endswith(".alt"):  # '3 (200명 미만 4)'
            tiers = sorted(rules, key=lambda r: r.tier or 0)
            by_tier = {(r.lower_bound, r.upper_bound, r.value) for r in tiers}
            assert by_tier == {(Decimal(0), Decimal(200), Decimal(4)), (Decimal(200), None, Decimal(3))}, key
        elif key == "LANG.NEW_ENROLL.window":
            assert rules[0].value_text == "2025-2,2026-1"
        elif key == "LANG.ENR.basis_date":
            assert rules[0].value_text == "2026-04-01"
        elif key == "VIDEO30.rule_exists":
            assert rules[0].value_text == "Y"
        elif m := re.search(r"(\d+)/(\d+)", value):  # VERDICT n/m
            assert {r.value for r in rules} == {Decimal(m.group(1))}, key


def _band(cond: str) -> tuple[Decimal, Decimal | None]:
    nums = [Decimal(n.replace(",", "")) for n in re.findall(r"[\d,]+(?=명)", cond)]
    if "이상" in cond and "미만" in cond:
        return nums[0], nums[1]
    if "미만" in cond or "<" in cond:
        return Decimal(0), nums[0]
    return nums[0], None


def test_tier_bands_match_workbook_conditions(seed, workbook_rows) -> None:
    index = by_key(seed)
    checked = 0
    for row in workbook_rows:
        if re.search(r"\.t\d$", row["key"]):
            lower, upper = _band(row["cond"])
            for rule in index[row["key"]]:
                assert (rule.lower_bound, rule.upper_bound) == (lower, upper), row["key"]
            checked += 1
    assert checked == 43  # 불법체류 20 (신규·모니터링) + 7 (실태조사), 중도탈락 16


# ─────────────── resolver ───────────────


def test_tuition_threshold_by_track_school_and_region() -> None:
    mon = seed_ruleset(track="monitoring", school_type="univ4")
    assert mon.get("TUITION", variant="capital").value == Decimal(80)
    assert mon.get("TUITION", variant="non_capital").value == Decimal(70)
    assert mon.get("TUITION", variant="capital").threshold_text == "80% 이상"
    grad = seed_ruleset(track="new", school_type="grad_univ")
    assert grad.get("TUITION", variant="capital").value == Decimal(80)
    survey_college = seed_ruleset(track="survey", school_type="college")
    rule = survey_college.get("TUITION", variant="capital")
    assert (rule.comparator, rule.value, rule.outcome) == ("lt", Decimal(50), "poor")
    assert rule.threshold_text == "50% 미만 부실"


@pytest.mark.parametrize(
    ("school_type", "n", "expected"),
    [("univ4", 0, "8"), ("univ4", 99, "8"), ("univ4", 100, "7"), ("univ4", 999, "6.5"), ("univ4", 1000, "6"),
     ("grad_univ", 499, "7"), ("college", 500, "7.5"), ("college", 5000, "7")],
)
def test_dropout_tiers(school_type: str, n: int, expected: str) -> None:
    rs = seed_ruleset(track="monitoring", school_type=school_type)
    assert rs.tier("DROPOUT", n).value == Decimal(expected)


def test_illegal_stay_survey_grouping_differs_from_other_tracks() -> None:
    assert seed_ruleset(track="survey", school_type="grad_univ").tier("ILLEGAL_STAY", 299, variant="primary").value == 8
    assert seed_ruleset(track="survey", school_type="univ4").tier("ILLEGAL_STAY", 299, variant="primary").value == 5
    new_grad = seed_ruleset(track="new", school_type="grad_univ").tier("ILLEGAL_STAY", 40, variant="primary")
    assert (new_grad.value, new_grad.unit, new_grad.comparator) == (1, "명", "lte")
    new_college = seed_ruleset(track="new", school_type="college").tier("ILLEGAL_STAY", 40, variant="primary")
    assert new_college.value == 2  # 전문대 first tier is < 30


def test_cap_values_are_config_and_unconfirmed() -> None:
    assert seed_ruleset(track="new", school_type="univ4").number("LANG_CAP") == 10
    assert seed_ruleset(track="monitoring", school_type="college").number("LANG_CAP") == 10
    assert seed_ruleset(track="survey", school_type="univ4").number("LANG_CAP") == 5
    assert seed_ruleset(track="survey", school_type="univ4").get("LANG_CAP").status == "미확정(U-11)"


def test_ibt_threshold_depends_on_test_date() -> None:
    rs = seed_ruleset(track="new", school_type="univ4")
    assert rs.find("LANG_EN_SCORE", variant="TOEFL_IBT", param="old_scale", on=date(2026, 1, 20)).value == 59
    assert rs.find("LANG_EN_SCORE", variant="TOEFL_IBT", param="old_scale", on=date(2026, 1, 21)) is None
    assert rs.find("LANG_EN_SCORE", variant="TOEFL_IBT", param="new_scale", on=date(2026, 1, 21)).value == Decimal("3.5")


def test_topik_minimum_grade() -> None:
    univ = seed_ruleset(track="new", school_type="univ4")
    college = seed_ruleset(track="new", school_type="college")
    assert univ.number("LANG_NEW_TOPIK_MIN", variant="general") == 3
    assert univ.number("LANG_NEW_TOPIK_MIN", variant="arts") == 2
    assert college.number("LANG_NEW_TOPIK_MIN", variant="general") == 2
    assert univ.number("LANG_ENR_TOPIK_MIN", variant="general") == 4
    assert college.number("LANG_ENR_TOPIK_MIN", variant="arts") == 3


def test_tenant_override_beats_national_default() -> None:
    national = load_seed_rules(2026)
    override = Rule(
        rule_key="TUITION.monitoring.univ4.capital.tenant7", indicator="TUITION", track="monitoring",
        school_type="univ4", course_type="degree", year=2026, variant="capital", comparator="gte",
        value=Decimal(75), unit="%", outcome="pass", tenant_id=7,
    )
    with_tenant = RuleSet(national + [override], track="monitoring", school_type="univ4", course_type="degree",
                          year=2026, tenant_id=7)
    other_tenant = RuleSet(national + [override], track="monitoring", school_type="univ4", course_type="degree",
                           year=2026, tenant_id=8)
    assert with_tenant.number("TUITION", variant="capital") == 75
    assert other_tenant.number("TUITION", variant="capital") == 80


def test_missing_rule_raises() -> None:
    rs = seed_ruleset(track="survey", school_type="univ4")
    with pytest.raises(RuleNotFound):
        rs.get("DROPOUT")  # no dropout indicator in 실태조사
    assert rs.find("LAW_EDU_MIN_SESSIONS") is None


def test_cell_map_has_every_track_indicator() -> None:
    rows = load_seed_cell_map(2026)
    pairs = {(r["track"], r["indicator"]) for r in rows}
    assert pairs == {
        ("new", "tuition"), ("new", "law_edu"), ("new", "dropout"), ("new", "lang_new"), ("new", "lang_enrolled"),
        ("monitoring", "dropout"), ("monitoring", "tuition"), ("monitoring", "law_edu"),
        ("monitoring", "lang_new"), ("monitoring", "lang_enrolled"),
        ("survey", "tuition"), ("survey", "law_edu"), ("survey", "video30"), ("survey", "lang_new"),
        ("survey", "lang_enrolled"),
    }


def test_margin_is_positive_on_the_safe_side() -> None:
    from decimal import Decimal

    from ieqas.rules.loader import seed_ruleset

    mon = seed_ruleset(track="monitoring", school_type="univ4")
    sur = seed_ruleset(track="survey", school_type="univ4")
    assert mon.get("TUITION", variant="capital").margin(Decimal("84.66")) == Decimal("4.66")  # 80% 이상
    assert mon.tier("DROPOUT", 50).margin(Decimal("6.00")) == Decimal("2.00")  # 8% 미만
    assert mon.tier("DROPOUT", 50).margin(Decimal("9.50")) == Decimal("-1.50")
    assert sur.get("TUITION", variant="capital").margin(Decimal("55")) == Decimal("-5")  # 60% 미만 부실
    assert sur.tier("ILLEGAL_STAY", 10, variant="primary").margin(1) == Decimal("1")  # 2명 이상 부실
    assert mon.get("LANG_CAP").margin(None) is None
