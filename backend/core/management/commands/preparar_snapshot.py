"""Prepara o SQLite gerado pela coleta para publicação como snapshot público.

Remove o que não deve ser publicado (usuários, sessões, tokens), consolida o
arquivo (checkpoint do WAL + VACUUM) e imprime um resumo auditável.
"""
import json

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from rest_framework.authtoken.models import Token

from core.models import Alert, Entity, Evidence, Relationship, Source


class Command(BaseCommand):
    help = "Limpa dados privados e compacta o SQLite antes de publicar o snapshot."

    def add_arguments(self, parser):
        parser.add_argument("--minimo-evidencias", type=int, default=1000,
                            help="Falha se houver menos evidências (evita publicar snapshot vazio).")

    def handle(self, *args, **options):
        if connection.vendor != "sqlite":
            raise CommandError("preparar_snapshot só funciona com SQLite (NEXO_DB_MODE=sqlite).")
        Token.objects.all().delete()
        Session.objects.all().delete()
        get_user_model().objects.all().delete()
        summary = {
            "evidencias": Evidence.objects.count(), "entidades": Entity.objects.count(),
            "relacionamentos": Relationship.objects.count(), "alertas": Alert.objects.count(),
            "fontes": Source.objects.count(),
            "tabelas": len(list(apps.get_app_config("core").get_models())),
        }
        if summary["evidencias"] < options["minimo_evidencias"]:
            raise CommandError(f"Snapshot reprovado: {summary['evidencias']} evidências (mínimo {options['minimo_evidencias']}).")
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            cursor.execute("PRAGMA journal_mode=DELETE")
        connection.close()
        connection.connect()
        with connection.cursor() as cursor:
            cursor.execute("VACUUM")
            cursor.execute("PRAGMA integrity_check")
            integrity = cursor.fetchone()[0]
        if integrity != "ok":
            raise CommandError(f"integrity_check falhou: {integrity}")
        self.stdout.write(json.dumps(summary, ensure_ascii=False))
