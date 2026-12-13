import re
from collections import defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.management.commands.coletar_camara_deputados import Command as ChamberHelpers
from core.models import Evidence, Entity, EntityIdentifier, Relationship, Source


DEPUTIES_SOURCE = "Câmara dos Deputados — Parlamentares e mandatos"
CEAP_SOURCE = "Câmara dos Deputados — Cota Parlamentar"
CNPJ_PATTERN = re.compile(r"^[A-Z0-9]{12}[0-9]{2}$")
RELATIONSHIP_TYPE = "despesa_parlamentar_com"
RELATIONSHIP_DESCRIPTION = (
    "Cota Parlamentar: fornecedor pessoa jurídica identificado por CNPJ. "
    "As despesas, valores e documentos individuais estão nas evidências associadas; "
    "a relação não indica irregularidade."
)
SUPPLIER_DESCRIPTION = (
    "Pessoa jurídica identificada como fornecedora em despesa da cota parlamentar."
)


class Command(BaseCommand):
    help = "Vincula evidências da Câmara a parlamentares e fornecedores PJ com operações em lote."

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
                supplier_names.setdefault(
                    cnpj,
                    str(self.get_value(record, "txtfornecedor") or cnpj)[:300],
                )
                eligible_expenses += 1
            last_pk = batch[-1].pk

        if not evidence_by_pair:
            self.stdout.write(self.style.WARNING(
                f"Câmara: {deputy_count} parlamentares; nenhuma despesa PJ com CNPJ válido para vincular."
            ))
            return

        # Resolve every CNPJ once. Existing duplicates are deliberately skipped for human review;
        # they are never merged or arbitrarily selected.
        supplier_entities = defaultdict(dict)
        identifiers = EntityIdentifier.objects.filter(
            identifier_type=EntityIdentifier.Type.CNPJ,
            entity__entity_type=Entity.Type.COMPANY,
        ).select_related("entity").only("value", "entity_id", "entity__name")
        requested_cnpjs = set(supplier_names)
        for identifier in identifiers.iterator(chunk_size=2000):
            normalized = self.normalize_cnpj(identifier.value)
            if normalized in requested_cnpjs:
                supplier_entities[normalized][identifier.entity_id] = identifier.entity

        ambiguous_cnpjs = {
            cnpj for cnpj, matches in supplier_entities.items() if len(matches) > 1
        }
        missing_cnpjs = [
            cnpj for cnpj in sorted(requested_cnpjs)
            if not supplier_entities.get(cnpj)
        ]

        first_evidence_by_cnpj = {}
        for (_, cnpj), evidence_ids in evidence_by_pair.items():
            first_evidence_by_cnpj.setdefault(cnpj, evidence_ids[0])

        new_entities = [
            Entity(
                entity_type=Entity.Type.COMPANY,
                name=supplier_names[cnpj],
                description=SUPPLIER_DESCRIPTION,
            )
            for cnpj in missing_cnpjs
        ]
        if new_entities:
            with transaction.atomic():
                Entity.objects.bulk_create(new_entities, batch_size=1000)
                new_identifiers = [
                    EntityIdentifier(
                        entity=entity,
                        identifier_type=EntityIdentifier.Type.CNPJ,
                        value=cnpj,
                        issuer="Câmara dos Deputados — Cota Parlamentar",
                        source_evidence_id=first_evidence_by_cnpj[cnpj],
                    )
                    for cnpj, entity in zip(missing_cnpjs, new_entities)
                ]
                EntityIdentifier.objects.bulk_create(new_identifiers, batch_size=1000)
            for cnpj, entity in zip(missing_cnpjs, new_entities):
                supplier_entities[cnpj][entity.id] = entity

        supplier_id_by_cnpj = {
            cnpj: next(iter(matches))
            for cnpj, matches in supplier_entities.items()
            if len(matches) == 1
        }
        valid_pairs = [
            (deputy_id, cnpj, evidence_ids)
            for (deputy_id, cnpj), evidence_ids in evidence_by_pair.items()
            if cnpj in supplier_id_by_cnpj
        ]

        # Preserve the entity-to-evidence provenance the previous per-row resolver created.
        entity_evidence_through = Entity.source_evidence.through
        entity_evidence_batch = []
        for deputy_id, cnpj, evidence_ids in valid_pairs:
            entity_evidence_batch.append(entity_evidence_through(
                entity_id=supplier_id_by_cnpj[cnpj],
                evidence_id=evidence_ids[0],
            ))
            if len(entity_evidence_batch) >= 5000:
                entity_evidence_through.objects.bulk_create(
                    entity_evidence_batch, batch_size=5000, ignore_conflicts=True,
                )
                entity_evidence_batch = []
        if entity_evidence_batch:
            entity_evidence_through.objects.bulk_create(
                entity_evidence_batch, batch_size=5000, ignore_conflicts=True,
            )

        people_ids = {person.id for person in people.values()}
        supplier_ids = set(supplier_id_by_cnpj.values())
        relation_by_pair = {}
        existing_relations = Relationship.objects.filter(
            relationship_type=RELATIONSHIP_TYPE,
            source_entity_id__in=people_ids,
            target_entity_id__in=supplier_ids,
        ).order_by("created_at")
        for relation in existing_relations.iterator(chunk_size=2000):
            relation_by_pair.setdefault(
                (relation.source_entity_id, relation.target_entity_id),
                relation.id,
            )

        new_relations = []
        for deputy_id, cnpj, _ in valid_pairs:
            pair_ids = (people[deputy_id].id, supplier_id_by_cnpj[cnpj])
            if pair_ids in relation_by_pair:
                continue
            relation = Relationship(
                source_entity_id=pair_ids[0],
                target_entity_id=pair_ids[1],
                relationship_type=RELATIONSHIP_TYPE,
                status=Relationship.Status.OBSERVED,
                description=RELATIONSHIP_DESCRIPTION,
            )
            new_relations.append(relation)
            relation_by_pair[pair_ids] = relation.id

        if new_relations:
            Relationship.objects.bulk_create(new_relations, batch_size=1000)

        # Bulk insert the many-to-many evidence links instead of one ORM round trip per pair.
        relationship_evidence_through = Relationship.evidence.through
        evidence_batch = []
        evidence_links = 0
        for deputy_id, cnpj, evidence_ids in valid_pairs:
            relation_id = relation_by_pair[
                (people[deputy_id].id, supplier_id_by_cnpj[cnpj])
            ]
            evidence_links += len(evidence_ids)
            for evidence_id in evidence_ids:
                evidence_batch.append(relationship_evidence_through(
                    relationship_id=relation_id,
                    evidence_id=evidence_id,
                ))
                if len(evidence_batch) >= 5000:
                    relationship_evidence_through.objects.bulk_create(
                        evidence_batch, batch_size=5000, ignore_conflicts=True,
                    )
                    evidence_batch = []
        if evidence_batch:
            relationship_evidence_through.objects.bulk_create(
                evidence_batch, batch_size=5000, ignore_conflicts=True,
            )

        self.stdout.write(self.style.SUCCESS(
            f"Vínculos da Câmara concluídos em lote: {deputy_count} parlamentares; "
            f"{len(evidence_by_pair)} pares encontrados; {len(valid_pairs)} pares vinculados; "
            f"{len(new_entities)} fornecedores novos; {len(new_relations)} relações novas; "
            f"{evidence_links} evidências associadas; "
            f"{len(ambiguous_cnpjs)} CNPJs ambíguos enviados para revisão, sem fusão automática; "
            f"{eligible_expenses} despesas PJ elegíveis."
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
