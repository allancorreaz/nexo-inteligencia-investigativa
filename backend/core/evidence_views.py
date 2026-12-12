import hashlib

from django.core.files.storage import default_storage
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Evidence


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_evidence_archive(request, evidence_id):
    evidence = get_object_or_404(Evidence, pk=evidence_id)
    if not evidence.storage_key:
        return Response({"detail": "Esta evidência ainda não possui arquivo arquivado."}, status=404)

    try:
        archived_file = default_storage.open(evidence.storage_key, "rb")
    except (FileNotFoundError, OSError):
        return Response({"detail": "O arquivo arquivado não está disponível no armazenamento."}, status=404)

    try:
        digest = hashlib.file_digest(archived_file, "sha256").hexdigest()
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

    response = FileResponse(
        archived_file,
        as_attachment=True,
        filename=f"nexo-evidence-{evidence.sha256[:16]}.json",
        content_type=evidence.mime_type or "application/octet-stream",
    )
    response["X-Content-SHA256"] = evidence.sha256
    response["Cache-Control"] = "private, no-store"
    return response
