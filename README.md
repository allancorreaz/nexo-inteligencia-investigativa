# NEXO — Inteligência Investigativa

Plataforma de inteligência cívica e investigativa para coleta, preservação, cruzamento e análise de dados de interesse público no Brasil.

O NEXO identifica **padrões e hipóteses que merecem verificação humana**. Não determina culpa, não substitui autoridades competentes e não transforma correlação em prova.

## Objetivos

- Integrar fontes públicas oficiais e projetos abertos de fiscalização.
- Preservar documentos e metadados de origem com rastreabilidade.
- Resolver entidades com controle de homônimos e níveis de confiança.
- Modelar relações temporais entre pessoas, organizações, contratos, órgãos e eventos.
- Detectar anomalias e padrões documentais com regras explicáveis.
- Produzir alertas e dossiês com evidências verificáveis e contexto contrário.

## Princípios obrigatórios

1. **Proveniência:** toda afirmação deve apontar para sua fonte, data de coleta e documento de suporte.
2. **Preservação:** documentos coletados não são sobrescritos; correções geram novas versões.
3. **Separação entre fato e hipótese:** dados observados, inferências e hipóteses aparecem claramente separados.
4. **Explicabilidade:** cada alerta informa regra, dados utilizados, limitações e possíveis explicações alternativas.
5. **Identidade cautelosa:** homônimos não são unidos automaticamente sem identificadores suficientes.
6. **Privacidade e legalidade:** coletar apenas dados legitimamente acessíveis e necessários ao interesse público; respeitar LGPD, termos de uso e restrições legais.
7. **Revisão humana:** nenhum alerta será apresentado como acusação ou conclusão de crime.
8. **Segurança:** acesso mínimo necessário, trilhas de auditoria, gestão de segredos e proteção contra alterações indevidas.

## Escopo inicial

O projeto começa privado, com arquitetura preparada para futura disponibilização pública. O escopo de dados é nacional e inclui agentes públicos, candidaturas, órgãos, empresas, fornecedores, contratos, licitações, despesas, transferências, sanções, atos oficiais e processos publicamente acessíveis.

Não haverá tentativa de obter dados bancários sigilosos, comunicações privadas, credenciais, bases vazadas ou informações protegidas por segredo legal.

## Arquitetura planejada

- **Backend:** Python 3.12, Django e Django REST Framework.
- **Dados transacionais:** PostgreSQL como fonte de verdade.
- **Grafo:** Neo4j para análise de relacionamentos.
- **Busca documental:** OpenSearch, após validação da necessidade.
- **Orquestração:** Prefect para ingestões e rotinas.
- **Frontend:** React e TypeScript.
- **Armazenamento de evidências:** interface compatível com armazenamento de objetos S3.
- **Execução local:** Windows com PowerShell; serviços conteinerizados via Docker quando necessário.

As tecnologias serão introduzidas gradualmente. A primeira entrega prioriza documentação, modelo de dados, rastreabilidade e um conector público pequeno e reproduzível.

## Estrutura planejada

```text
nexo/
├── backend/
├── frontend/
├── infrastructure/
├── docs/
├── tests/
├── .github/
├── .gitignore
├── .env.example
└── README.md
```

## Estado do projeto

**Fase atual:** fundação e arquitetura.

Nenhuma coleta automatizada ou classificação de pessoas está ativa nesta etapa.

## Desenvolvimento

As decisões arquiteturais serão registradas em `docs/`. Mudanças relevantes devem incluir testes, documentação da fonte de dados e avaliação de riscos de privacidade, qualidade e identificação.

## Aviso

O NEXO é uma ferramenta de análise de informações públicas para controle social e pesquisa. Um alerta representa apenas uma indicação de que determinado conjunto de dados merece revisão. A existência de vínculo, contrato, investigação, processo ou variação patrimonial não demonstra, por si só, prática criminosa.

## Estado atual do desenvolvimento

O projeto já possui uma primeira interface demonstrativa em `web/` e um backend inicial em Django REST Framework.

### Ver a interface

Abra `web/index.html` no navegador ou execute na raiz:

```powershell
py -m http.server 8000 --directory web
```

Acesse `http://localhost:8000`.

> A interface usa dados inteiramente fictícios. Nenhuma fonte externa está conectada nesta etapa.

### Backend

Consulte [backend/README.md](backend/README.md) para instalar e executar a API. O backend inicial registra fontes, execuções de coleta e metadados de evidências. Os endpoints de dados exigem autenticação.

### Documentação

- [Arquitetura do sistema](docs/ARCHITECTURE.md)
- [Demonstração visual e publicação](docs/DEMO.md)
- [Verificação do backend](backend/TESTING.md)

A publicação via GitHub Pages está preparada por workflow, mas depende de habilitar Pages nas configurações do repositório. Como o repositório é privado, confirme a elegibilidade do plano e a visibilidade pretendida antes de publicar: a demonstração pode ficar acessível publicamente.
