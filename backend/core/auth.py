from rest_framework import status
from core.authentication import ExpiringTokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            "id": request.user.pk,
            "username": request.user.get_username(),
            "is_staff": request.user.is_staff,
            "is_superuser": request.user.is_superuser,
        })


class LogoutView(APIView):
    authentication_classes = [ExpiringTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if isinstance(request.auth, Token):
            request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class LegalAcceptView(APIView):
    """POST {"version": "..."}: registra o aceite do usuário autenticado. Não guarda IP nem user agent."""

    authentication_classes = [ExpiringTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from core.models import LegalAcceptance

        version = str(request.data.get("version") or "").strip()[:60]
        if not version:
            return Response({"detail": "Informe a versão."}, status=status.HTTP_400_BAD_REQUEST)
        item = LegalAcceptance.objects.create(user=request.user, version=version)
        return Response({"version": item.version, "accepted_at": item.accepted_at}, status=status.HTTP_201_CREATED)
