from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .graph import DEFAULT_DEPTH, DEFAULT_MAX_NODES, MAX_DEPTH, MAX_NODES, build_entity_graph


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def entity_graph(request, entity_id):
    try:
        depth = int(request.query_params.get("depth", DEFAULT_DEPTH))
        max_nodes = int(request.query_params.get("max_nodes", DEFAULT_MAX_NODES))
    except (TypeError, ValueError):
        return Response({"detail": "depth e max_nodes devem ser números inteiros."}, status=400)

    if not 1 <= depth <= MAX_DEPTH:
        return Response({"detail": f"depth deve ficar entre 1 e {MAX_DEPTH}."}, status=400)
    if not 1 <= max_nodes <= MAX_NODES:
        return Response({"detail": f"max_nodes deve ficar entre 1 e {MAX_NODES}."}, status=400)

    graph = build_entity_graph(entity_id, depth=depth, max_nodes=max_nodes)
    if graph is None:
        return Response({"detail": "Entidade não encontrada ou inativa."}, status=404)
    return Response(graph)
