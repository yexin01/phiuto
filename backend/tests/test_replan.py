"""A new wave hears what the last one got wrong (docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md D5)."""
import pytest

from phiuto.models import Criterion, GoalSpec, Rejected
from phiuto.replan import _SENTENCES, rejection_digest
from phiuto.seed import _brief

GEO = "Is based in, or clearly operates in, Sweden"


def _goal():
    criteria = [Criterion(id="C-geo", kind="hard", status="stated", text=GEO, test_hint=""),
                Criterion(id="C-sector", kind="hard", status="stated", text="Operates in one of these sectors: Plastics",
                          test_hint=""),
                Criterion(id="C-d1", kind="hard", status="stated", text="Is NOT this kind of company: agencies",
                          test_hint="")]
    return GoalSpec(statement="x", n_leads=3, geographies=["Sweden"], criteria=criteria, persona=[])


def _r(code, reason, stage="criteria", name="Acme AB", domain="acme.se"):
    return Rejected(company_name=name, domain=domain, reason_code=code, reason=reason, stage=stage)


def _failed(text, n):
    return [_r("failed_hard_criterion", f"{text} — nothing on the site says so") for _ in range(n)]


def test_a_wave_of_directories_says_so():
    wave = [_r("unresolvable_entity", "Not an operating company's own site (directory, media or listing page).",
               stage="website") for _ in range(4)] + [_r("duplicate", "same company")]
    assert rejection_digest(wave, _goal()) == [_SENTENCES["directory"]]


def test_each_criterion_kind_gets_its_own_sentence_and_the_commonest_comes_first():
    goal = _goal()
    wave = (_failed(GEO, 4) + _failed("Operates in one of these sectors: Plastics", 3)
            + _failed("Is NOT this kind of company: agencies", 3))
    assert rejection_digest(wave, goal) == [_SENTENCES["geography"], _SENTENCES["not_for"], _SENTENCES["sector"]]   # ties: the table order
    assert rejection_digest(wave, goal, limit=1) == [_SENTENCES["geography"]]


def test_a_mistake_that_does_not_stand_out_is_not_reported():
    goal = _goal()
    assert rejection_digest([], goal) == []
    assert rejection_digest(_failed(GEO, 2), goal) == []                       # fewer than min_count
    assert rejection_digest(_failed(GEO, 3) + [_r("not_attempted", "x")] * 20, goal) == []   # under min_share


def test_the_longest_matching_criterion_wins_and_unplaceable_rejections_are_left_out():
    goal = _goal()
    goal.criteria.append(Criterion(id="C-q1", kind="hard", status="stated", text=GEO + " and exports", test_hint=""))
    wave = _failed(GEO + " and exports", 3)
    assert rejection_digest(wave, goal) == [_SENTENCES["sector"]]               # C-q1, not C-geo
    assert rejection_digest([_r("failed_hard_criterion", "Some other words — x")] * 5, goal) == []


def test_no_name_domain_or_quote_can_reach_the_digest():
    wave = [_r("unresolvable_entity", "Not an operating company's own site (directory) Karin Lindqvist", stage="website",
               name="Karin Lindqvist", domain="karin-lindqvist.se") for _ in range(5)]
    out = rejection_digest(wave, _goal())
    assert out and all("Karin" not in line and "lindqvist" not in line.casefold() for line in out)
    assert all(line in _SENTENCES.values() and len(line) <= 160 for line in out)


def test_the_same_rejections_always_give_the_same_lines():
    wave = _failed(GEO, 3) + _failed("Is NOT this kind of company: agencies", 3)
    assert rejection_digest(wave, _goal()) == rejection_digest(list(reversed(wave)), _goal())


def test_ten_thousand_rejections_are_read_at_once():
    import time
    wave = _failed(GEO, 10_000)
    started = time.perf_counter()
    assert rejection_digest(wave, _goal()) == [_SENTENCES["geography"]]
    assert time.perf_counter() - started < 2.0


def test_the_brief_carries_the_digest_and_is_unchanged_without_one():
    from phiuto.models import ModelField, ProductModel
    field = ModelField(value="x", status="inferred")
    model = ProductModel(seller_name="S", seller_domain="s.se", offer=field, category=field)
    goal = _goal()
    assert _brief(goal, model) == _brief(goal, model, ())
    assert "AVOID" not in _brief(goal, model)
    assert _SENTENCES["directory"] in _brief(goal, model, [_SENTENCES["directory"]])


def test_the_engine_passes_the_digest_to_the_next_wave(run_engine, monkeypatch):
    seen: list[tuple[int, tuple]] = []
    from phiuto import discover
    real = discover.Discovery.wave

    async def spy(self, wave, angles, need, *, avoid=()):
        seen.append((wave, tuple(avoid)))
        return await real(self, wave, angles, need, avoid=avoid)

    monkeypatch.setattr(discover.Discovery, "wave", spy)
    run_engine(n_leads=10)
    assert seen and seen[0][1] == ()                                            # wave 1 has nothing to correct


# ── R3: a wave never re-asks a question ─────────────────────────────────────────────────────────────────────────────
import random                                           # noqa: E402

from phiuto.replan import _asks, _overlap, dedupe_angles     # noqa: E402

