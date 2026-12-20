import hashlib
import json

from engine.models import ImportedEvidence


def canonical(data):
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def digest(data):
    return hashlib.sha256(canonical(data).encode()).hexdigest()


def material(evidence: ImportedEvidence):
    body = evidence.model_dump(
        mode="json", exclude={"import_version", "revisions", "export_method"}
    )
    # History and delivery order do not affect current decision identity.
    for name in ("records", "views"):
        body[name].sort(key=canonical)
    for refs in body["summary"]["provenance"].values():
        refs.sort(key=canonical)
    for name in ("associations", "prescribed", "references"):
        body["context"][name].sort(key=canonical)
    # Supplementary note is transport metadata and never enters reasoning.
    body["context"].pop("note")
    return body


def evidence_digest(evidence):
    return digest(material(evidence))


def import_digest(evidence):
    history = sorted(
        [r.model_dump(mode="json", exclude={"delivery"}) for r in evidence.revisions], key=canonical
    )
    return digest(
        {
            "material": material(evidence),
            "history": history,
            "import_version": evidence.import_version,
        }
    )
