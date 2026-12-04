"""Typed API documents for incident review and recovery.

The service owns these records; exposing their shapes in OpenAPI keeps the
frontend and persisted documents on the same contract.
"""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

from antibocor.domain.models import CognitiveLevel, Compilation, PaperMode, QuestionKind, Sitting


class Document(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


ScopeKind = Literal["instance", "family", "batch", "paper", "storage_site"]
ItemKind = Literal["instance", "family", "paper"]


class ConfirmedScope(Document):
    type: ScopeKind
    id: str


class ScopeItem(Document):
    type: Literal["instance", "family", "batch", "paper"]
    id: str


class IncludableItem(Document):
    type: ItemKind
    id: str


class Numbers(Document):
    expected: int
    found: int


class Channels(Document):
    code: bool
    wording: float
    coverage: float
    numbers: Numbers
    equation: Literal["exact", "operators_differ"] | None
    semantic_rank: int | None
    semantic_cosine: float | None


class InstanceCandidate(Document):
    instance_id: str
    family_id: str
    form_ids: list[str]
    batch_ids: list[str]
    storage_site_ids: list[str]
    question_numbers: dict[str, int]
    language: Literal["ms", "en"]
    stem: str
    level: Literal["instance", "family", "none"]
    agreeing: list[Literal["code", "wording", "numbers", "equation", "semantic"]]
    channels: Channels
    spans: list[int]
    contradictions: list[str]


class PaperCandidate(Document):
    form_id: str
    batch_id: str | None
    storage_site_id: str
    is_reserve: bool
    code: bool
    questions: list[str]
    families: list[str]


class StorageCandidate(Document):
    storage_site_id: str
    form_ids: list[str]
    questions: int
    families: int
    code: bool


class Fusion(Document):
    lead: ScopeItem | None
    lead_reason: str | None
    other_leads: list[ScopeItem]
    shown: list[ScopeItem]
    abstention_reason: str | None
    contradictions: list[str]
    score_note: str
    instances: list[InstanceCandidate]
    families: list[InstanceCandidate]
    papers: list[PaperCandidate]
    storage_sites: list[StorageCandidate]


class OcrLine(Document):
    text: str
    score: float | None
    box: tuple[int, int, int, int] | None
    page: int
    file: int = 0
    revised: bool = False


class OcrTransform(Document):
    corners: list[list[float]] | None
    rotation: float
    flip: bool


class OcrPass(Document):
    name: Literal["original", "corrected", "flipped"]
    page: int
    steps: list[str]
    transform: OcrTransform | None
    width: int
    height: int
    lines: list[OcrLine]
    mean_score: float
    quality: float
    elapsed_ms: int
    chosen: bool
    text: str
    file: int = 0


class Extraction(Document):
    text: str
    method: str
    codes: list[str]
    confidence: float | None
    limitations: list[str]
    lines: list[OcrLine]
    passes: list[OcrPass]
    chosen_pass: Literal["original", "corrected", "flipped"] | None


class SemanticCandidate(Document):
    instance_id: str
    family_id: str
    cosine_similarity: float


class Semantic(Document):
    status: str
    model: str | None = None
    reason: str | None = None
    candidates: list[SemanticCandidate]
    elapsed_ms: int | None = None
    limitations: list[str] | None = None


class HistoricalContent(Document):
    type: Literal["instance", "family"]
    id: str


class HistoricalMatch(Document):
    compilation_id: str
    form_id: str
    batch_id: str | None
    storage_site_id: str
    is_reserve: bool
    code: bool
    instance_ids: list[str]
    family_ids: list[str]
    current_content_matches: list[HistoricalContent]
    contradictions: list[str]


class Historical(Document):
    status: Literal["completed", "limit_exceeded"]
    complete: bool
    searched_forms: int
    matches: list[HistoricalMatch]
    limitations: list[str]


class ReportBasis(Document):
    sha256: str
    revision: int | None


class Report(Document):
    extraction: Extraction
    semantic: Semantic
    fusion: Fusion
    historical: Historical | None = None
    basis: list[ReportBasis] | None = None


class Related(IncludableItem):
    reason: Literal["same_evidence", "same_family", "same_structure", "same_storage_site"]
    related_to: ConfirmedScope
    form_ids: list[str]
    batch_ids: list[str]
    reserve_ids: list[str]
    candidate_count: int


class AffectedCentre(Document):
    batch_id: str
    centre_id: str
    name: str
    candidate_count: int


class Impact(Document):
    scope_type: ScopeKind
    scope_id: str
    included: list[IncludableItem]
    affected_form_ids: list[str]
    affected_batch_ids: list[str]
    compromised_reserve_ids: list[str]
    affected_centres: list[AffectedCentre]
    affected_candidate_count: int
    total_candidate_count: int
    excluded_instance_ids: list[str]
    excluded_family_ids: list[str]
    related: list[Related]
    related_candidate_count: int


class Included(IncludableItem):
    reason: Literal["same_evidence", "same_family", "same_structure", "same_storage_site"]
    at: str


class Decision(Document):
    at: str
    action: Literal["confirmed", "included"]
    scope: ConfirmedScope | None = None
    sitting_status: Literal["not_yet_sat", "sat"] | None = None
    items: list[Included] | None = None
    evidence: list[str] | None = None


Position = Literal["before_sitting", "during_sitting", "after_sitting", "undetermined"]


class Timing(Document):
    first_seen_at: str | None
    submitted_at: str
    reported_posted_at: str | None
    sitting_starts_at: str | None
    sitting_ends_at: str | None
    position: Position
    basis: Literal["first_seen", "submitted"]
    reported_position: Position | None


class Submission(Document):
    filename: str
    submitted_at: str
    first_seen_at: str | None
    reported_posted_at: str | None


class OcrEdit(Document):
    line: int
    original: str
    text: str


class OcrRevision(Document):
    number: int
    at: str
    edits: list[OcrEdit]
    added: list[str]


class EvidenceFile(Document):
    sha256: str
    filename: str
    mime_type: str
    bytes: int
    submissions: list[Submission]
    timing: Timing
    analysis_status: Literal["pending", "completed", "failed"]
    failure_reason: str | None
    extraction: Extraction | None
    revisions: list[OcrRevision]


class Incident(Document):
    id: str
    compilation_id: str
    status: Literal["uploaded", "investigating", "confirmed", "planned", "resolved"]
    created_at: str
    evidence: list[EvidenceFile]
    timing: Timing
    report: Report | None
    scope: ConfirmedScope | None
    impact: Impact | None
    sitting_status: Literal["not_yet_sat", "sat"] | None = None
    resolved_by: str | None = None
    included: list[Included] | None = None
    decisions: list[Decision] | None = None
    analysed_at: str | None = None


class EvidenceAdded(Document):
    incident: Incident
    sha256: str
    duplicate: bool


class SourceWord(Document):
    text: str
    box: tuple[float, float, float, float]
    kind: Literal["word", "number", "equation"]
    lines: list[int]


class SourceMatch(Document):
    form_id: str
    instance_id: str
    language: Literal["ms", "en"]
    located: bool
    page: int | None
    page_count: int
    page_width: float | None
    page_height: float | None
    words: list[SourceWord]


class Shortage(Document):
    section_id: str | None
    objective_id: str
    marks: int
    kind: QuestionKind | None
    cognitive_level: CognitiveLevel | None
    needed: int
    available: int
    inventory_families: int | None = None
    exposed_families: int | None = None
    in_use_families: int | None = None
    remaining_instances: int | None = None


class Assignment(Document):
    batch_id: str
    superseded_form_id: str
    reserve_form_id: str | None = None
    replacement_form_id: str | None = None


AssumptionName = Literal["printing_feasible", "delivery_feasible", "reserve_available", "reserve_separately_protected"]


class ConfirmedAssumptions(Document):
    printing_feasible: bool
    delivery_feasible: bool
    reserve_available: bool
    reserve_separately_protected: bool
    at: str


class QuestionChange(Document):
    number: int
    objective_id: str
    marks: int
    before_instance_id: str | None
    after_instance_id: str | None
    before_family_id: str | None
    after_family_id: str | None
    change: Literal["retained", "renumbered", "replaced"]
    exposed: bool


class AssignmentPreview(Document):
    batch_id: str
    before_form_id: str
    after_form_id: str
    questions: list[QuestionChange]
    retained_family_ids: list[str]
    removed_family_ids: list[str]
    added_family_ids: list[str]


class Plan(Impact):
    id: str
    incident_id: str
    kind: Literal["reserve", "replacement", "resit", "reschedule"]
    applied: bool
    created_at: str
    status: Literal["reserve_available", "reserve_selection_required", "recompilation_available", "intervention_required", "no_primary_affected", "resit_scope"]
    reason: str
    assignments: list[Assignment]
    required_assumptions: list[AssumptionName]
    confirmed_assumptions: ConfirmedAssumptions | None = None
    reserve_ids: list[str] | None = None
    eligible_reserve_ids: list[str] | None = None
    shortages: list[Shortage] | None = None
    replacement_compilation: Compilation | None = None
    preview: list[AssignmentPreview] | None = None


class IncidentExposure(Document):
    incident_id: str
    status: Literal["confirmed", "planned", "resolved"]
    scope: ConfirmedScope
    confirmed_at: str
    instance_count: int
    family_count: int
    affected_candidate_count: int


class StructuralSibling(Document):
    family_id: str
    sibling_of: str


class CumulativeExposure(Document):
    """Confirmed exposure across incidents; structural siblings are uncertain and stay usable."""
    incidents: list[IncidentExposure]
    instance_ids: list[str]
    family_ids: list[str]
    affected_batch_ids: list[str]
    affected_candidate_count: int
    compromised_reserve_ids: list[str]
    allocated_reserve_ids: list[str]
    structural_siblings: list[StructuralSibling]


class DeploymentChange(Document):
    plan_id: str
    from_form: str = Field(alias="from")
    to: str
    at: str


class Deployment(Document):
    compilation_id: str
    batch_id: str
    original_form_id: str
    active_form_id: str
    superseded_form_ids: list[str]
    history: list[DeploymentChange]


class CentrePopulation(Document):
    centre_id: str
    name: str
    candidate_count: int


class BatchDeployment(Document):
    batch_id: str
    batch_name: str
    storage_site_id: str
    centres: list[CentrePopulation]
    candidate_count: int
    original_form_id: str
    active_form_id: str
    active_form_source: Literal["original", "reserve", "replacement"]
    active_form_storage_site_id: str
    sitting: Sitting
    history: list[DeploymentChange]


class ReserveState(Document):
    form_id: str
    storage_site_id: str
    status: Literal["sealed", "assigned", "retired"]
    batch_id: str | None


class PaperReach(Document):
    form_id: str
    batch_ids: list[str]
    candidate_count: int
    reach_batch_ids: list[str]
    reach_candidate_count: int


class SharedBaseline(Document):
    compilation_id: str
    reach_candidate_count: int
    total_candidate_count: int


class ActiveDeployments(Document):
    """The papers each batch will sit now, the state of every reserve and how far one leaked paper in use reaches."""
    compilation_id: str
    mode: PaperMode
    version: int
    total_candidate_count: int
    batches: list[BatchDeployment]
    reserves: list[ReserveState]
    reach: list[PaperReach]
    worst_reach_candidate_count: int
    shared_families_between_papers: int
    shared_baseline: SharedBaseline | None


class ScenarioSummary(Document):
    id: str
    name: str
    preset: str
    created_at: str
    issued: bool
    active: bool


class ScenarioState(Document):
    compilation_id: str
    version: int
    replacement_ids: list[str]


class OptionTiming(Document):
    label: str
    at: str | None
    hours: float | None
    source: Literal["recorded", "computed", "user_entered", "not_entered", "undetermined"]


class OptionExposure(Document):
    candidates_switched: int
    candidates_delayed: int
    uncertain_related_candidates: int
    reserves_with_uncertain_overlap: int
    excluded_family_count: int


class RecoveryOption(Document):
    kind: Literal["reserve", "replacement", "reschedule"]
    available: bool
    recommended: bool
    disabled_reason: str | None
    required_assumptions: list[AssumptionName]
    timings: list[OptionTiming]
    exposure: OptionExposure
    eligible_reserve_ids: list[str]
    shortages: list[Shortage]


class RecoveryOptions(Document):
    """A comparison for the operator; it never chooses or applies anything."""
    sitting_starts_at: str | None
    hours_until_sitting: float | None
    options: list[RecoveryOption]
    recommendation: Literal["reserve", "replacement", "reschedule"] | None
    recommendation_reason: str
