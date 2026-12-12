# Verificação do backend

O workflow **NEXO backend checks** executa em Python 3.12:

1. instalação das dependências;
2. `python manage.py check`;
3. validação de que não há migrações pendentes;
4. aplicação das migrações em SQLite descartável;
5. testes automatizados de health check, autenticação, integridade de evidências e relação territorial.

O CI não executa coletas reais nem precisa de chave CGU. Testes automatizados verdes não comprovam disponibilidade de APIs externas, cobertura integral de dados, segurança de produção ou implantação operacional. Os coletores devem ser validados em ambiente controlado com limites pequenos antes de ampliar a ingestão.
