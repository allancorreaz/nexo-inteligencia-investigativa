# NEXO — armazenamento, retenção e redução de egress

**Estado:** implementação incremental em andamento.  
**Regra operacional:** custo de infraestrutura R$ 0; nenhum upgrade, cobrança excedente ou cartão autorizado.

## Arquitetura desejada

- **Neon PostgreSQL:** dados normalizados e relacionáveis usados pelas consultas, pelo grafo, alertas, casos e auditoria.
- **Armazenamento de objetos compatível com S3 (Cloudflare R2 como primeira opção):** documentos e payloads originais grandes, acessados sob demanda e verificados por SHA-256.
- **SQLite temporário:** staging local dos coletores para paginação, deduplicação e normalização em lotes. O arquivo temporário é descartável e nunca é fonte de verdade.
- **Render:** API Django.
- **GitHub Actions:** coletores agendados e backups controlados.

SQLite não substitui PostgreSQL no ambiente hospedado: o filesystem do serviço web gratuito pode ser efêmero e SQLite não resolve egress do PostgreSQL se os dados finais continuarem no Neon. Seu uso é restrito ao staging de ingestão.

## Alterações de redução de egress

O endpoint autenticado `/api/evidence/` não precisa enviar o JSON bruto de cada fonte para renderizar a lista de evidências. O serializer passou a omitir `metadata` e o queryset usa `defer("metadata")`, evitando carregar a coluna JSONB grande do banco para essa rota.

O acesso ao payload integral continua disponível por meio dos endpoints/fluxos próprios de evidência e dos processos analíticos internos. A mudança não remove nem modifica nenhum dado armazenado.

## Auditoria somente leitura

Executar quando o Neon voltar a aceitar conexões:

```bash
cd backend
python manage.py auditar_armazenamento --json
```

O comando informa:
- tamanho do banco e das tabelas;
- bytes médios, mediana, P95 e máximo de `Evidence.metadata`;
- tamanho estimado de metadados por fonte;
- ingestões pendentes/em execução há mais de duas horas;
- indicadores de registros potencialmente sintéticos/de teste.

O comando é estritamente somente leitura. Marcadores de teste são candidatos para revisão, não prova de que um registro pode ser apagado.

## Migração de payloads para object storage

Não habilitar a remoção de `metadata.record` antes de:
1. mapear todos os consumidores de `metadata.record` e filtros JSONB;
2. implementar leitura transparente do payload a partir do storage;
3. preservar no PostgreSQL os campos normalizados necessários para busca e análise;
4. copiar arquivos em lotes com SHA-256 e reconciliação de contagens;
5. testar leitura e relatórios com o object storage;
6. somente então remover a cópia redundante de payloads já verificados.

Nenhum arquivo original deve ser descartado se a cópia externa não tiver sido verificada.

## Limpeza de dados

Critérios seguros:
- registros marcados explicitamente como teste/demonstração e confirmados como não referenciados;
- execuções operacionais abandonadas, após preservar um resumo auditável;
- duplicatas comprovadas por restrições/chaves e após preservar referências e proveniência.

Não excluir evidências oficiais por idade, tamanho, status da execução ou ausência de relacionamento. Uma evidência isolada pode ser relevante para investigação posterior.

## Situação do ambiente

O Neon Free está temporariamente suspenso por excedente de transferência pública, com previsão de reset da franquia em 01/01/2027. Durante a suspensão, não executar migrações, coletas, dumps ou tarefas que consultem o banco de produção. A API pode responder ao healthcheck de processo, mas as operações que dependem do banco permanecem indisponíveis.

O workflow de backup completo foi limitado a execução semanal/manual. O monitoramento foi reduzido durante a suspensão. O último backup criptografado deve permanecer preservado até um teste de restauração.

## Requisitos para ativar R2

O repositório já contém `django-storages[s3]`, mas o serviço Render ainda não possui as variáveis de credencial do object storage. Antes de ativar:
- criar um bucket privado;
- gerar token/API credentials com permissão mínima de leitura/escrita nesse bucket;
- configurar endpoint S3, bucket, access key e secret key como secrets no Render e GitHub Actions;
- testar upload, leitura, exclusão controlada de objeto de teste e verificação SHA-256;
- configurar alertas/limites para que a infraestrutura permaneça dentro da franquia gratuita.

Não armazenar credenciais no Git, em arquivos versionados ou em mensagens de chat.
