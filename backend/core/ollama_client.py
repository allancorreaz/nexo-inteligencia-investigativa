"""Cliente mínimo para o Ollama local, usando apenas a stdlib.

Fala com ``POST {NEXO_OLLAMA_BASE_URL}/api/chat`` sem streaming e devolve o
texto da resposta do modelo. Qualquer falha de rede, timeout ou resposta
inesperada vira :class:`OllamaUnavailable`, sem expor detalhes internos
(URL, exceção do socket, corpo da resposta) para quem chamou.
"""

import json
import urllib.error
import urllib.request

from django.conf import settings


class OllamaUnavailable(Exception):
    """O Ollama local não respondeu ou respondeu de forma inesperada."""


def chat_with_ollama(messages):
    """Envia ``messages`` (formato chat: role/content) e retorna o texto.

    Levanta :class:`OllamaUnavailable` em qualquer falha.
    """
    payload = json.dumps(
        {
            "model": settings.NEXO_OLLAMA_MODEL,
            "messages": messages,
            "stream": False,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{settings.NEXO_OLLAMA_BASE_URL}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(
            request, timeout=settings.NEXO_OLLAMA_TIMEOUT_SECONDS
        ) as response:
            body = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise OllamaUnavailable("Ollama indisponível.") from exc

    content = (body.get("message") or {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise OllamaUnavailable("Ollama retornou uma resposta vazia ou inesperada.")
    return content.strip()
