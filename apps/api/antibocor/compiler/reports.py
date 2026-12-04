"""Reports about a stored compilation: deterministic replay and per-paper validation."""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import Literal

from antibocor.compiler.service import validate_instance
from antibocor.domain.models import Compilation, ExamForm, FairnessFlag, PaperMode, PaperProfile, StrictModel


class ReplayPaper(StrictModel):
    form_id: str
    matches: bool
    original: list[str]
    replay: list[str]


class ReplayReport(StrictModel):
    compilation_id: str
    matches: bool
    original_status: str
    original_objective: int
    replay_status: str | None
    replay_objective: int | None
    replay_seconds: float | None
    papers: list[ReplayPaper]
    reason: str | None


def replay_report(original: Compilation, replayed: Compilation | None, reason: str | None = None) -> ReplayReport:
    """Compare each paper's instance IDs, in order, with the paper at the same position in the replay."""
    replay = [[item.id for item in form.instances] for form in replayed.forms] if replayed else []
    papers = []
    for index, form in enumerate(original.forms):
        ids = [item.id for item in form.instances]
        again = replay[index] if index < len(replay) else []
        papers.append(ReplayPaper(form_id=form.id, matches=ids == again, original=ids, replay=again))
    return ReplayReport(compilation_id=original.id, matches=replayed is not None and len(replay) == len(papers) and all(p.matches for p in papers),
                        original_status=original.solver_status, original_objective=original.solver_objective,
                        replay_status=replayed.solver_status if replayed else None, replay_objective=replayed.solver_objective if replayed else None,
                        replay_seconds=replayed.solver_seconds if replayed else None, papers=papers, reason=reason)


class InstanceCheck(StrictModel):
    instance_id: str
    family_id: str
    kind: Literal["numeric", "multiple_choice"]
    passed: bool


class Overlap(StrictModel):
    form_id: str
    shared_families: int
    shared_instances: int
    same_paper: bool  # a copy of the same shared-baseline paper, so overlap is expected


class ArtifactCheck(StrictModel):
    kind: Literal["paper", "marking-scheme"]
    sha256: str
    intact: bool


class ValidationReport(StrictModel):
    form_id: str
    compilation_id: str
    mode: PaperMode
    batch_id: str | None
    is_reserve: bool
    storage_site_id: str
    calibration_status: Literal["uncalibrated"] = "uncalibrated"
    passed: bool
    blueprint_satisfied: bool
    instances: list[InstanceCheck]
    max_shared_families: int
    max_shared_instances: int
    overlap: list[Overlap]
    profile: PaperProfile
    flags: list[FairnessFlag]
    artifacts: list[ArtifactCheck]


def validation_report(compilation: Compilation, form_id: str, others: Sequence[ExamForm], artifacts: Sequence[ArtifactCheck]) -> ValidationReport:
    """Re-validate one paper: every instance, the blueprint, overlap with the other papers, and its stored PDFs.

    Fairness flags are copied for review; they never decide ``passed``.
    """
    form = next(f for f in compilation.forms if f.id == form_id)
    blueprint = compilation.blueprint
    checks = [InstanceCheck(instance_id=item.id, family_id=item.family_id, kind=item.kind, passed=validate_instance(item)) for item in form.instances]
    slots: Counter[tuple[str, int]] = Counter()
    for slot in blueprint.slots:
        slots[(slot.objective_id, slot.marks)] += slot.count
    ids = [item.id for item in form.instances]
    blueprint_satisfied = (Counter((item.objective_id, item.marks) for item in form.instances) == slots
                           and form.total_marks == sum(item.marks for item in form.instances) and len(set(ids)) == len(ids))
    shared_copies = {f.id for f in compilation.forms if not f.is_reserve} if compilation.mode == "shared" and not form.is_reserve else set()
    families, instances = {item.family_id for item in form.instances}, set(ids)
    overlap = []
    for other in {o.id: o for o in others if o.id != form_id}.values():
        overlap.append(Overlap(form_id=other.id, shared_families=len(families & {i.family_id for i in other.instances}),
                               shared_instances=len(instances & {i.id for i in other.instances}), same_paper=other.id in shared_copies))
    within_caps = all(o.shared_families <= blueprint.max_shared_families and o.shared_instances <= blueprint.max_shared_instances
                      for o in overlap if not o.same_paper)
    passed = all(c.passed for c in checks) and blueprint_satisfied and within_caps and all(a.intact for a in artifacts)
    profile = next(p for p in compilation.fairness.papers if p.form_id == form_id)
    return ValidationReport(form_id=form.id, compilation_id=compilation.id, mode=compilation.mode, batch_id=form.batch_id, is_reserve=form.is_reserve,
                            storage_site_id=form.storage_site_id, passed=passed, blueprint_satisfied=blueprint_satisfied, instances=checks,
                            max_shared_families=blueprint.max_shared_families, max_shared_instances=blueprint.max_shared_instances, overlap=overlap,
                            profile=profile, flags=[f for f in compilation.fairness.flags if form_id in f.form_ids], artifacts=list(artifacts))
