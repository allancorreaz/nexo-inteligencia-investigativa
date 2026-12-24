import gzip
import hashlib
import json

from django.core.files.storage import default_storage
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .evidence_storage import canonical_json_bytes
from .models import Evidence


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_evidence_archive(request, evidence_id):
    evidence = get_object_or_404(Evidence, pk=evidence_id)
    if not evidence.storage_key:
        return Response({"detail": "Esta evidência ainda não possui arquivo arquivado."}, status=404)

    if evidence.storage_key.startswith("source:"):
        return Response({"detail": "Payload bruto fora do banco (arquitetura econômica). "
                         "Recolete da fonte oficial e confira o SHA-256.",
                         "sha256": evidence.sha256, "source_url": evidence.source_url,
                         "external_id": evidence.external_id}, status=410)

    if evidence.storage_key.startswith("postgres-jsonb:"):
        metadata = evidence.metadata or {}
        payload = metadata.get("_archive_payload", metadata.get("record"))
        if payload is None:
            return Response({"detail": "O conteúdo canônico não está disponível no PostgreSQL."}, status=404)
        content = canonical_json_bytes(payload)
        digest = hashlib.sha256(content).hexdigest()
        if digest != evidence.sha256:
            return Response(
                {"detail": "Falha na verificação SHA-256: o conteúdo armazenado não corresponde à evidência."},
                status=409,
            )
        response = HttpResponse(content, content_type=evidence.mime_type or "application/json")
        response["Content-Disposition"] = f'attachment; filename="nexo-evidence-{evidence.sha256[:16]}.json"'
        response["X-Content-SHA256"] = evidence.sha256
        response["Cache-Control"] = "private, no-store"
        return response

    try:
        archived_file = default_storage.open(evidence.storage_key, "rb")
    except (FileNotFoundError, OSError):
        return Response({"detail": "O arquivo arquivado não está disponível no armazenamento."}, status=404)

    try:
        raw = archived_file.read()
        content = gzip.decompress(raw) if evidence.storage_key.endswith(".gz") else raw
        digest = hashlib.sha256(content).hexdigest()
        archived_file.seek(0)
    except (OSError, AttributeError):
        archived_file.close()
        return Response({"detail": "Não foi possível verificar a integridade do arquivo arquivado."}, status=503)

    if digest != evidence.sha256:
        archived_file.close()
        return Response(
            {"detail": "Falha na verificação SHA-256: o arquivo arquivado não corresponde à evidência."},
            status=409,
        )

    archived_file.close()
    response = HttpResponse(content, content_type=evidence.mime_type or "application/json")
    response["Content-Disposition"] = f'attachment; filename="nexo-evidence-{evidence.sha256[:16]}.json"'
    response["X-Content-SHA256"] = evidence.sha256
    response["Cache-Control"] = "private, no-store"
    return response
    response = FileResponse(
        archived_file,
        as_attachment=True,
        filename=f"nexo-evidence-{evidence.sha256[:16]}.json",
        content_type=evidence.mime_type or "application/octet-stream",
    )
    response["X-Content-SHA256"] = evidence.sha256
    response["Cache-Control"] = "private, no-store"
    return response
