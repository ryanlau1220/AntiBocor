"""The dependency trace of an exposure, in SQL over the relational edges.

recovery.service.impact computes the same fields in Python from the active view;
a test keeps the two equal.
"""
from collections.abc import Sequence

from sqlalchemy import text

from antibocor.recovery.service import _check

# Papers in use are each deployment's active paper (ordered by the original
# paper's position) followed by the reserves not yet activated or retired.
# Every row read belongs to :scenario_id.
TRACE = text("""
WITH current AS (
    SELECT compilation_id FROM scenario_state WHERE scenario_id = :scenario_id
), papers AS (
    SELECT d.active_form_id AS form_id, d.batch_id, false AS is_reserve, a.storage_site_id, o.position AS ord
    FROM deployments d
    JOIN current ON current.compilation_id = d.compilation_id
    JOIN forms a ON a.scenario_id = d.scenario_id AND a.id = d.active_form_id
    JOIN forms o ON o.scenario_id = d.scenario_id AND o.id = d.original_form_id
    WHERE d.scenario_id = :scenario_id
    UNION ALL
    SELECT f.id, NULL, true, f.storage_site_id, f.position
    FROM forms f
    JOIN current ON current.compilation_id = f.compilation_id
    WHERE f.scenario_id = :scenario_id AND f.is_reserve
      AND NOT EXISTS (SELECT 1 FROM deployments d
                      WHERE d.scenario_id = f.scenario_id AND d.compilation_id = f.compilation_id AND d.active_form_id = f.id)
      AND NOT EXISTS (SELECT 1 FROM deployment_changes c
                      WHERE c.scenario_id = f.scenario_id AND c.compilation_id = f.compilation_id AND c.from_form_id = f.id)
), items AS (
    SELECT p.form_id, fi.instance_id, i.family_id
    FROM papers p
    JOIN form_instances fi ON fi.scenario_id = :scenario_id AND fi.form_id = p.form_id
    JOIN instances i ON i.scenario_id = fi.scenario_id AND i.id = fi.instance_id
), scopes AS (
    SELECT * FROM unnest(CAST(:kinds AS text[]), CAST(:targets AS text[])) AS s(kind, target)
), held AS (
    SELECT p.form_id, s.kind FROM papers p JOIN scopes s ON s.kind = 'batch' AND s.target = p.batch_id
    UNION
    SELECT p.form_id, s.kind FROM papers p JOIN scopes s ON s.kind = 'paper' AND s.target = p.form_id
    UNION
    SELECT p.form_id, s.kind FROM papers p JOIN scopes s ON s.kind = 'storage_site' AND s.target = p.storage_site_id
    UNION
    SELECT it.form_id, s.kind FROM items it JOIN scopes s ON s.kind = 'instance' AND s.target = it.instance_id
    UNION
    SELECT it.form_id, s.kind FROM items it JOIN scopes s ON s.kind = 'family' AND s.target = it.family_id
), revealed AS (
    SELECT it.instance_id, it.family_id
    FROM items it
    JOIN held h ON h.form_id = it.form_id
    WHERE h.kind IN ('batch', 'paper', 'storage_site')
), exposed_instances AS (
    SELECT target AS id FROM scopes WHERE kind = 'instance'
    UNION
    SELECT instance_id FROM revealed
), exposed_families AS (
    SELECT target AS id FROM scopes WHERE kind = 'family'
    UNION
    SELECT family_id FROM revealed
), affected AS (
    SELECT p.*
    FROM papers p
    WHERE p.form_id IN (SELECT form_id FROM held)
       OR p.form_id IN (SELECT form_id FROM items
                        WHERE instance_id IN (SELECT id FROM exposed_instances) OR family_id IN (SELECT id FROM exposed_families))
), affected_batches AS (
    SELECT DISTINCT batch_id FROM affected WHERE batch_id IS NOT NULL
), affected_centres AS (
    SELECT c.batch_id, c.id, c.name, c.candidate_count, c.position
    FROM centres c
    JOIN affected_batches b ON b.batch_id = c.batch_id
    WHERE c.scenario_id = :scenario_id
)
SELECT json_build_object(
    'affected_form_ids', coalesce((SELECT json_agg(form_id ORDER BY ord) FROM affected), '[]'::json),
    'affected_batch_ids', coalesce((SELECT json_agg(batch_id ORDER BY batch_id COLLATE "C") FROM affected_batches), '[]'::json),
    'affected_centres', coalesce((SELECT json_agg(json_build_object('batch_id', batch_id, 'centre_id', id, 'name', name, 'candidate_count', candidate_count)
                                                  ORDER BY batch_id COLLATE "C", position) FROM affected_centres), '[]'::json),
    'compromised_reserve_ids', coalesce((SELECT json_agg(form_id ORDER BY ord) FROM affected WHERE is_reserve), '[]'::json),
    'affected_candidate_count', (SELECT coalesce(sum(candidate_count), 0)::integer FROM affected_centres),
    'total_candidate_count', (SELECT coalesce(sum(c.candidate_count), 0)::integer
                              FROM centres c
                              JOIN deployments d ON d.scenario_id = c.scenario_id AND d.batch_id = c.batch_id
                              JOIN current ON current.compilation_id = d.compilation_id
                              WHERE c.scenario_id = :scenario_id),
    'excluded_instance_ids', coalesce((SELECT json_agg(id ORDER BY id COLLATE "C") FROM exposed_instances), '[]'::json),
    'excluded_family_ids', coalesce((SELECT json_agg(id ORDER BY id COLLATE "C") FROM exposed_families), '[]'::json),
    'matched', EXISTS (SELECT 1 FROM affected)
)
""")


def trace(session, scenario_id: str, scope_type: str, scope_id: str, *, also: Sequence[tuple[str, str]] = ()) -> dict:
    """Papers, batches, centres and exclusions that the confirmed scope and ``also`` reach among the scenario's papers in use."""
    scopes = [(scope_type, scope_id), *also]
    for kind, target in scopes:
        _check(kind, target)
    return session.execute(TRACE, {"scenario_id": scenario_id, "kinds": [kind for kind, _ in scopes], "targets": [target for _, target in scopes]}).scalar_one()
