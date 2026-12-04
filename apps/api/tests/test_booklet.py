from math import prod

from antibocor.compiler.booklet import booklet_families
from antibocor.compiler.fixtures import demo_families
from antibocor.compiler.service import family_report, generate_instances, siblings, validate_instance
from antibocor.domain.models import OPTION_LABELS, MultipleChoiceFamily, MultipleChoiceInstance


def test_every_booklet_family_yields_independently_validated_instances():
    families = booklet_families()
    inventory = demo_families() + families
    assert len(families) == 36 and len({f.family_id for f in inventory}) == 60
    for objective in {f.objective_id for f in families}:
        same = [f for f in families if f.objective_id == objective]
        assert len(same) == 9 and sum(isinstance(f, MultipleChoiceFamily) for f in same) == 4, objective
    for family in families:
        number = int(family.family_id.rsplit(".", 1)[1])
        assert isinstance(family, MultipleChoiceFamily) == (number <= 10), family.family_id
        report = family_report(family)
        assert report["valid"] >= 20 and report["valid"] == report["checked"], family.family_id
        assert not siblings(family, inventory), family.family_id
        for item in generate_instances(family, limit=50):
            assert validate_instance(item)
            assert "{" not in item.stem.en
            if isinstance(item, MultipleChoiceInstance):
                assert len(set(item.options)) == 4 and item.options[OPTION_LABELS.index(item.key)] == item.answer


# For every booklet family, the shown values that state the quantity the
# question asks for under another condition: the cost of another mass, the
# days another herd is fed, the balance before a payment.
SAME_QUANTITY = {
    **{f"demo.linear.{n:03d}": () for n in range(7, 15)}, "demo.linear.015": ("r",),
    **{f"demo.variation.{n:03d}": ("r",) for n in (7, 8, 11, 12, 13, 14, 15)}, "demo.variation.009": (), "demo.variation.010": (),
    "demo.money.007": (), "demo.money.008": ("p",), "demo.money.009": ("t",), "demo.money.010": (), "demo.money.011": (), "demo.money.012": ("y",),
    "demo.money.013": (), "demo.money.014": (), "demo.money.015": ("b",),
    **{f"demo.motion.{n:03d}": () for n in range(7, 16)}, "demo.motion.010": ("u",), "demo.motion.014": ("a",),
}


def test_no_booklet_question_states_its_own_answer():
    families = booklet_families()
    assert set(SAME_QUANTITY) == {f.family_id for f in families}
    for family in families:
        given = SAME_QUANTITY[family.family_id]
        assert set(given) <= family.shown_names(), family.family_id
        if not given:
            continue
        everything = generate_instances(family, limit=prod(len(p.values()) for p in family.parameters))
        stated = [item.prompt.en for item in everything if int(item.answer) in {item.values[name] for name in given}]
        assert everything and not stated, (family.family_id, stated[:3])