A = "Operating companies in Sweden in the sector: Plastic injection moulding."
B = "Member lists of plastic injection moulding companies in Sweden — return the member companies, not the directory."
C = "Companies in Sweden that are right now hiring for a Sustainability manager role."


def similarity(a: str, b: str) -> float:
    return _overlap(_asks(a), _asks(b))


def test_the_same_question_in_other_words_is_a_repeat_and_a_different_one_is_not():
    assert similarity(A, A) == 1.0
    assert similarity(A, "Operating companies in Sweden in the sector: plastic injection moulding") >= 0.9
    assert similarity(A, C) < 0.3
    assert similarity("", "") == 1.0 and similarity("", A) == 0.0


def test_dedupe_drops_repeats_of_earlier_waves_and_of_the_same_wave_and_keeps_order():
    assert dedupe_angles([A, B, C], [A]) == [B, C]
    assert dedupe_angles([B, B, C], []) == [B, C]
    assert dedupe_angles([C, A], [B]) == [C, A]
    assert dedupe_angles([], [A]) == [] and dedupe_angles([A], []) == [A]


def test_a_wave_of_nothing_but_repeats_asks_nothing():
    near = "Operating companies in Sweden in the sector: plastic injection moulding, Skåne"
    assert similarity(near, A) >= 0.6
    assert dedupe_angles([A, A.replace("Sweden", "Sweden "), near], [A]) == []


def test_a_run_with_nothing_new_to_ask_ends_instead_of_asking_again(run_engine, settings, monkeypatch):
    from phiuto import discover, engine
    settings.max_waves, settings.llm_angles = 6, False
    sent: list[str] = []
    real = discover.seed_wave

    async def spy(ctx, goal, model, angles, *rest):
        sent.extend(angles)
        return await real(ctx, goal, model, angles, *rest)

    monkeypatch.setattr(discover, "seed_wave", spy)
    monkeypatch.setattr(engine, "seed_angles", lambda *_a, **_kw: ["Firms that make pumps"])
    _run, result = run_engine(n_leads=50)
    assert sent.count("Firms that make pumps") == 1 and len(sent) == len(set(sent))
    assert result.gap_report.termination == "diminishing_returns"


def test_accents_and_case_do_not_hide_a_repeat():
    assert similarity("Företag i Göteborg som tillverkar plast", "FORETAG I GOTEBORG SOM TILLVERKAR PLAST") == 1.0


@pytest.mark.parametrize("seed", range(30))
def test_dedupe_is_a_subsequence_never_longer_and_deterministic(seed):
    rng = random.Random(seed)
    vocab = ["plast", "svets", "gjuteri", "verktyg", "hållbarhet", "export", "norra", "södra", "region", "chef"]
    make = lambda: " ".join(rng.choice(vocab) for _ in range(rng.randint(0, 8)))        # noqa: E731
    asked, new = [make() for _ in range(rng.randint(0, 20))], [make() for _ in range(rng.randint(0, 10))]
    out = dedupe_angles(new, asked)
    assert len(out) <= max(len(new), 0) and dedupe_angles(new, asked) == out
    it = iter(new)
    assert all(any(x == y for y in it) for x in out)                                    # a subsequence of new


def test_ten_thousand_asked_angles_and_a_megabyte_angle_are_bounded():
    import time
    asked = [f"angle number {i} about sector {i % 50} in region {i % 17}" for i in range(10_000)]
    started = time.perf_counter()
    dedupe_angles([A, B, C, "x" * 1_000_000], asked)
    assert time.perf_counter() - started < 3.0


# ── R1: the next wave aimed at what the last one got wrong ──────────────────────────────────────────────────────────
from phiuto.evaluator import Deficit                    # noqa: E402
from phiuto.plan import ANGLE_KINDS                     # noqa: E402
from phiuto.replan import NextWave, merge_avoid, plan_next   # noqa: E402


def test_no_deficit_leaves_the_wave_to_its_own_templates():
    assert plan_next(()) == NextWave() and plan_next([Deficit("all_unreachable"), Deficit("nonsense")]) == NextWave()


def test_each_deficit_picks_its_families_and_its_fixed_correction():
    assert plan_next([Deficit("directories_dominate")]).kinds[0] == "directory"
    assert plan_next([Deficit("directories_dominate")]).avoid_extra == (_SENTENCES["directory"],)
    assert plan_next([Deficit("wrong_geography")]).kinds[0] == "regional"
    assert plan_next([Deficit("wrong_geography")]).avoid_extra == (_SENTENCES["geography"],)
    assert plan_next([Deficit("short_of_candidates")]).avoid_extra == ()


def test_two_deficits_take_the_union_in_order_capped_at_four_and_only_known_families():
    out = plan_next([Deficit("directories_dominate"), Deficit("wrong_geography"), Deficit("criteria_too_strict")])
    assert len(out.kinds) == 4 and len(set(out.kinds)) == 4 and set(out.kinds) <= set(ANGLE_KINDS)
    assert out.kinds[:3] == ("directory", "lookalike", "sector")


def test_the_corrections_are_merged_once_each_and_capped():
    assert merge_avoid(["a", "b"], ["b", "c", "d"]) == ["a", "b", "c"] and merge_avoid([], [], limit=3) == []
    assert merge_avoid(["a"], limit=0) == []
