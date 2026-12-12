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
    """Persist canonical evidence in PostgreSQL metadata by default.

    Production hosts such as Render's free web service have ephemeral filesystems.
    Evidence.metadata is stored in PostgreSQL, so keeping the canonical payload
    there makes the archive durable and independently verifiable. An explicitly
    supplied storage backend remains supported for tests and optional object stores.
    """
    content = payload if isinstance(payload, bytes) else canonical_json_bytes(payload)
    digest = hashlib.sha256(content).hexdigest()
    if digest != evidence.sha256:
        raise ValueError(
            "O conteúdo do arquivo não corresponde ao SHA-256 registrado na evidência."
        )

    if storage is None:
        try:
            archived_payload = json.loads(content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("O arquivo de evidência precisa ser JSON UTF-8 canônico.") from exc
        metadata = dict(evidence.metadata or {})
        if metadata.get("record") != archived_payload:
            metadata["_archive_payload"] = archived_payload
        metadata["_archive"] = {
            "backend": "postgres-jsonb",
            "sha256": digest,
            "byte_size": len(content),
            "mime_type": "application/json",
        }
        evidence.metadata = metadata
        evidence.storage_key = f"postgres-jsonb:{digest}"
        evidence.byte_size = len(content)
        evidence.mime_type = "application/json"
        evidence.save(update_fields=["metadata", "storage_key", "byte_size", "mime_type"])
        return evidence.storage_key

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
