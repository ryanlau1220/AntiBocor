"""Read-only A2UI 1.0 review surfaces composed by code from a draft's current revision.

The surface layout depends on the revision (its wording, parameters, derived
values, samples and checks), but no model output chooses components. Messages
are validated against the vendored official schema and a narrower local
contract, then sent as an AG-UI ACTIVITY_SNAPSHOT of type ``a2ui-surface``,
the event the AG-UI A2UI middleware emits.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from uuid import uuid4

from ag_ui.core import ActivitySnapshotEvent
from jsonschema import Draft202012Validator, ValidationError
from referencing import Registry, Resource

from antibocor.compiler.service import answer_text
from antibocor.domain.models import MultipleChoiceFamily
from antibocor.studio.drafts import Draft, origin_label
from antibocor.studio.gates import CHECK_LABELS

CATALOG = "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"
_BASE = "https://a2ui.org/specification/v1_0/"
_DIR = Path(__file__).with_name("a2ui_schemas")
_SCHEMAS = {name: json.loads((_DIR / f"{name}.json").read_text()) for name in ("agent_to_renderer", "common_types", "catalog")}
_registry = Registry()
for uri, name in [(_BASE + "agent_to_renderer.json", "agent_to_renderer"), (_BASE + "common_types.json", "common_types"), (_BASE + "catalog.json", "catalog"),
                  (CATALOG, "catalog"), (_BASE + "catalogs/basic/common_types.json", "common_types"), (_BASE + "catalogs/basic/catalog.json", "catalog")]:
    _registry = _registry.with_resource(uri, Resource.from_contents(_SCHEMAS[name]))
_validator = Draft202012Validator(_SCHEMAS["agent_to_renderer"], registry=_registry)
_ID = re.compile(r"[a-z][a-z0-9_]{0,39}")
_FIELDS = {"Column": {"id", "component", "children", "weight"}, "Row": {"id", "component", "children"}, "Card": {"id", "component", "child"},
           "Text": {"id", "component", "text", "variant", "weight"}, "Divider": {"id", "component"}}
MAX_COMPONENTS = 100


def _plain(value: object, limit: int = 400, markdown: bool = True) -> str:
    text = " ".join(str(value).split())[:limit]
    if markdown:
        # Basic catalog body Text is Markdown; escape markup so wording cannot add links or HTML.
        text = re.sub(r"([\\`*_{}\[\]()<>#+.!|~-])", r"\\\1", text)
    return text or "—"


def validate_messages(messages: list[dict]) -> None:
    """Official envelopes plus a read-only, bounded, single-rooted component tree."""
    if not isinstance(messages, list) or len(messages) != 2:
        raise ValueError("Expected a surface and one component update")
    for message in messages:
        try:
            _validator.validate(message)
        except ValidationError as exc:
            raise ValueError("Message does not satisfy the A2UI 1.0 schema") from exc
    create, update = messages
    if set(create) != {"version", "createSurface"} or create["createSurface"].get("catalogId") != CATALOG or set(create["createSurface"]) != {"surfaceId", "catalogId"}:
        raise ValueError("Invalid surface")
    surface = create["createSurface"]["surfaceId"]
    if not re.fullmatch(r"review_[a-f0-9]{16}", surface):
        raise ValueError("Invalid surface ID")
    if set(update) != {"version", "updateComponents"} or set(update["updateComponents"]) != {"surfaceId", "components"} or update["updateComponents"]["surfaceId"] != surface:
        raise ValueError("Invalid component update")
    components = update["updateComponents"]["components"]
    if not isinstance(components, list) or not 2 <= len(components) <= MAX_COMPONENTS:
        raise ValueError("Invalid component count")
    by_id = {}
    for component in components:
        kind = component.get("component") if isinstance(component, dict) else None
        if kind not in _FIELDS or not set(component) <= _FIELDS[kind] or not _ID.fullmatch(str(component.get("id"))) or component["id"] in by_id:
            raise ValueError("Unsupported, malformed or duplicate component")
        if kind == "Text" and (not isinstance(component.get("text"), str) or not 1 <= len(component["text"]) <= 1500 or component.get("variant", "body") not in {"body", "caption"}):
            raise ValueError("Invalid text")
        if "weight" in component and (type(component["weight"]) is not int or not 1 <= component["weight"] <= 4):
            raise ValueError("Weights must be whole numbers from 1 to 4")
        by_id[component["id"]] = component
    if by_id.get("root", {}).get("component") != "Column":
        raise ValueError("The root must be a Column")
    seen = {"root"}
    stack = ["root"]
    while stack:
        component = by_id[stack.pop()]
        children = component.get("children", [component["child"]] if "child" in component else [])
        if not isinstance(children, list):
            raise ValueError("Children must be fixed ID lists")
        for child in children:
            if child not in by_id or child in seen:
                raise ValueError("The component graph must be a tree")
            seen.add(child)
            stack.append(child)
    if seen != set(by_id):
        raise ValueError("Every component must belong to the tree")


class _Surface:
    def __init__(self):
        self.components: list[dict] = []

    def text(self, cid: str, value: object, caption: bool = False, weight: int | None = None, limit: int = 400) -> str:
        # The basic catalog renders captions as plain text, not Markdown, so escapes would show.
        component = {"id": cid, "component": "Text", "text": _plain(value, limit, markdown=not caption)}
        if caption:
            component["variant"] = "caption"
        if weight:
            component["weight"] = weight
        self.components.append(component)
        return cid

    def group(self, cid: str, kind: str, children: list[str], weight: int | None = None) -> str:
        component = {"id": cid, "component": kind, "children": children}
        if weight:
            component["weight"] = weight
        self.components.append(component)
        return cid

    def card(self, cid: str, heading: str, children: list[str]) -> str:
        column = self.group(f"{cid}_body", "Column", [self.text(f"{cid}_head", heading, caption=True), *children])
        self.components.append({"id": cid, "component": "Card", "child": column})
        return cid


def review_messages(draft: Draft) -> list[dict]:
    """Compose a review surface for the draft's current revision, whatever its status."""
    s = _Surface()
    surface = "review_" + uuid4().hex[:16]
    revision = draft.current
    family, validation = revision.family, revision.validation
    source = []
    for i, c in enumerate(draft.retrieved[:3]):
        page = f" · p. {c.page}" if c.page is not None else ""
        detail = f"lexical {c.lexical:.2f}, semantic {c.semantic:.2f}" if c.semantic is not None else "lexical only"
        source.append(s.text(f"src_{i}_ref", f"{c.code or c.chunk_id}{page} · match {c.score:.2f} ({detail})", caption=True))
        source.append(s.text(f"src_{i}", c.excerpt))
    source.append(s.text("src_attribution", f"{draft.source.title} — {draft.source.attribution}", caption=True))
    if draft.source.synthetic:
        source.append(s.text("src_synthetic", "Synthetic curriculum, not an official document", caption=True))
    cards = [s.card("source", "Source", source)]
    label = origin_label(draft)
    if label:
        cards.insert(0, s.card("origin", label, []))
    if family:
        languages = [s.group(f"wording_{lang}", "Column", [s.text(f"wording_{lang}_head", label, caption=True), s.text(f"wording_{lang}_stem", getattr(family.stem, lang), limit=600)], weight=1)
                     for lang, label in (("ms", "Bahasa Melayu"), ("en", "English"))]
        cards.append(s.card("wording", "Wording", [s.group("wording_row", "Row", languages)]))
        cards.append(s.card("quantities", f"Quantities · target {family.target.name}", [
            s.text(f"quantity_{i}", f"{q.name} · {q.role}" + (f" · {q.unit}" if q.unit else "") + f" · {q.label.ms} / {q.label.en}")
            for i, q in enumerate(family.quantities)
        ]))
        cards.append(s.card("structure", "Structure", [
            s.text("relation", f"Relation {family.relation} · unknown {family.unknown}"),
            *[s.text(f"param_{i}", f"{p.name} from {p.min} to {p.max}" + (f" in steps of {p.step}" if p.step != 1 else "")) for i, p in enumerate(family.parameters)],
            *[s.text(f"derived_{i}", f"{d.name} = {d.expression}") for i, d in enumerate(family.derived)],
        ]))
        if isinstance(family, MultipleChoiceFamily):
            cards.append(s.card("distractors", "Distractors", [
                s.text(f"distractor_{i}", f"{d.expression} — {d.rationale.ms} / {d.rationale.en}") for i, d in enumerate(family.distractors)
            ]))
        if family.steps:
            cards.append(s.card("working", "Marking steps", [
                s.text(f"step_{i}", f"{step.label.ms} / {step.label.en}: {step.expression} ({step.marks})") for i, step in enumerate(family.steps)
            ]))
        rows = [s.group(f"sample_{i}", "Row", [s.text(f"sample_{i}_ms", item.stem.ms, weight=1, limit=600), s.text(f"sample_{i}_en", item.stem.en, weight=1, limit=600),
                                               s.text(f"sample_{i}_answer", f"Answer {answer_text(item)}", caption=True)])
                for i, item in enumerate(validation.samples)]
        answers = f"{validation.distinct_answers} answer{'' if validation.distinct_answers == 1 else 's'}"
        cards.append(s.card("samples", f"{validation.valid} of {validation.checked} combinations valid · {answers}", rows or [s.text("sample_none", "No valid sample")]))
    checks = [s.text(f"check_{i}", f"{'Passed' if c.passed else 'Failed'} · {CHECK_LABELS[c.name]}: {c.detail}") for i, c in enumerate(validation.checks)]
    cards.append(s.card("checks", f"Version {revision.version} · {'passes every check' if validation.passed else 'fails a check'}", checks))
    if validation.flags:
        cards.append(s.card("flags", "Needs examiner review", [s.text(f"flag_{i}", f.detail) for i, f in enumerate(validation.flags)]))
    s.group("root", "Column", cards)
    result = [{"version": "1.0", "createSurface": {"surfaceId": surface, "catalogId": CATALOG}},
              {"version": "1.0", "updateComponents": {"surfaceId": surface, "components": s.components}}]
    validate_messages(result)
    return result


def review_event(draft: Draft) -> ActivitySnapshotEvent:
    messages = review_messages(draft)
    return ActivitySnapshotEvent(message_id=messages[0]["createSurface"]["surfaceId"], activity_type="a2ui-surface", content={"a2ui_operations": messages}, replace=True)
