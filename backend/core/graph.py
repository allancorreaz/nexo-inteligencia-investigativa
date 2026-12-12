from collections import deque

from .models import Entity, Relationship


DEFAULT_DEPTH = 1
MAX_DEPTH = 3
DEFAULT_MAX_NODES = 50
MAX_NODES = 200


def build_entity_graph(root_id, depth=DEFAULT_DEPTH, max_nodes=DEFAULT_MAX_NODES):
    """Return a bounded, evidence-backed neighborhood around one entity.

    Rejected relationships are intentionally excluded. No relationship is inferred
    from names or identifiers here: only persisted, sourced Relationship rows are used.
    """
    root = Entity.objects.select_related("municipality__state", "state").filter(
        pk=root_id, is_active=True
    ).first()
    if root is None:
        return None

    nodes = {}
    edges = {}
    queue = deque([(root, 0)])
    visited_depth = {str(root.pk): 0}
    truncated = False

    while queue:
        entity, current_depth = queue.popleft()
        entity_key = str(entity.pk)
        nodes.setdefault(entity_key, _serialize_entity(entity))
        if current_depth >= depth:
            continue

        relationships = Relationship.objects.filter(
            status__in=[Relationship.Status.OBSERVED, Relationship.Status.REVIEWED]
        ).filter(
            # Direction is preserved in the returned edge; traversal is bidirectional.
            source_entity=entity, source_entity__is_active=True, target_entity__is_active=True
        ).filter(evidence__isnull=False).distinct().select_related(
            "source_entity__municipality__state", "source_entity__state",
            "target_entity__municipality__state", "target_entity__state",
        ).prefetch_related("evidence__source").order_by("relationship_type", "created_at")

        incoming = Relationship.objects.filter(
            status__in=[Relationship.Status.OBSERVED, Relationship.Status.REVIEWED],
            target_entity=entity, source_entity__is_active=True, target_entity__is_active=True
        ).filter(evidence__isnull=False).distinct().select_related(
            "source_entity__municipality__state", "source_entity__state",
            "target_entity__municipality__state", "target_entity__state",
        ).prefetch_related("evidence__source").order_by("relationship_type", "created_at")

        for relationship in list(relationships) + list(incoming):
            edges.setdefault(str(relationship.pk), _serialize_relationship(relationship))
            neighbor = (
                relationship.target_entity
                if relationship.source_entity_id == entity.pk
                else relationship.source_entity
            )
            neighbor_key = str(neighbor.pk)
            if neighbor_key in visited_depth:
                continue
            if len(nodes) >= max_nodes:
                truncated = True
                continue
            visited_depth[neighbor_key] = current_depth + 1
            nodes[neighbor_key] = _serialize_entity(neighbor)
            queue.append((neighbor, current_depth + 1))

    # Keep only edges whose endpoints are included in the bounded node set.
    visible_edges = [
        edge for edge in edges.values()
        if edge["source"] in nodes and edge["target"] in nodes
    ]
    return {
        "root": str(root.pk),
        "depth": depth,
        "node_count": len(nodes),
        "edge_count": len(visible_edges),
        "truncated": truncated,
        "nodes": list(nodes.values()),
        "edges": visible_edges,
        "methodology": (
            "Grafo formado exclusivamente por relacionamentos registrados no NEXO "
            "com status documentado ou revisado e associados a evidências. "
            "A proximidade no grafo não comprova causalidade, irregularidade ou vínculo não documentado."
        ),
    }


def _serialize_entity(entity):
    municipality = entity.municipality
    state = entity.state or (municipality.state if municipality else None)
    identifiers = list(
        entity.identifiers.order_by("identifier_type", "value").values(
            "identifier_type", "value", "issuer"
        )[:20]
    )
    return {
        "id": str(entity.pk),
        "type": entity.entity_type,
        "name": entity.name,
        "description": entity.description,
        "municipality": municipality.name if municipality else None,
        "state": state.abbreviation if state else None,
        "identifiers": identifiers,
    }


def _serialize_relationship(relationship):
    evidence = [
        {
            "id": str(item.pk),
            "source": item.source.name,
            "external_id": item.external_id,
            "source_url": item.source_url,
            "sha256": item.sha256,
            "collected_at": item.collected_at.isoformat(),
        }
        for item in relationship.evidence.all()
    ]
    return {
        "id": str(relationship.pk),
        "source": str(relationship.source_entity_id),
        "target": str(relationship.target_entity_id),
        "type": relationship.relationship_type,
        "description": relationship.description,
        "status": relationship.status,
        "valid_from": relationship.valid_from.isoformat() if relationship.valid_from else None,
        "valid_to": relationship.valid_to.isoformat() if relationship.valid_to else None,
        "evidence": evidence,
    }
