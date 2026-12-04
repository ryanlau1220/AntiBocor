"""The print distribution package of one compilation: papers, separately packed marking schemes, validation reports and a batch manifest."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import json
import zipfile

from antibocor.compiler.reports import ValidationReport
from antibocor.domain.models import Compilation

# A fixed timestamp on every entry, so the same compilation always packs to the same bytes.
ENTRY_TIME = (1980, 1, 1, 0, 0, 0)

README = """AntiBocor print distribution package

This is a synthetic demonstration. It is not an official SPM paper.

papers/              one question paper PDF per form
marking-schemes/     the marking scheme PDF of each form
validation-reports/  the validation report of each form, as JSON
manifest.json        the compilation, which form each batch and its centres receive, the reserves, and every file's SHA-256

Marking schemes are confidential. They are packed in their own folder, apart
from the papers, so they can be handled and distributed separately.

The SHA-256 values only detect accidental corruption of a file. They are
not production security: there are no signatures, no access control and
no tamper evidence.
"""


def paper_path(form_id: str) -> str:
    return f"papers/{form_id}-paper.pdf"


def scheme_path(form_id: str) -> str:
    return f"marking-schemes/{form_id}-marking-scheme.pdf"


def report_path(form_id: str) -> str:
    return f"validation-reports/{form_id}-validation-report.json"


def distribution_package(compilation: Compilation, files: dict[tuple[str, str], tuple[str, bytes]], reports: dict[str, ValidationReport]) -> bytes:
    """Zip the compilation's PDFs (``files`` maps (form ID, kind) to SHA-256 and bytes) and reports (by form ID) with a README and manifest."""
    forms = compilation.forms
    sites = {site.id: {"id": site.id, "name": site.name} for site in compilation.storage_sites}
    report_bytes = {form.id: json.dumps(reports[form.id].model_dump(mode="json"), indent=2, ensure_ascii=False).encode() for form in forms}
    entries: list[tuple[str, str, str, bytes]] = []  # path, kind, form ID, bytes
    entries += [(paper_path(form.id), "paper", form.id, files[(form.id, "paper")][1]) for form in forms]
    entries += [(scheme_path(form.id), "marking-scheme", form.id, files[(form.id, "marking-scheme")][1]) for form in forms]
    entries += [(report_path(form.id), "validation-report", form.id, report_bytes[form.id]) for form in forms]
    digests = {(form.id, kind): files[(form.id, kind)][0] for form in forms for kind in ("paper", "marking-scheme")}

    blueprint = compilation.blueprint
    by_batch = {form.batch_id: form for form in forms if not form.is_reserve}
    manifest = {
        "compilation_id": compilation.id,
        "mode": compilation.mode,
        "seed": compilation.seed,
        "solver_status": compilation.solver_status,
        "blueprint": {"id": blueprint.id, "version": blueprint.version, "subject": blueprint.subject, "title": blueprint.title.model_dump(mode="json"),
                      "paper_code": blueprint.sitting.paper_code, "sitting": {"starts_at": blueprint.sitting.starts_at.isoformat(),
                                                                             "ends_at": blueprint.sitting.ends_at.isoformat()},
                      "total_marks": blueprint.total_marks},
        "batches": [{"batch_id": batch.id, "name": batch.name, "storage_site": sites[batch.storage_site_id],
                     "centres": [{"id": c.id, "name": c.name, "candidate_count": c.candidate_count} for c in batch.centres],
                     "candidate_count": batch.candidate_count, "form_id": by_batch[batch.id].id,
                     "paper": paper_path(by_batch[batch.id].id), "marking_scheme": scheme_path(by_batch[batch.id].id)}
                    for batch in compilation.batches],
        "reserves": [{"form_id": form.id, "storage_site": sites[form.storage_site_id], "paper": paper_path(form.id), "marking_scheme": scheme_path(form.id)}
                     for form in forms if form.is_reserve],
        "files": [{"path": path, "kind": kind, "form_id": form_id, "sha256": digests.get((form_id, kind)) or sha256(data).hexdigest(), "bytes": len(data)}
                  for path, kind, form_id, data in entries],
    }

    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, data in [("README.txt", README.encode()), ("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False).encode()),
                           *((path, data) for path, _, _, data in entries)]:
            info = zipfile.ZipInfo(path, date_time=ENTRY_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16  # rw-r--r-- when extracted
            archive.writestr(info, data)
    return buffer.getvalue()
