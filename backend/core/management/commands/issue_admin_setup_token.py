from django.contrib.auth import get_user_model
from django.core import signing
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Emite token de uso único e curta duração para configurar o primeiro administrador."

    def handle(self, *args, **options):
        User = get_user_model()
        if User.objects.filter(is_superuser=True).exists():
            self.stdout.write("NEXO_ADMIN_SETUP: já existe administrador; emissão desativada.")
            return
        token = signing.dumps(
            {"purpose": "nexo-first-admin"},
            salt="nexo-first-admin-setup",
        )
        self.stdout.write("NEXO_ADMIN_SETUP_TOKEN=" + token)
        self.stdout.write("Token válido por 15 minutos e inutilizável após a criação do primeiro administrador.")
