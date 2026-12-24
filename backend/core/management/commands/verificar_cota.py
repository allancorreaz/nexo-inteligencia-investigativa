import json
from django.core.management.base import BaseCommand, CommandError
from core.quota import quota_status

class Command(BaseCommand):
    help = "Mostra tamanho do banco vs orçamento e nível do freio de cota."
    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true")
        parser.add_argument("--falhar-acima-stop", action="store_true")
    def handle(self, *args, **options):
        status = quota_status()
        self.stdout.write(json.dumps(status) if options["json"] else
            f"Banco {status['size_mb']}MB / {status['budget_mb']}MB ({status['percent']}%) nível={status['level']}")
        if options["falhar_acima_stop"] and status["level"] == "stop":
            raise CommandError("Freio de cota acionado: coleta pesada bloqueada.")
