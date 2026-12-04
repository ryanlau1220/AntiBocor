"""Preview replacement papers; applying a preview requires a transactional recheck."""
from __future__ import annotations

from collections.abc import Sequence
from hashlib import sha256
import json

from antibocor.compiler.service import CompilationError, candidate_pool, compile_exam, usable_families
from antibocor.domain.models import Compilation, CompileRequest
from antibocor.recovery.service import Scope, affected, impact


def snapshot_hash(compilation: Compilation, request: CompileRequest, scope_type: Scope, scope_id: str, also: Sequence[tuple[str, str]] = ()) -> str:
    """Fingerprint every input used by a preview; the caller compares it at commit.

    This is an optimistic concurrency token, not a signature or access control.
    The request must already carry all confirmed exclusions.
    """
    payload = {"compilation": compilation.model_dump(mode="json"), "request": request.model_dump(mode="json"), "scope_type": scope_type, "scope_id": scope_id,
               "also": sorted([kind, target] for kind, target in also)}
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def _capacity(shortage: dict, request: CompileRequest, instances: set[str], families: set[str], unaffected: Sequence) -> dict:
    """Where the slot's approved families went: exposed, held by papers still in use, or left for a replacement."""
    matching = [f for f in request.families if f.approval_status == "approved" and f.objective_id == shortage["objective_id"] and f.marks == shortage["marks"]]
    held = {item.family_id for form in unaffected for item in form.instances}
    remaining = [f for f in matching if f.family_id not in families and f.family_id not in held]
    pool = candidate_pool(usable_families(remaining, sorted(families)), request.seed, sorted(instances))
    return {**shortage, "inventory_families": len({f.family_id for f in matching}), "exposed_families": len({f.family_id for f in matching if f.family_id in families}),
            "in_use_families": len({f.family_id for f in matching if f.family_id in held and f.family_id not in families}),
            "remaining_instances": sum(1 for item in pool if item.objective_id == shortage["objective_id"] and item.marks == shortage["marks"])}


def plan_recompilation(compilation: Compilation, scope_type: Scope, scope_id: str, request: CompileRequest, *, also: Sequence[tuple[str, str]] = (),
                       active_form_ids: Sequence[str] | None = None) -> dict:
    """Compile replacements for affected primaries with the shared compiler.

    Never persists, revokes or distributes anything. ``request`` must carry the
    current inventory and every confirmed exclusion; ``also`` lists included
    scope additions; ``active_form_ids`` lists
    papers still in use (defaults to every form in the compilation).
    """
    result = impact(compilation, scope_type, scope_id, also=also)
    token = snapshot_hash(compilation, request, scope_type, scope_id, also)
    base = {**result, "snapshot_hash": token, "assignments": []}
    if not result["matched"]:
        return {**base, "status": "intervention_required", "reason": "The confirmed scope was not found in current papers."}
    if request.blueprint != compilation.blueprint:
        return {**base, "status": "intervention_required", "reason": "The replacement blueprint differs from the original blueprint."}
    active = set(active_form_ids) if active_form_ids is not None else {form.id for form in compilation.forms}
    primaries = [form for form in compilation.forms if form.id in result["affected_form_ids"] and not form.is_reserve and form.id in active]
    if not primaries:
        return {**base, "status": "no_primary_affected", "reason": "No active primary paper needs replacement."}
    instances = set(request.excluded_instance_ids) | set(result["excluded_instance_ids"])
    families = set(request.excluded_family_ids) | set(result["excluded_family_ids"])
    unaffected = [form for form in compilation.forms if form.id in active and form.id not in result["affected_form_ids"]]
    if any(affected(form, instances, families) for form in unaffected):
        return {**base, "status": "intervention_required", "reason": "Another paper in use contains excluded content; resolve all confirmed exposure first."}
    batch_ids = {form.batch_id for form in primaries}
    replacement_request = request.model_copy(update={"batches": [b for b in compilation.batches if b.id in batch_ids], "reserve_count": 0, "structural_balance": compilation.solver_settings.structural_balance,
                                                     "excluded_instance_ids": sorted(instances), "excluded_family_ids": sorted(families)})
    try:
        replacement = compile_exam(replacement_request, existing_forms=unaffected)
    except CompilationError as exc:
        return {**base, "status": "intervention_required", "reason": exc.detail, "compiler_code": exc.code, "shortages": [_capacity(s, request, instances, families, unaffected) for s in exc.shortages]}
    by_batch = {form.batch_id: form for form in replacement.forms}
    assignments = [{"batch_id": form.batch_id, "superseded_form_id": form.id, "replacement_form_id": by_batch[form.batch_id].id} for form in primaries]
    return {**base, "status": "recompilation_available", "reason": "Preview only. Printing, delivery and authorization require operator confirmation.",
            "assignments": assignments, "replacement_compilation": replacement.model_dump(mode="json")}
