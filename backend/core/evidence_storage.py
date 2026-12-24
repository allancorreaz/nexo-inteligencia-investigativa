"""Armazenamento econômico de evidências.

Banco guarda apenas entidade normalizada, SHA-256, URL/fonte, tamanho e
metadados pequenos. Payload bruto NÃO fica no Postgres por padrão (causa do
estouro Neon ~887MiB/350k evidências: metadata.record + _archive_payload
duplicavam o JSON).

Modos (NEXO_EVIDENCE_PAYLOAD_MODE): metadata_only (padrão, reproduzível da
fonte oficial pela URL+hash) | external (gzip fora do banco) | postgres
(legado caro, só explícito).
"""
import gzip
import hashlib
import json

from django.conf import settings
from django.core.files.base import ContentFile

RAW_KEYS = ("record", "_archive_payload", "raw", "payload")


def canonical_json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


SUMMARY_KEYS = ("numeroControlePNCP", "nomeRazaoSocialFornecedor", "niFornecedor",
                "tipoPessoa", "valorGlobal", "valorInicial", "ano", "numAno",
                "objetoContrato", "dataPublicacaoPncp", "nome", "uf", "partido")


def extract_summary(record):
    """Resumo normalizado pequeno p/ análises, sem payload bruto."""
    if not isinstance(record, dict):
        return {}
    summary = {k: v for k, v in record.items()
               if not isinstance(v, (dict, list)) and len(str(v)) <= 200
               and "cpf" not in k.lower() and "nascimento" not in k.lower()}
    for nested, value in record.items():
        if isinstance(value, dict):
            summary[nested] = {k: v for k, v in value.items()
                               if not isinstance(v, (dict, list)) and len(str(v)) <= 200
                               and "cpf" not in k.lower()}
    return summary


def strip_raw_payload(metadata):
    metadata = dict(metadata or {})
    removed = 0
    for key in RAW_KEYS:
        if key in metadata:
            removed += len(canonical_json_bytes(metadata.pop(key)))
    return metadata, removed


def archive_evidence_payload(evidence, payload, storage=None, extension="json"):
    content = payload if isinstance(payload, bytes) else canonical_json_bytes(payload)
    digest = hashlib.sha256(content).hexdigest()
    if digest != evidence.sha256:
        raise ValueError("O conteúdo não corresponde ao SHA-256 registrado na evidência.")
    mode = getattr(settings, "NEXO_EVIDENCE_PAYLOAD_MODE", "metadata_only")

    if storage is not None or mode == "external":
        if storage is None:
            from django.core.files.storage import default_storage
            storage = default_storage
        compressed = gzip.compress(content, compresslevel=9)
        key = f"evidence/{evidence.source_id}/{digest[:2]}/{digest}.json.gz"
        if not storage.exists(key):
            key = storage.save(key, ContentFile(compressed))
        metadata, _ = strip_raw_payload(evidence.metadata)
        metadata.setdefault("summary", extract_summary((evidence.metadata or {}).get("record")))
        metadata["_archive"] = {"backend": "external-gzip", "sha256": digest,
                                "byte_size": len(content),
                                "compressed_byte_size": len(compressed),
                                "mime_type": "application/json",
                                "content_encoding": "gzip"}
        evidence.metadata, evidence.storage_key = metadata, key
        evidence.byte_size, evidence.mime_type = len(content), "application/json"
        evidence.save(update_fields=["metadata", "storage_key", "byte_size", "mime_type"])
        return key

    if mode == "postgres":
        metadata, _ = strip_raw_payload(evidence.metadata)
        metadata["_archive_payload"] = json.loads(content.decode("utf-8"))
        metadata["_archive"] = {"backend": "postgres-jsonb", "sha256": digest,
                                "byte_size": len(content), "mime_type": "application/json"}
        evidence.metadata = metadata
        evidence.storage_key = f"postgres-jsonb:{digest}"
        evidence.byte_size, evidence.mime_type = len(content), "application/json"
        evidence.save(update_fields=["metadata", "storage_key", "byte_size", "mime_type"])
        return evidence.storage_key

    metadata, _ = strip_raw_payload(evidence.metadata)
    metadata.setdefault("summary", extract_summary((evidence.metadata or {}).get("record")))
    metadata["_archive"] = {"backend": "source-reproducible", "sha256": digest,
                            "byte_size": len(content), "mime_type": "application/json",
                            "source_url": evidence.source_url,
                            "external_id": evidence.external_id,
                            "recovery": "recoletar da fonte oficial e conferir SHA-256"}
    evidence.metadata = metadata
    evidence.storage_key = f"source:{digest}"
    evidence.byte_size, evidence.mime_type = len(content), "application/json"
    evidence.save(update_fields=["metadata", "storage_key", "byte_size", "mime_type"])
    return evidence.storage_key
