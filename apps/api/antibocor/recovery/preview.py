"""What a recovery plan changes on each affected paper, before anything is applied."""
from __future__ import annotations

from collections.abc import Sequence
from itertools import zip_longest

from antibocor.domain.models import Compilation


def _change(before, after) -> str:
    if before is not None and after is not None and before.id == after.id:
        return "retained"
    if before is not None and after is not None and before.family_id == after.family_id:
        return "renumbered"
    return "replaced"


def assignment_preview(view: Compilation, assignments: Sequence[dict], replacement: Compilation | None,
                       excluded_instance_ids: Sequence[str], excluded_family_ids: Sequence[str]) -> list[dict]:
    """Pair the questions of each superseded paper with its successor by position.

    Both papers follow the blueprint's slot order, so position N on one is the
    same slot on the other. ``exposed`` marks a superseded question whose
    instance or family the plan excludes.
    """
    forms = {form.id: form for form in view.forms}
    if replacement is not None:
        forms.update({form.id: form for form in replacement.forms})
    instances, families = set(excluded_instance_ids), set(excluded_family_ids)
    previews = []
    for assignment in assignments:
        before = forms[assignment["superseded_form_id"]]
        after = forms[assignment.get("reserve_form_id") or assignment["replacement_form_id"]]
        questions = []
        for number, (old, new) in enumerate(zip_longest(before.instances, after.instances), start=1):
            slot = new or old
            questions.append({"number": number, "objective_id": slot.objective_id, "marks": slot.marks,
                              "before_instance_id": old.id if old else None, "after_instance_id": new.id if new else None,
                              "before_family_id": old.family_id if old else None, "after_family_id": new.family_id if new else None,
                              "change": _change(old, new), "exposed": old is not None and (old.id in instances or old.family_id in families)})
        old_families = {item.family_id for item in before.instances}
        new_families = {item.family_id for item in after.instances}
        previews.append({"batch_id": assignment["batch_id"], "before_form_id": before.id, "after_form_id": after.id, "questions": questions,
                         "retained_family_ids": sorted(old_families & new_families), "removed_family_ids": sorted(old_families - new_families),
                         "added_family_ids": sorted(new_families - old_families)})
    return previews
