from antibocor.compiler.fixtures import OBJECTIVES, demo_families
from antibocor.studio.local import author
from antibocor.studio.patterns import BY_ID
from antibocor.studio.pipeline import GuidedIntent, GuidedWording, wording_problem
from antibocor.studio.sources import DEFAULT_SOURCE
from tests.test_studio import GOOD, drain, fake_model, retrieved

INTENT = {"pattern": "variation_price", "item_ms": "helaian", "item_en": "sheet", "setting_ms": "", "setting_en": "", "reason": "Find a unit price."}
WORDING = {"context_ms": "Sebuah kedai menjual helaian kertas.", "context_en": "A shop sells sheets of paper."}


def test_guided_draft_keeps_model_intent_wording_and_review_flag(clean, monkeypatch):
    sent = fake_model(monkeypatch, iter([INTENT, WORDING]))
    brief = "Find the unit printing cost from the price of sheets."
    events = drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3, brief=brief))
    draft = events[-1]["draft"]
    assert draft.status == "validated" and draft.brief == brief
    assert [attempt.kind for attempt in draft.attempts] == ["intent", "wording"]
    assert draft.attempts[0].proposal == INTENT and draft.attempts[1].proposal == WORDING
    family = draft.current.family
    assert family.unknown == "k" and family.relation == "r = k*p"
    assert draft.current.validation.valid > 0
    assert "{p}" in family.stem.en and "{r}" in family.stem.en
    assert "price per sheet" in family.target.label.en
    assert draft.current.notes[0].startswith("Guided structure (variation_price)")
    assert [a.provenance for a in draft.attempts] == ["server_observed"] * 2 and draft.attempts[1].output
    assert any(flag.name == "guided_interpretation" for flag in draft.current.validation.flags)
    assert brief in sent[0][0][-1].parts[0].content and brief in sent[1][0][-1].parts[0].content
    assert [e["name"] for e in events if e.get("status") == "started"] == ["retrieve_sources", "interpret_intent", "validate_intent", "draft_wording_1", "validate_wording_1"]


def test_guided_mode_rejects_unsupported_or_mismatched_intent(clean, monkeypatch):
    sent = fake_model(monkeypatch, iter([{**INTENT, "pattern": "unsupported", "item_ms": "", "item_en": "", "reason": "The brief asks for a different target."}]))
    events = drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3, brief="Find the cost for another quantity."))
    draft = events[-1]["draft"]
    assert draft.status == "failed" and draft.current.family is None and len(sent) == 1
    assert draft.attempts[0].proposal["pattern"] == "unsupported"
    assert "supports only these structures" in draft.current.validation.checks[0].detail and "variation_inverse" in draft.current.validation.checks[0].detail
    assert next(e for e in events if e.get("name") == "validate_intent" and e["status"] == "finished")["failed_checks"] == ["unsupported_intent"]


def test_guided_wording_is_retried_without_weakening_checks(clean, monkeypatch):
    bad = {"context_ms": "Jumlah helaian ialah {p}.", "context_en": "The number of sheets is {p}."}
    sent = fake_model(monkeypatch, iter([INTENT, bad, WORDING]))
    events = drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))
    draft = events[-1]["draft"]
    assert draft.status == "validated" and len(sent) == 3
    assert draft.attempts[1].errors and not draft.attempts[2].errors
    assert "Correct these failures" in sent[2][0][-1].parts[0].content


def test_copied_prompt_json_is_rejected_before_rendering_and_retried(clean, monkeypatch):
    copied = {"context_ms": 'Diberi {p} item dan RM{r}. Item: {"ms": "buku", "en": "book"}.',
              "context_en": 'Given {p} items and RM{r}. Item: {"ms": "buku", "en": "book"}.'}
    sent = fake_model(monkeypatch, iter([INTENT, copied, WORDING]))
    events = drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))
    draft = events[-1]["draft"]
    assert draft.status == "validated" and draft.attempts[1].errors == ["Write only a setting sentence, with no numbers, placeholders, braces or questions."]
    assert "no numbers, placeholders, braces or questions" in sent[2][0][-1].parts[0].content
    assert 'Items: {' not in sent[1][0][-1].parts[0].content


def test_copied_instruction_is_never_accepted_and_a_labelled_template_is_offered(clean, monkeypatch):
    copied = {"context_ms": "Diberi {p} helaian dan RM{r}; minta harga setiap helaian.",
              "context_en": "Given {p} sheets and RM{r}; ask for the price per sheet."}
    fake_model(monkeypatch, iter([INTENT, copied, copied]))
    events = drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))
    draft = events[-1]["draft"]
    assert [a.errors[0] for a in draft.attempts[1:]] == ["Write only a setting sentence, with no numbers, placeholders, braces or questions."] * 2
    assert draft.status == "validated" and "Diberi" not in draft.current.family.stem.ms
    assert any(f.name == "deterministic_wording" for f in draft.current.validation.flags)
    assert "template written by code, not by the model" in draft.current.notes[-1]
    assert draft.attempts[-1].proposal == copied


