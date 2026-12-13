from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.authtoken.models import Token


class FirstAdminSetupView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "anon"

    def post(self, request):
        token = str(request.data.get("token") or "")
        username = str(request.data.get("username") or "").strip()
        email = str(request.data.get("email") or "").strip()
        password = str(request.data.get("password") or "")

        if not token or not username or not email or not password:
            return Response({"detail": "Informe token, usuário, e-mail e senha."}, status=status.HTTP_400_BAD_REQUEST)
        if len(username) > 150 or len(email) > 254:
            return Response({"detail": "Usuário ou e-mail excede o tamanho permitido."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            payload = signing.loads(token, salt="nexo-first-admin-setup", max_age=3600)
        except signing.SignatureExpired:
            return Response({"detail": "O link expirou. Reinicie o serviço para emitir outro link."}, status=status.HTTP_410_GONE)
        except signing.BadSignature:
            return Response({"detail": "Token de configuração inválido."}, status=status.HTTP_400_BAD_REQUEST)

        if payload != {"purpose": "nexo-first-admin"}:
            return Response({"detail": "Token de configuração inválido."}, status=status.HTTP_400_BAD_REQUEST)

        User = get_user_model()
        try:
            validate_password(password)
        except ValidationError as exc:
            return Response({"detail": "Senha não aceita: " + " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            # Serializa tentativas concorrentes de bootstrap no PostgreSQL.
            if connection.vendor == "postgresql":
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_advisory_xact_lock(20261213, 1)")
            if User.objects.filter(is_superuser=True).exists():
                return Response({"detail": "O administrador inicial já foi configurado."}, status=status.HTTP_409_CONFLICT)
            if User.objects.filter(username=username).exists():
                return Response({"detail": "Este nome de usuário já está em uso."}, status=status.HTTP_409_CONFLICT)
            user = User.objects.create_superuser(username=username, email=email, password=password)
            api_token = Token.objects.create(user=user)

        return Response({
            "detail": "Administrador criado. Guarde suas credenciais e remova o link de configuração.",
            "token": api_token.key,
            "username": user.get_username(),
        }, status=status.HTTP_201_CREATED)
