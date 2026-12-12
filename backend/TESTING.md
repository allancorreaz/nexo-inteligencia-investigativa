# Verificação do backend

O workflow **NEXO backend checks** executa automaticamente:

1. instalação das dependências Python;
2. `python manage.py check`;
3. aplicação das migrações em banco SQLite temporário;
4. testes automatizados da API.

Os testes atuais verificam o health check e exigem autenticação nos endpoints de fontes e evidências. O CI usa SQLite descartável; o ambiente local pode usar PostgreSQL pelo Docker Compose.

Um workflow verde confirma apenas os testes automatizados existentes. Não comprova integração com fontes externas, segurança de produção ou prontidão operacional.
