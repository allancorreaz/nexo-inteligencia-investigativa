"""Padrão único de ativação de fonte após coleta.

Toda coleta concluída com sucesso marca a fonte como ativa e atualiza
``last_success_at`` — inclusive sucesso vazio (a fonte respondeu e o
conector funcionou; ex.: PNCP sem contratos no período). Falha de
coleta nunca ativa nem desativa a fonte.
"""

from django.utils import timezone

from core.models import Source


def mark_source_success(source, records_seen=None):
    source.status = Source.Status.ACTIVE
    source.last_success_at = timezone.now()
    source.save(update_fields=["status", "last_success_at"])
    return True
