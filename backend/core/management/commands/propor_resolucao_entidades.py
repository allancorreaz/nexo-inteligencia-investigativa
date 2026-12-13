import re
from collections import defaultdict
from itertools import combinations

from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import EntityResolutionCandidate, EntityIdentifier


SUPPORTED_TYPES = {
    EntityIdentifier.Type.CNPJ,
    EntityIdentifier.Type.ELECTORAL,
    EntityIdentifier.Type.IBGE,
    EntityIdentifier.Type.OFFICIAL,
}

CONFIDENCE_BY_TYPE = {
    EntityIdentifier.Type.CNPJ: 100,
    EntityIdentifier.Type.ELECTORAL: 100,
    EntityIdentifier.Type.IBGE: 100,
    EntityIdentifier.Type.OFFICIAL: 95,
}


class Command(BaseCommand):
    help = (
        "Propõe pares de entidades com identificadores públicos idênticos para revisão humana. "
        "Nunca consolida ou mescla entidades automaticamente."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--tipo",
            choices=sorted(SUPPORTED_TYPES),
            help="Limita a análise a um tipo de identificador.",
        )
        parser.add_argument(
            "--max-pares",
            type=int,
            default=0,
            help="Limite de pares novos; zero não limita.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Conta candidatos sem gravar registros.",
        )

    def handle(self, *args, **options):
        selected_type = options.get("tipo")
        max_pairs = options["max_pares"]
        dry_run = options["dry_run"]
        if max_pairs < 0:
            self.stderr.write(self.style.ERROR("--max-pares não pode ser negativo."))
            return

        identifiers = EntityIdentifier.objects.select_related(
            "entity", "source_evidence"
        ).filter(identifier_type__in=[selected_type] if selected_type else SUPPORTED_TYPES)

        groups = defaultdict(dict)
        last_pk = None
        while True:
            batch_query = identifiers
            if last_pk is not None:
                batch_query = batch_query.filter(pk__gt=last_pk)
            batch = list(batch_query.order_by("pk")[:500])
            if not batch:
                break
            for identifier in batch:
                normalized = self.normalize(identifier.identifier_type, identifier.value)
                if not normalized:
                    continue
                if identifier.identifier_type == EntityIdentifier.Type.CNPJ:
                    issuer_key = "CNPJ — correspondência entre fontes"
                else:
                    issuer_key = identifier.issuer.strip()
                    if not issuer_key:
                        continue
                key = (identifier.identifier_type, issuer_key, normalized, identifier.entity.entity_type)
                groups[key].setdefault(identifier.entity_id, identifier)
            last_pk = batch[-1].pk

        created = 0
        existing = 0
        skipped = 0
        examined = 0

        for (identifier_type, issuer, value, entity_type), members in groups.items():
            if len(members) < 2:
                continue
            for left, right in combinations(members.values(), 2):
                examined += 1
                if left.entity_id == right.entity_id:
                    skipped += 1
                    continue
                first, second = sorted(
                    (left, right),
                    key=lambda item: str(item.entity_id),
                )
                rationale = self.rationale(identifier_type, issuer, entity_type)
                if dry_run:
                    created += 1
                    if max_pairs and created >= max_pairs:
                        break
                    continue

                with transaction.atomic():
                    _, was_created = EntityResolutionCandidate.objects.get_or_create(
                        entity_a=first.entity,
                        entity_b=second.entity,
                        identifier_type=identifier_type,
                        identifier_value=value,
                        issuer=issuer,
                        defaults={
                            "evidence_a": first.source_evidence,
                            "evidence_b": second.source_evidence,
                            "confidence": CONFIDENCE_BY_TYPE[identifier_type],
                            "rationale": rationale,
                        },
                    )
                created += int(was_created)
                existing += int(not was_created)
                if max_pairs and created >= max_pairs:
                    break
            if max_pairs and created >= max_pairs:
                break

        mode = "simulação" if dry_run else "concluída"
        self.stdout.write(self.style.SUCCESS(
            f"Resolução de entidades {mode}: grupos examinados; {examined} pares avaliados; "
            f"{created} candidatos novos/propostos; {existing} já existentes; {skipped} ignorados."
        ))

    @staticmethod
    def normalize(identifier_type, value):
        value = str(value or "").strip()
        if identifier_type == EntityIdentifier.Type.CNPJ:
            return re.sub(r"[^A-Z0-9]", "", value.upper())
        return value

    @staticmethod
    def rationale(identifier_type, issuer, entity_type):
        if identifier_type == EntityIdentifier.Type.CNPJ:
            return (
                "Duas entidades do mesmo tipo possuem o mesmo CNPJ após normalização, "
                "em registros provenientes de fontes públicas. Confirmar razão social, "
                "situação cadastral e evidências antes de qualquer consolidação."
            )
        return (
            f"Duas entidades do tipo {entity_type} possuem o mesmo identificador "
            f"{identifier_type} emitido por {issuer}. A correspondência é um candidato "
            "de identidade, não uma fusão automática."
        )
