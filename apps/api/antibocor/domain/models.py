"""Typed contracts shared by the deterministic exam pipeline."""
from datetime import datetime, timedelta, timezone
from math import prod
import re
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator
from typing_extensions import TypeAliasType

from antibocor.domain.expressions import PLACEHOLDER, names, parse_expression, parse_relation
from antibocor.domain.units import UNITS, UnitId

IDENTIFIER = r"^[a-zA-Z0-9_.-]{1,80}$"
NAME = r"^[a-z][a-z0-9_]{0,15}$"
MAX_COMBINATIONS = 20_000
OPTION_LABELS = ("A", "B", "C", "D")
QuantityRole = Literal["target", "given", "constant", "intermediate"]
MYT = timezone(timedelta(hours=8))  # Malaysia time, in which every sitting is held

PaperMode = Literal["isolated", "shared"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BilingualText(StrictModel):
    ms: str = Field(min_length=1, max_length=600)
    en: str = Field(min_length=1, max_length=600)


class Parameter(StrictModel):
    name: str = Field(pattern=NAME)
    min: int = Field(ge=0, le=100_000)
    max: int = Field(ge=0, le=100_000)
    step: int = Field(default=1, ge=1, le=10_000)

    @model_validator(mode="after")
    def bounded(self):
        if self.min > self.max:
            raise ValueError(f"{self.name}: min must not exceed max")
        if len(self.values()) > 200:
            raise ValueError(f"{self.name}: at most 200 values are allowed")
        return self

    def values(self) -> range:
        return range(self.min, self.max + 1, self.step)


class Derived(StrictModel):
    name: str = Field(pattern=NAME)
    expression: str

    @field_validator("expression")
    @classmethod
    def parses(cls, value: str) -> str:
        parse_expression(value)
        return value


class SourceRef(StrictModel):
    document_version_id: str
    page: int | None = Field(default=None, ge=1)
    chunk_id: str


class Label(StrictModel):
    """The bilingual name of a quantity, used to write and check the question."""
    ms: str = Field(min_length=1, max_length=80)
    en: str = Field(min_length=1, max_length=80)


class Quantity(StrictModel):
    """One named quantity of a family, with its semantic role, unit and bilingual label."""
    name: str = Field(pattern=NAME)
    role: QuantityRole
    unit: UnitId | None = None
    label: Label


def _short(text: BilingualText) -> BilingualText:
    if len(text.ms) > 200 or len(text.en) > 200:
        raise ValueError("At most 200 characters per language")
    return text


class MarkingStep(StrictModel):
    """One line of worked solution: an expression of shown values, its mark and bilingual label."""
    expression: str
    marks: int = Field(ge=1)
    label: BilingualText

    @field_validator("expression")
    @classmethod
    def parses(cls, value: str) -> str:
        parse_expression(value)
        return value

    @field_validator("label")
    @classmethod
    def bounded(cls, value: BilingualText) -> BilingualText:
        return _short(value)


class Distractor(StrictModel):
    """A wrong multiple-choice option and the misconception it models."""
    expression: str
    rationale: BilingualText

    @field_validator("expression")
    @classmethod
    def parses(cls, value: str) -> str:
        parse_expression(value)
        return value

    @field_validator("rationale")
    @classmethod
    def bounded(cls, value: BilingualText) -> BilingualText:
        return _short(value)


class WorkingStep(StrictModel):
    """A rendered marking-scheme step for one instance."""
    label: BilingualText
    text: str
    value: str
    marks: int


class FamilyBase(StrictModel):
    """A reusable question structure written in the typed expression language.

    Values are chosen answer-first: parameters are sampled, derived values are
    computed exactly, and the unknown is hidden from the candidate.
    """
    schema_version: Literal["4.0"] = "4.0"
    family_id: str = Field(pattern=IDENTIFIER)
    version: int = Field(default=1, ge=1)
    subject: str = "Mathematics"
    objective_id: str = Field(min_length=1, max_length=100)
    cognitive_level: Literal["knowledge", "application", "reasoning"] = "application"
    marks: int = Field(ge=1, le=20)
    stem: BilingualText
    parameters: list[Parameter] = Field(min_length=1, max_length=5)
    derived: list[Derived] = Field(default_factory=list, max_length=4)
    quantities: list[Quantity] = Field(min_length=1)
    unknown: str = Field(pattern=r"^[a-z]$")
    relation: str
    show_relation: bool = False
    steps: list[MarkingStep] = Field(default_factory=list, max_length=4)
    source_refs: list[SourceRef] = Field(min_length=1)
    calibration_status: Literal["uncalibrated"] = "uncalibrated"
    approval_status: Literal["draft", "validated", "approved", "rejected"] = "draft"

    def declared(self) -> list[str]:
        """Parameter names, then derived names, in declaration order."""
        return [p.name for p in self.parameters] + [d.name for d in self.derived]

    def quantity(self, name: str) -> Quantity:
        return next(q for q in self.quantities if q.name == name)

    @property
    def target(self) -> Quantity:
        return next(q for q in self.quantities if q.role == "target")

    @property
    def answer_unit(self) -> str | None:
        """The printed symbol of the target's unit, or None when it prints no unit."""
        unit = self.target.unit
        return UNITS[unit].symbol if unit else None

    def shown_names(self) -> set[str]:
        """Names whose values the candidate sees: stem placeholders, plus the displayed relation's."""
        shown = set(PLACEHOLDER.findall(self.stem.en))
        if self.show_relation:
            shown |= names(parse_relation(self.relation)) - {self.unknown}
        return shown

    def given_names(self) -> set[str]:
        """Values the candidate is given, not computes."""
        return self.shown_names()

    @model_validator(mode="after")
    def coherent(self):
        declared = self.declared()
        for index, item in enumerate(self.derived):
            # A derived value may use parameters and the derived values before it.
            missing = names(parse_expression(item.expression)) - set(declared[:len(self.parameters) + index])
            if missing:
                raise ValueError(f"{item.name} uses undefined values: {', '.join(sorted(missing))}")
        if len(set(declared)) != len(declared):
            raise ValueError("Parameter and derived names must be unique")
        if self.unknown not in declared:
            raise ValueError(f"The unknown {self.unknown} must be listed in parameters (sampled answer) or derived (computed answer)")
        used = names(parse_relation(self.relation))
        if used - set(declared):
            raise ValueError(f"The relation uses undefined values: {', '.join(sorted(used - set(declared)))}")
        if self.unknown not in used:
            raise ValueError(f"The relation must contain the unknown {self.unknown}")
        shown = {lang: set(PLACEHOLDER.findall(getattr(self.stem, lang))) for lang in ("ms", "en")}
        if shown["ms"] != shown["en"]:
            raise ValueError("Malay and English stems must show the same values")
        if self.unknown in shown["en"]:
            raise ValueError(f"The stem must not reveal the unknown {self.unknown}")
        if shown["en"] - set(declared):
            raise ValueError(f"The stem shows undefined values: {', '.join(sorted(shown['en'] - set(declared)))}")
        hidden = used - {self.unknown} - self.shown_names()
        if hidden:
            raise ValueError(f"The candidate cannot see {', '.join(sorted(hidden))}; show it in the stem or display the relation")
        if prod(len(p.values()) for p in self.parameters) > MAX_COMBINATIONS:
            raise ValueError(f"Parameter domains exceed {MAX_COMBINATIONS} combinations")
        if [q.name for q in self.quantities] != declared:
            raise ValueError("Quantities must list every declared name once, in declaration order")
        targets = [q for q in self.quantities if q.role == "target"]
        if len(targets) != 1 or targets[0].name != self.unknown:
            raise ValueError(f"Exactly one quantity must have role 'target' and it must be the unknown {self.unknown}")
        shown = self.shown_names()
        given_not_shown = [q.name for q in self.quantities if q.role == "given" and q.name not in shown]
        if given_not_shown:
            raise ValueError(f"Given quantities must be shown to the candidate: {', '.join(sorted(given_not_shown))}")
        for step in self.steps:
            step_names = names(parse_expression(step.expression))
            not_shown = step_names - shown
            if not_shown:
                raise ValueError(f"A marking step may use only shown values: {', '.join(sorted(not_shown))}")
        if self.steps and sum(step.marks for step in self.steps) != self.marks:
            raise ValueError("Marking step marks must sum to the family's marks")
        return self


class NumericFamily(FamilyBase):
    """The candidate writes the answer, with working."""
    kind: Literal["numeric"] = "numeric"


class MultipleChoiceFamily(FamilyBase):
    """Four options: the answer and three distractors computed from common-error expressions."""
    kind: Literal["multiple_choice"] = "multiple_choice"
    distractors: list[Distractor] = Field(min_length=3, max_length=3)

    @field_validator("distractors")
    @classmethod
    def distinct_expressions(cls, value: list[Distractor]) -> list[Distractor]:
        trees = [parse_expression(d.expression) for d in value]
        if len(set(trees)) != len(trees):
            raise ValueError("Distractors must be distinct expressions")
        return value

    @model_validator(mode="after")
    def distractors_declared(self):
        declared = set(self.declared())
        for distractor in self.distractors:
            missing = names(parse_expression(distractor.expression)) - declared
            if missing:
                raise ValueError(f"The distractor {distractor.expression} uses undefined values: {', '.join(sorted(missing))}")
        return self


class TableRow(StrictModel):
    label: BilingualText
    cells: list[str] = Field(min_length=1, max_length=3)  # declared names, one per column

    @field_validator("label")
    @classmethod
    def bounded(cls, value: BilingualText) -> BilingualText:
        if len(value.ms) > 60 or len(value.en) > 60:
            raise ValueError("Row labels have at most 60 characters per language")
        return value


class DataTable(StrictModel):
    """Values shown to the candidate as a table, or drawn as a bar chart of one column. Cells are declared names; the table holds no numbers of its own."""
    display: Literal["table", "bar_chart"] = "table"
    label_header: BilingualText
    columns: list[BilingualText] = Field(min_length=1, max_length=3)
    rows: list[TableRow] = Field(min_length=2, max_length=6)

    @model_validator(mode="after")
    def rectangular(self):
        if any(len(row.cells) != len(self.columns) for row in self.rows):
            raise ValueError("Every row needs one cell per column")
        if self.display == "bar_chart" and len(self.columns) != 1:
            raise ValueError("A bar chart draws exactly one column")
        if any(not re.fullmatch(NAME, cell) for row in self.rows for cell in row.cells):
            raise ValueError("Cells must be declared names")
        return self

    def cell_names(self) -> set[str]:
        return {cell for row in self.rows for cell in row.cells}


class Part(StrictModel):
    """One lettered part of a structured question: a prompt, the value it asks for and the marks it carries.

    The relation is ``name = expression`` over values the candidate is shown or computed in an earlier part.
    """
    prompt: BilingualText
    unknown: str = Field(pattern=r"^[a-z]$")
    relation: str
    marks: int = Field(ge=1, le=10)

    @field_validator("prompt")
    @classmethod
    def bounded(cls, value: BilingualText) -> BilingualText:
        return _short(value)

    @model_validator(mode="after")
    def explicit(self):
        left, _, right = self.relation.partition("=")
        if left.strip() != self.unknown or not right.strip():
            raise ValueError(f"A part's relation must have the form {self.unknown} = expression")
        parse_expression(right)
        return self

    @property
    def expression(self) -> str:
        return self.relation.partition("=")[2].strip()

    def prompt_names(self) -> set[str]:
        return {name for lang in ("ms", "en") for name in PLACEHOLDER.findall(getattr(self.prompt, lang))}


class StructuredFamily(FamilyBase):
    """A multi-part question over one context, optionally with a table or bar chart.

    The base relation and unknown are those of the last part, the answer target; the
    family's marks are the parts' marks. A part may use the answers to earlier parts.
    """
    kind: Literal["structured"] = "structured"
    # A table's cells and the parts' answers are values too, so a structured family declares more than a single-answer one.
    parameters: list[Parameter] = Field(min_length=1, max_length=8)
    derived: list[Derived] = Field(default_factory=list, max_length=8)
    table: DataTable | None = None
    parts: list[Part] = Field(min_length=2, max_length=4)

    def shown_names(self) -> set[str]:
        """Values on the page, plus the candidate's own answers to earlier parts."""
        shown = super().shown_names() | {name for part in self.parts for name in part.prompt_names()}
        if self.table:
            shown |= self.table.cell_names()
        return shown | {part.unknown for part in self.parts[:-1]}

    def given_names(self) -> set[str]:
        return self.shown_names() - {part.unknown for part in self.parts}

    @model_validator(mode="after")
    def parts_coherent(self):
        last = self.parts[-1]
        if (last.unknown, last.relation) != (self.unknown, self.relation):
            raise ValueError("The family's unknown and relation must be those of the last part")
        if sum(part.marks for part in self.parts) != self.marks:
            raise ValueError("The parts' marks must add up to the family's marks")
        if self.steps or self.show_relation:
            raise ValueError("A structured family is marked by its parts, with no steps or displayed relation")
        declared = set(self.declared())
        answers = [part.unknown for part in self.parts]
        if len(set(answers)) != len(answers) or set(answers) - declared:
            raise ValueError("Each part must ask for its own declared value")
        for quantity in self.quantities:
            if quantity.name in answers[:-1] and quantity.role != "intermediate":
                raise ValueError(f"The answer to an earlier part, {quantity.name}, must have role 'intermediate'")
        earlier: set[str] = set()
        on_page = self.given_names()
        for part in self.parts:
            used = names(parse_expression(part.expression))
            if used - declared:
                raise ValueError(f"Part {part.unknown} uses undefined values: {', '.join(sorted(used - declared))}")
            if used - on_page - earlier:
                raise ValueError(f"Part {part.unknown} uses values the candidate cannot see: {', '.join(sorted(used - on_page - earlier))}")
            if set(PLACEHOLDER.findall(part.prompt.ms)) != set(PLACEHOLDER.findall(part.prompt.en)):
                raise ValueError("Malay and English part prompts must show the same values")
            if part.prompt_names() - declared or part.prompt_names() & set(answers):
                raise ValueError("A part prompt may show only declared values that are not answers")
            earlier.add(part.unknown)
        if self.table and (self.table.cell_names() - declared or self.table.cell_names() & set(answers)):
            raise ValueError("Table cells must be declared values that are not answers")
        return self


QuestionFamily = TypeAliasType("QuestionFamily", Annotated[NumericFamily | MultipleChoiceFamily | StructuredFamily, Field(discriminator="kind")])
parse_family = TypeAdapter(QuestionFamily).validate_python


QuestionKind = Literal["numeric", "multiple_choice", "structured"]
CognitiveLevel = Literal["knowledge", "application", "reasoning"]
MAX_QUESTIONS = 60


class BlueprintSlot(StrictModel):
    """``count`` questions on one objective and mark value; a kind or cognitive level, when set, is required of each."""
    objective_id: str
    marks: int = Field(ge=1, le=20)
    count: int = Field(default=1, ge=1, le=20)
    kind: QuestionKind | None = None
    cognitive_level: CognitiveLevel | None = None


class BlueprintSection(StrictModel):
    id: str = Field(pattern=IDENTIFIER)
    title: BilingualText
    slots: list[BlueprintSlot] = Field(min_length=1, max_length=20)


class Sitting(StrictModel):
    """A paper's sitting window, held in Malaysia time; times without an offset are rejected."""
    paper_code: str = Field(min_length=1, max_length=40)
    starts_at: AwareDatetime
    ends_at: AwareDatetime

    @field_validator("starts_at", "ends_at")
    @classmethod
    def malaysia_time(cls, value: datetime) -> datetime:
        return value.astimezone(MYT)

    @model_validator(mode="after")
    def ordered(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("A sitting must end after it starts")
        return self


class BlueprintContent(StrictModel):
    id: str = Field(pattern=IDENTIFIER)
    subject: str = Field(default="Mathematics", min_length=1, max_length=80)
    title: BilingualText
    sitting: Sitting
    sections: list[BlueprintSection] = Field(min_length=1, max_length=10)
    total_marks: int = Field(ge=1, le=500)
    max_shared_families: int = Field(default=0, ge=0, le=20)
    max_shared_instances: int = Field(default=0, ge=0, le=20)
    reserve_count: int = Field(default=2, ge=0, le=10)

    @model_validator(mode="after")
    def totals(self):
        ids = [section.id for section in self.sections]
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        if duplicates:
            raise ValueError(f"Duplicate section ID: {', '.join(duplicates)}")
        slots = [slot for _, slot in self.all_slots()]
        marks = sum(slot.marks * slot.count for slot in slots)
        if marks != self.total_marks:
            raise ValueError(f"Slots add up to {marks} marks; the blueprint states {self.total_marks}")
        questions = sum(slot.count for slot in slots)
        if questions > MAX_QUESTIONS:
            raise ValueError(f"A blueprint may hold at most {MAX_QUESTIONS} questions, found {questions}")
        return self

    def all_slots(self) -> list[tuple[str, BlueprintSlot]]:
        """Every slot with its section ID, in section order."""
        return [(section.id, slot) for section in self.sections for slot in section.slots]


class Blueprint(BlueprintContent):
    """One stored version of a scenario's blueprint."""
    # Stored and returned versions always carry every field.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)
    version: int = Field(default=1, ge=1)


class StandardRef(StrictModel):
    """A content standard of an official curriculum document, with its title as printed there."""
    curriculum: str = Field(min_length=1, max_length=120)
    code: str = Field(pattern=r"^\d{1,2}\.\d{1,2}$")
    title: str = Field(min_length=1, max_length=120)


class Objective(StrictModel):
    """A blueprint objective. The description and Malay keywords use curriculum vocabulary, so retrieval finds the standards that teach it."""
    id: str = Field(min_length=1, max_length=100)
    title: BilingualText
    description: BilingualText
    keywords_ms: list[str] = Field(min_length=1, max_length=12)
    standards: list[StandardRef] = Field(max_length=12)
    curriculum_ref: str = Field(min_length=1, max_length=120)


class StorageSite(StrictModel):
    id: str = Field(pattern=IDENTIFIER)
    name: str = Field(min_length=1, max_length=120)
    kind: Literal["vault", "reserve_store"]
    region: str = Field(min_length=1, max_length=80)


class Centre(StrictModel):
    id: str = Field(pattern=IDENTIFIER)
    name: str = Field(min_length=1, max_length=120)
    candidate_count: int = Field(ge=0, le=100_000)


class Batch(StrictModel):
    """Examination centres that receive the same paper variant."""
    id: str = Field(pattern=IDENTIFIER)
    name: str = Field(min_length=1, max_length=120)
    storage_site_id: str = Field(pattern=IDENTIFIER)
    centres: list[Centre] = Field(min_length=1, max_length=50)

    @property
    def candidate_count(self) -> int:
        return sum(centre.candidate_count for centre in self.centres)


class InstanceBase(StrictModel):
    id: str
    family_id: str
    family_version: int
    objective_id: str
    structure: str
    relation: str
    unknown: str
    values: dict[str, int]
    prompt: BilingualText
    stem: BilingualText
    math: dict[str, str] | None
    answer: str
    answer_unit: str | None
    marks: int
    cognitive_level: Literal["knowledge", "application", "reasoning"]
    operations: int  # operators and negations in the relation
    shown_values: int  # values the candidate is given
    working: list[WorkingStep] = Field(default_factory=list)
    fingerprint: str
    validation_passed: bool


class NumericInstance(InstanceBase):
    kind: Literal["numeric"] = "numeric"


class MultipleChoiceInstance(InstanceBase):
    kind: Literal["multiple_choice"] = "multiple_choice"
    options: list[str] = Field(min_length=4, max_length=4)  # values in printed order, A first
    key: Literal["A", "B", "C", "D"]


class RenderedCell(StrictModel):
    name: str  # the declared value this cell shows
    value: str


class RenderedRow(StrictModel):
    label: BilingualText
    cells: list[RenderedCell]


class RenderedTable(StrictModel):
    """The table or bar chart as the candidate sees it, with a text description for readers who cannot see the graphic."""
    display: Literal["table", "bar_chart"]
    label_header: BilingualText
    columns: list[BilingualText]
    rows: list[RenderedRow]
    description: BilingualText


class RenderedPart(StrictModel):
    letter: str
    prompt: BilingualText
    marks: int
    unknown: str
    relation: str
    answer: str
    answer_unit: str | None


class StructuredInstance(InstanceBase):
    kind: Literal["structured"] = "structured"
    table: RenderedTable | None
    parts: list[RenderedPart] = Field(min_length=2, max_length=4)


QuestionInstance = TypeAliasType("QuestionInstance", Annotated[NumericInstance | MultipleChoiceInstance | StructuredInstance, Field(discriminator="kind")])


class ExamForm(StrictModel):
    """One compiled paper variant and where its printed copies are held."""
    id: str
    batch_id: str | None
    is_reserve: bool
    storage_site_id: str
    instances: list[QuestionInstance]
    total_marks: int
    calibration_status: Literal["uncalibrated"] = "uncalibrated"


class CompileRequest(StrictModel):
    blueprint: Blueprint
    families: list[QuestionFamily] = Field(min_length=1, max_length=200)
    batches: list[Batch] = Field(min_length=1, max_length=100)
    storage_sites: list[StorageSite] = Field(min_length=1, max_length=40)
    reserve_storage_site_id: str
    reserve_count: int = Field(default=2, ge=0, le=10)
    mode: PaperMode = "isolated"
    seed: int = Field(default=42, ge=0, le=2147483647)
    excluded_family_ids: list[str] = Field(default_factory=list)
    excluded_instance_ids: list[str] = Field(default_factory=list)
    # CP-SAT deterministic time: a search stopped by this work limit gives the same papers on every run.
    deterministic_time_limit: float = Field(default=10, gt=0, le=60)
    # Optional second objective tier: within each objective, even out operations, values shown, multiple-choice count and cognitive levels across papers.
    # It never outweighs exposure and never relaxes a quota or overlap cap.
    structural_balance: bool = False

    @model_validator(mode="after")
    def consistent(self):
        if len({b.id for b in self.batches}) != len(self.batches):
            raise ValueError("Batch IDs must be unique")
        if len({(f.family_id, f.version) for f in self.families}) != len(self.families):
            raise ValueError("Family versions must be unique")
        sites = {site.id: site for site in self.storage_sites}
        if any(batch.storage_site_id not in sites for batch in self.batches):
            raise ValueError("Every batch must be stored at a known storage site")
        if self.reserve_storage_site_id not in sites:
            raise ValueError("Reserves must be stored at a known storage site")
        if any(batch.storage_site_id == self.reserve_storage_site_id for batch in self.batches):
            raise ValueError("Reserves must be stored separately from every primary paper")
        return self


class SolverSettings(StrictModel):
    """The CP-SAT settings used, and the exposure weight the objective gave each form ID."""
    deterministic_time_limit: float
    time_limit_seconds: float  # wall-clock safety net; the deterministic limit stops the search first
    workers: int
    random_seed: int
    family_share_weight: int
    instance_share_weight: int
    kind_balance_weight: int  # per question between the most and the fewest multiple-choice questions on a paper
    structural_balance: bool = False
    balance_scale: int = 0  # one unit of exposure costs this many balance units, so exposure always has priority
    balance_terms: int = 0  # structural-balance spreads in the objective, beyond the multiple-choice count per paper
    paper_weights: dict[str, int]


class QuestionProfile(StrictModel):
    instance_id: str
    objective_id: str
    kind: QuestionKind
    marks: int
    cognitive_level: Literal["knowledge", "application", "reasoning"]
    operations: int
    shown_values: int
    answer_digits: int


class PaperProfile(StrictModel):
    form_id: str
    total_marks: int
    marks_by_objective: dict[str, int]
    questions: list[QuestionProfile]


class FairnessFlag(StrictModel):
    check: Literal["marks", "kind", "cognitive_level", "operations", "shown_values", "answer_magnitude"]
    objective_id: str
    form_ids: list[str]
    detail: str


class FairnessTolerances(StrictModel):
    operations: int = 1
    shown_values: int = 1
    answer_digits: int = 1


class FairnessReport(StrictModel):
    """Structural comparison of papers per objective. Advisory: nothing here is calibrated or equated."""
    calibration_status: Literal["uncalibrated"] = "uncalibrated"
    tolerances: FairnessTolerances
    papers: list[PaperProfile]
    flags: list[FairnessFlag]


class Compilation(StrictModel):
    id: str
    mode: PaperMode
    blueprint: Blueprint
    batches: list[Batch]
    storage_sites: list[StorageSite]
    forms: list[ExamForm]
    seed: int
    solver_status: Literal["OPTIMAL", "FEASIBLE"]
    solver_seconds: float
    solver_deterministic_time: float
    solver_objective: int
    solver_best_bound: float = 0  # CP-SAT's proven lower bound on the objective; equal to solver_objective when optimal
    solver_balance_cost: int = 0  # the part of the objective spent on balance; the rest is exposure
    solver_settings: SolverSettings
    fairness: FairnessReport
    generator_version: str = "3.0"
    solver_version: str