def test_setting_rejects_number_words_and_questions():
    intent = GuidedIntent.model_validate({**INTENT, "item_ms": "buku", "item_en": "book"})
    for text in ("A shop sells two books.", "How many books are sold?", "The price of books varies."):
        assert wording_problem(BY_ID["variation_price"], intent, GuidedWording(context_ms="Sebuah kedai menjual buku.", context_en=text))


def test_setting_rejects_singular_unknown_item_and_retries(clean, monkeypatch):
    intent = {**INTENT, "pattern": "linear_count", "item_ms": "tiket", "item_en": "ticket", "reason": "Find the count."}
    bad = {"context_ms": "Pelancong membeli tiket untuk acara.", "context_en": "A tourist buys a ticket for an event."}
    good = {"context_ms": "Pelancong membeli tiket untuk acara.", "context_en": "Tourists buy tickets for an event."}
    sent = fake_model(monkeypatch, iter([intent, bad, good]))
    events = drain(author(OBJECTIVES[0], DEFAULT_SOURCE, demo_families(), family_id="ai.linear.001", marks=3))
    draft = events[-1]["draft"]
    assert draft.status == "validated" and draft.current.validation.valid > 0
    assert "exactly one item" in draft.attempts[1].errors[0]
    assert "exactly one item" in sent[2][0][-1].parts[0].content
    assert draft.attempts[2].proposal == good


def test_guided_unparseable_intent_is_a_failed_record_not_a_family(clean, monkeypatch):
    fake_model(monkeypatch, iter([{"unexpected": "not an intent"}] * 2))
    events = drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))
    draft = events[-1]["draft"]
    assert draft.status == "failed" and draft.current.family is None
    assert draft.attempts[0].proposal is None and draft.attempts[0].errors
    assert next(e for e in events if e.get("name") == "validate_intent" and e["status"] == "finished")["failed_checks"] == ["schema"]


def test_guided_rejects_a_list_of_item_names_without_guessing(clean, monkeypatch):
    sent = fake_model(monkeypatch, iter([{**INTENT, "item_ms": "buku, tiket", "item_en": "book, ticket"}] * 2))
    events = drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))
    draft = events[-1]["draft"]
    assert draft.status == "failed" and draft.current.family is None
    assert "invalid item name" in draft.current.validation.checks[0].detail
    assert next(e for e in events if e.get("name") == "validate_intent" and e["status"] == "finished")["failed_checks"] == ["invalid_item"]
    assert "not a list of words or options" in sent[0][0][-1].parts[0].content


def test_guided_rejects_quantity_phrases_as_items(clean, monkeypatch):
    fake_model(monkeypatch, iter([{**INTENT, "item_ms": "jumlah tiket", "item_en": "number of tickets"}] * 2))
    events = drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))
    draft = events[-1]["draft"]
    assert draft.status == "failed" and draft.current.family is None
    assert "not its quantity or price" in draft.attempts[0].errors[-1]
    assert next(e for e in events if e.get("name") == "validate_intent" and e["status"] == "finished")["failed_checks"] == ["invalid_item"]


def test_guided_retries_invalid_intent_and_preserves_both_attempts(clean, monkeypatch):
    sent = fake_model(monkeypatch, iter([{**INTENT, "item_en": "number of tickets"}, INTENT, WORDING]))
    events = drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))
    draft = events[-1]["draft"]
    assert draft.status == "validated"
    assert [attempt.kind for attempt in draft.attempts] == ["intent", "intent", "wording"]
    assert [attempt.attempt for attempt in draft.attempts] == [1, 2, 3]
    assert "not its quantity or price" in sent[1][0][-1].parts[0].content
    assert next(e for e in events if e.get("name") == "validate_intent_retry" and e["status"] == "finished")["failed_checks"] == []


def test_guided_linear_builds_count_from_given_price_fee_and_total(clean, monkeypatch):
    intent = {**INTENT, "pattern": "linear_count", "item_ms": "tiket", "item_en": "ticket", "reason": "Find the ticket count."}
    wording = {"context_ms": "Sebuah dewan menjual tiket untuk acara.", "context_en": "A venue sells tickets for an event."}
    fake_model(monkeypatch, iter([intent, wording]))
    events = drain(author(OBJECTIVES[0], DEFAULT_SOURCE, demo_families(), family_id="ai.linear.001", marks=3))
    draft = events[-1]["draft"]
    assert draft.status == "validated", [(c.name, c.detail) for c in draft.current.validation.checks if not c.passed]
    assert draft.current.family.unknown == "n" and draft.current.family.relation == "r = p*n + f"
    assert draft.current.validation.valid > 0
    assert all(p in draft.current.family.stem.en for p in ("{p}", "{f}", "{r}"))
