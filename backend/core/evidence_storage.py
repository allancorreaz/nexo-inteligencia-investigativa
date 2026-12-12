import hashlib
import json

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage


def canonical_json_bytes(value):
    """Serialize a selected public record deterministically for integrity checks."""
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")


def archive_evidence_payload(evidence, payload, storage=None, extension="json"):
    """Persist the exact canonical bytes represented by Evidence.sha256.

    This is an archive of the collector's normalized record, not a claim that the
    original HTTP response bytes or upstream document were preserved.
    """
    storage = storage or default_storage
    content = payload if isinstance(payload, bytes) else canonical_json_bytes(payload)
    digest = hashlib.sha256(content).hexdigest()
    if digest != evidence.sha256:
        raise ValueError(
            "O conteúdo do arquivo não corresponde ao SHA-256 registrado na evidência."
        )

    extension = str(extension or "bin").lower().lstrip(".")
    key = f"evidence/{evidence.source_id}/{digest[:2]}/{digest}.{extension}"
    if storage.exists(key):
        saved_key = key
    else:
        saved_key = storage.save(key, ContentFile(content))

    updates = []
    if evidence.storage_key != saved_key:
        evidence.storage_key = saved_key
        updates.append("storage_key")
    if evidence.byte_size != len(content):
        evidence.byte_size = len(content)
        updates.append("byte_size")
    if not evidence.mime_type:
        evidence.mime_type = "application/json" if extension == "json" else "application/octet-stream"
        updates.append("mime_type")
    if updates:
        evidence.save(update_fields=updates)
    return saved_key
