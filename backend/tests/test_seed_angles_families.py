"""The search-angle families (docs/PIPELINE-STEP-5-6-7 R1): composing them in the old per-wave order is the old output."""
import random

import pytest

from phiuto.models import BuyingRole, GoalSpec, Icp, ModelField, ProductModel
from phiuto.plan import ANGLE_KINDS, seed_angles


# the pre-refactor seed_angles, verbatim, as the oracle
def legacy_seed_angles(goal, model, wave=1, found=None):
    geo = " / ".join(goal.geographies)
    sectors = model.icp.sectors or [model.category.value]
    owner = goal.persona[0]
    title = owner.titles[0] if owner.titles else owner.function
    size = ""
    if model.icp.size_min or model.icp.size_max:
        size = f" with roughly {model.icp.size_min or 1}–{model.icp.size_max or 'many'} employees"
    angles = []
    if wave == 1:
        for sector in sectors[:2]:
            angles.append(f"Operating companies in {geo} in the sector: {sector}{size}.")
        if model.named_customers:
            angles.append(
                f"Companies in {geo} that closely resemble these existing customers of the seller "
                f"(same kind of business, similar size): {', '.join(model.named_customers[:6])}. "
                "Do NOT return those customers themselves."
            )
        angles.append(
            f"Companies in {geo} that are right now hiring for, or recently appointed, a '{title}' "
            f"or a similar {owner.function} role — evidence the problem is live."
        )
    elif wave == 2:
        for sector in sectors[2:4] or sectors[:1]:
            angles.append(f"Member lists, award lists, exhibitor lists or industry-association directories of "
                          f"{sector} companies in {geo} — return the member companies, not the directory.")
        if found:
            angles.append(f"Companies in {geo} similar to these good matches already found: {', '.join(found[:6])}. "
                          "Do not return them again.")
        for attr in model.qualifying_attributes[:1]:
            angles.append(f"Companies in {geo} for which this is clearly true: {attr.value}")
    else:
        for signal in goal.signal_focus[:2]:
            angles.append(f"Companies in {geo} where this recently happened: {signal}")
        angles.append(f"Less well-known, smaller or regional companies in {geo} in: {', '.join(sectors[:4])}{size}.")
    return list(dict.fromkeys(angles))[:4]


def _world(rng: random.Random):
    words = ["Plast", "Svets", "Gjuteri", "Verktyg", "Livsmedel", "Logistik", "Bygg", "Energi", "Textil", "Papper"]
    field = ModelField(value="x", status="inferred")
    sectors = [rng.choice(words) + str(i) for i in range(rng.randint(0, 6))]
    model = ProductModel(
        seller_name="S", seller_domain="s.se", offer=field, category=ModelField(value="Software", status="inferred"),
        icp=Icp(sectors=sectors, size_min=rng.choice([None, 10, 50]), size_max=rng.choice([None, 200, 1000])),
        qualifying_attributes=[ModelField(value=f"attr {i}", status="inferred") for i in range(rng.randint(0, 3))],
        named_customers=[f"Customer {i} AB" for i in range(rng.randint(0, 8))])
    persona = [BuyingRole(function=rng.choice(["Sustainability", "Operations"]), relation="decision_maker",
                          titles=rng.choice([[], ["Hållbarhetschef", "CSO"]]), status="inferred")]
    goal = GoalSpec(statement="x", n_leads=5, geographies=rng.choice([["Sweden"], ["Sweden", "Norway"], ["DACH"]]),
                    criteria=[], persona=persona, signal_focus=[f"signal {i}" for i in range(rng.randint(0, 4))])
    return goal, model


@pytest.mark.parametrize("seed", range(40))
def test_the_default_waves_reproduce_the_old_templates_exactly(seed):
    rng = random.Random(seed)
    for _ in range(5):
        goal, model = _world(rng)
        found = rng.choice([None, [], ["Alpha AB", "Beta AB"], [f"Match {i}" for i in range(9)]])
        for wave in (1, 2, 3, 4):
            assert seed_angles(goal, model, wave, found) == legacy_seed_angles(goal, model, wave, found), (seed, wave)


def test_named_families_draw_in_the_order_asked_and_never_more_than_four():
    goal, model = _world(random.Random(3))
    out = seed_angles(goal, model, 2, ["Alpha AB"], kinds=("regional", "sector", "hiring", "directory", "signals"))
    assert 1 <= len(out) <= 4 and len(set(out)) == len(out)
    assert out[0].startswith("Less well-known")                      # the first family asked for comes first
    assert seed_angles(goal, model, 2, None, kinds=("nonsense",)) == legacy_seed_angles(goal, model, 2, None)


def test_every_family_answers_for_any_goal_without_raising():
    for seed in range(30):
        goal, model = _world(random.Random(seed))
        for kind in ANGLE_KINDS:
            assert isinstance(seed_angles(goal, model, 2, ["A"], kinds=(kind,)), list)
