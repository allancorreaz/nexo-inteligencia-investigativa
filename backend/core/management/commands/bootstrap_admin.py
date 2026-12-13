import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = "Cria o primeiro administrador usando variáveis de ambiente; nunca redefine contas existentes."

    def handle(self, *args, **options):
        username = os.getenv("NEXO_BOOTSTRAP_ADMIN_USERNAME", "").strip()
        email = os.getenv("NEXO_BOOTSTRAP_ADMIN_EMAIL", "").strip()
        password = os.getenv("NEXO_BOOTSTRAP_ADMIN_PASSWORD", "")

        if not any((username, email, password)):
            self.stdout.write(self.style.WARNING(
                "Bootstrap administrativo ignorado: variáveis NEXO_BOOTSTRAP_ADMIN_* não configuradas."
            ))
            return
        if not all((username, email, password)):
            raise CommandError(
                "Configure NEXO_BOOTSTRAP_ADMIN_USERNAME, NEXO_BOOTSTRAP_ADMIN_EMAIL e "
                "NEXO_BOOTSTRAP_ADMIN_PASSWORD em conjunto."
            )

        User = get_user_model()
        with transaction.atomic():
            existing = User.objects.filter(username=username).first()
            if existing:
                if not existing.is_superuser or not existing.is_staff:
                    raise CommandError(
                        "O usuário informado já existe, mas não é administrador. "
                        "Nenhuma permissão foi alterada automaticamente."
                    )
                self.stdout.write(self.style.SUCCESS(
                    f"Administrador '{username}' já existe; senha e permissões preservadas."
                ))
                return

            if User.objects.filter(is_superuser=True).exists():
                raise CommandError(
                    "Já existe um superusuário. O bootstrap não criará outro administrador."
                )

            try:
                validate_password(password)
            except ValidationError as exc:
                raise CommandError(
                    "A senha do administrador não atende à política de segurança: "
                    + "; ".join(exc.messages)
                ) from exc

            User.objects.create_superuser(
                username=username,
                email=email,
                password=password,
            )
        self.stdout.write(self.style.SUCCESS(
            f"Administrador '{username}' criado com sucesso. Remova NEXO_BOOTSTRAP_ADMIN_PASSWORD "
            "das variáveis do serviço após confirmar o primeiro acesso."
        ))
