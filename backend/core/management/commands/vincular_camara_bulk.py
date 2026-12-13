import re
from collections import defaultdict

from django.core.management.base import BaseCommand, CommandError

from core.management.commands.coletar_camara_deputados import Command as ChamberHelpers
from core.models import Evidence, Entity, Relationship, Source


DEPUTIES_SOURCE = "Câmara dos Deputados — Parlamentares e mandatos"
CEAP_SOURCE = "Câmara dos Deputados — Cota Parlamentar"
CNPJ_PATTERN = re.compile(r"^[A-Z0-9]{12}[0-9]{2}$")


class Command(BaseCommand):
    help = "Vincula evidências em lote da Câmara a parlamentares e fornecedores PJ."

    def handle(self, *args, **options):
        deputies_source = Source.objects.filter(name=DEPUTIES_SOURCE).first()
        ceap_source = Source.objects.filter(name=CEAP_SOURCE).first()
        if not deputies_source or not ceap_source:
            raise CommandError("Execute a importação em lote da Câmara antes de vincular evidências.")

        helper = ChamberHelpers()
        first_deputy_evidence = Evidence.objects.filter(source=deputies_source).first()
        if first_deputy_evidence is None:
            raise CommandError("A fonte de parlamentares da Câmara ainda não possui evidências.")

        chamber, _ = Entity.objects.get_or_create(
            entity_type=Entity.Type.PUBLIC_BODY,
            name="Câmara dos Deputados",
            defaults={"description": "Órgão legislativo federal do Poder Legislativo brasileiro."},
        )
        helper.ensure_chamber_identifier(chamber, first_deputy_evidence)

        people = {}
        deputy_count = 0
        last_pk = None
        while True:
            batch_query = Evidence.objects.filter(source=deputies_source)
            if last_pk is not None:
                batch_query = batch_query.filter(pk__gt=last_pk)
            batch = list(batch_query.order_by("pk")[:500])
            if not batch:
                break
            for evidence in batch:
                record = evidence.metadata.get("record") or {}
                deputy_id = str(record.get("id") or "").strip()
                name = str(record.get("nome") or "").strip()
                if not deputy_id or not name:
                    continue
                deputy = {
                    "deputado_id": deputy_id,
                    "nome": name,
                    "partido": str(record.get("siglaPartido") or ""),
                    "uf": str(record.get("siglaUf") or ""),
                }
                person = helper.resolve_deputy(deputy, evidence)
                if person is None:
                    continue
                mandate = {
                    "partido": deputy["partido"],
                    "uf": deputy["uf"],
                    "legislatura": record.get("idLegislatura") or "",
                    "legislatura_inicio": "",
                    "legislatura_fim": "",
                    "periodo_individual": "Não inferido; consultar a evidência oficial.",
                }
                helper.create_mandate(person, chamber, mandate, evidence)
                people[deputy_id] = person
                deputy_count += 1
            last_pk = batch[-1].pk

        if not people:
            raise CommandError("Nenhum parlamentar pôde ser resolvido pelos identificadores oficiais.")

        evidence_by_pair = defaultdict(list)
        supplier_names = {}
        eligible_expenses = 0
        last_pk = None
        while True:
            batch_query = Evidence.objects.filter(source=ceap_source)
            if last_pk is not None:
                batch_query = batch_query.filter(pk__gt=last_pk)
            batch = list(batch_query.order_by("pk")[:1000])
            if not batch:
                break
            for evidence in batch:
                record = evidence.metadata.get("record") or {}
                deputy_id = str(record.get("ideCadastro") or "").strip()
                cnpj = self.normalize_cnpj(self.get_value(record, "txtcnpjcpf"))
                if not deputy_id or deputy_id not in people or not cnpj:
                    continue
                pair = (deputy_id, cnpj)
                evidence_by_pair[pair].append(evidence.pk)
                supplier_names.setdefault(cnpj, str(self.get_value(record, "txtfornecedor") or cnpj)[:300])
                eligible_expenses += 1
            last_pk = batch[-1].pk

        relationships_created = 0
        evidence_links = 0
        for (deputy_id, cnpj), evidence_ids in evidence_by_pair.items():
            person = people[deputy_id]
            first_evidence = Evidence.objects.get(pk=evidence_ids[0])
            supplier = helper.resolve_supplier(
                {
                    "fornecedor_cnpj": cnpj,
                    "fornecedor_nome": supplier_names[cnpj],
                    "fornecedor_tipo": "PJ",
                },
                first_evidence,
            )
            if supplier is None:
                continue

            relation = Relationship.objects.filter(
                source_entity=person,
                target_entity=supplier,
                relationship_type="despesa_parlamentar_com",
            ).order_by("created_at").first()
            if relation is None:
                relation = Relationship.objects.create(
                    source_entity=person,
                    target_entity=supplier,
                    relationship_type="despesa_parlamentar_com",
                    status=Relationship.Status.OBSERVED,
                    description=(
                        "Cota Parlamentar: fornecedor pessoa jurídica identificado por CNPJ. "
                        "As despesas, valores e documentos individuais estão nas evidências associadas; "
                        "a relação não indica irregularidade."
                    ),
                )
                relationships_created += 1
            for offset in range(0, len(evidence_ids), 1000):
                relation.evidence.add(*evidence_ids[offset:offset + 1000])
            evidence_links += len(evidence_ids)

        self.stdout.write(self.style.SUCCESS(
            f"Vínculos da Câmara concluídos: {deputy_count} parlamentares; "
            f"{len(evidence_by_pair)} pares parlamentar/fornecedor; "
            f"{relationships_created} relações novas; "
            f"{evidence_links} evidências associadas de {eligible_expenses} despesas PJ elegíveis."
        ))

    @staticmethod
    def get_value(record, name):
        target = name.lower()
        for key, value in record.items():
            if str(key).strip().lower() == target:
                return value
        return ""

    @staticmethod
    def normalize_cnpj(value):
        normalized = re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
        return normalized if CNPJ_PATTERN.fullmatch(normalized) else ""
