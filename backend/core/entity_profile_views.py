from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Alert, Entity, Evidence, PublicRole, Relationship


MAX_PROFILE_ITEMS = 100


def _evidence_reference(item):
    return {
        "id": str(item.pk),
        "source": item.source.name,
        "external_id": item.external_id,
        "source_url": item.source_url,
        "sha256": item.sha256,
        "collected_at": item.collected_at.isoformat(),
        "storage_available": bool(item.storage_key),
    }


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def entity_profile(request, entity_id):
    entity = get_object_or_404(
        Entity.objects.select_related("municipality__state", "state"),
        pk=entity_id,
        is_active=True,
    )

    identifiers = list(entity.identifiers.order_by("identifier_type", "value")[:50])
    roles = list(
        PublicRole.objects.filter(
            person=entity,
        ).exclude(
            status=PublicRole.Status.REJECTED,
        ).select_related(
            "organization", "primary_evidence__source",
        ).prefetch_related(
            "evidence__source",
        ).order_by("-valid_from", "role_name")[:MAX_PROFILE_ITEMS]
    )
    relationships = list(
        Relationship.objects.filter(
            Q(source_entity=entity) | Q(target_entity=entity),
            status__in=[Relationship.Status.OBSERVED, Relationship.Status.REVIEWED],
            evidence__isnull=False,
        ).distinct().select_related(
            "source_entity", "target_entity",
        ).prefetch_related(
            "evidence__source",
        ).order_by("-created_at")[:MAX_PROFILE_ITEMS]
    )
    alerts = list(
        Alert.objects.filter(entities=entity).exclude(
            status=Alert.Status.DISMISSED,
        ).select_related(
            "rule",
        ).prefetch_related(
            "evidence__source",
        ).order_by("-created_at")[:MAX_PROFILE_ITEMS]
    )

    evidence_ids = {str(item.pk) for item in entity.source_evidence.all()}
    for collection in (roles, relationships, alerts):
        for record in collection:
            if isinstance(record, PublicRole):
                evidence_ids.update(str(item.pk) for item in record.evidence.all())
            else:
                evidence_ids.update(str(item.pk) for item in record.evidence.all())

    evidence_items = Evidence.objects.filter(
        pk__in=evidence_ids,
    ).select_related("source").order_by("-collected_at")[:MAX_PROFILE_ITEMS]

    municipality = entity.municipality
    state = entity.state or (municipality.state if municipality else None)
    return Response({
        "entity": {
            "id": str(entity.pk),
            "type": entity.entity_type,
            "name": entity.name,
            "description": entity.description,
            "municipality": municipality.name if municipality else None,
            "state": state.abbreviation if state else None,
            "created_at": entity.created_at.isoformat(),
            "updated_at": entity.updated_at.isoformat(),
        },
        "identifiers": [
            {
                "type": item.identifier_type,
                "value": item.value,
                "issuer": item.issuer,
                "valid_from": item.valid_from.isoformat() if item.valid_from else None,
                "valid_to": item.valid_to.isoformat() if item.valid_to else None,
                "evidence_id": str(item.source_evidence_id),
            }
            for item in identifiers
        ],
        "public_roles": [
            {
                "id": str(item.pk),
                "role_name": item.role_name,
                "category": item.category,
                "organization": item.organization.name if item.organization else None,
                "valid_from": item.valid_from.isoformat() if item.valid_from else None,
                "valid_to": item.valid_to.isoformat() if item.valid_to else None,
                "status": item.status,
                "evidence": [_evidence_reference(e) for e in item.evidence.all()],
            }
            for item in roles
        ],
        "relationships": [
            {
                "id": str(item.pk),
                "direction": "outgoing" if item.source_entity_id == entity.pk else "incoming",
                "source": {"id": str(item.source_entity_id), "name": item.source_entity.name},
                "target": {"id": str(item.target_entity_id), "name": item.target_entity.name},
                "type": item.relationship_type,
                "description": item.description,
                "status": item.status,
                "valid_from": item.valid_from.isoformat() if item.valid_from else None,
                "valid_to": item.valid_to.isoformat() if item.valid_to else None,
                "evidence": [_evidence_reference(e) for e in item.evidence.all()],
            }
            for item in relationships
        ],
        "alerts": [
            {
                "id": str(item.pk),
                "rule": item.rule.key,
                "title": item.title,
                "summary": item.summary,
                "rationale": item.rationale,
                "limitations": item.limitations,
                "severity": item.severity,
                "status": item.status,
                "evidence": [_evidence_reference(e) for e in item.evidence.all()],
            }
            for item in alerts
        ],
        "evidence": [_evidence_reference(item) for item in evidence_items],
        "limits": {
            "max_items_per_collection": MAX_PROFILE_ITEMS,
            "identifiers": 50,
            "truncated": (
                len(roles) == MAX_PROFILE_ITEMS
                or len(relationships) == MAX_PROFILE_ITEMS
                or len(alerts) == MAX_PROFILE_ITEMS
                or len(evidence_ids) > MAX_PROFILE_ITEMS
            ),
        },
        "methodology": (
            "Perfil composto por registros armazenados no NEXO. Vínculos e alertas são exibidos "
            "somente quando associados a evidências e não rejeitados. A ausência de informação "
            "não demonstra ausência de vínculo; alertas são hipóteses para revisão humana."
        ),
    })
