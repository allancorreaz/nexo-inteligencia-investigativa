"""Freio automático de cota/tamanho do banco.

Coleta pesada não deve estourar plano gratuito de novo: antes de coletar,
``assert_budget()`` mede o banco e bloqueia acima de NEXO_DB_STOP_PERCENT
do orçamento (NEXO_DB_BUDGET_MB). Aviso acima de NEXO_DB_WARN_PERCENT.
"""
import os

from django.conf import settings
from django.db import connection


class QuotaExceeded(RuntimeError):
    pass


def database_size_bytes():
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_database_size(current_database())")
            return int(cursor.fetchone()[0])
    name = connection.settings_dict.get("NAME")
    try:
        return os.path.getsize(name)
    except (OSError, TypeError):
        return 0


def quota_status(size_bytes=None):
    size = database_size_bytes() if size_bytes is None else size_bytes
    budget = float(getattr(settings, "NEXO_DB_BUDGET_MB", 450)) * 1024 * 1024
    percent = (size / budget * 100) if budget else 0
    warn = float(getattr(settings, "NEXO_DB_WARN_PERCENT", 70))
    stop = float(getattr(settings, "NEXO_DB_STOP_PERCENT", 85))
    level = "stop" if percent >= stop else "warn" if percent >= warn else "ok"
    return {"size_bytes": size, "size_mb": round(size / 1048576, 2),
            "budget_mb": budget / 1048576, "percent": round(percent, 2),
            "warn_percent": warn, "stop_percent": stop, "level": level}


def assert_budget(allow_over=False, size_bytes=None):
    status = quota_status(size_bytes=size_bytes)
    if status["level"] == "stop" and not allow_over:
        raise QuotaExceeded(
            f"Banco em {status['size_mb']}MB ({status['percent']}% do orçamento "
            f"{status['budget_mb']}MB). Coleta bloqueada pelo freio de cota; "
            "limpe payloads (limpar_payloads_evidencias) ou aumente o orçamento.")
    return status


def source_limit(requested=None):
    cap = int(getattr(settings, "NEXO_SOURCE_RECORD_LIMIT", 5000))
    return cap if requested is None else max(0, min(int(requested), cap))
