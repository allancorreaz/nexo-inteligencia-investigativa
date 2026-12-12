# NEXO — Interface e execução local

A pasta `web/` contém a interface web funcional do NEXO, construída com HTML, CSS e JavaScript sem etapa de build. Ela consome a API Django e exibe dados armazenados no banco; não preenche indicadores com registros fictícios.

## Executar localmente

1. Configure e inicie o backend conforme [backend/README.md](../backend/README.md), incluindo dependências, migrações e criação do primeiro administrador.
2. Inicie a API em `http://127.0.0.1:8001`.
3. Em outro terminal, na raiz do repositório, execute:

```powershell
py -m http.server 8000 --directory web
```

4. Acesse `http://localhost:8000` e entre com a conta criada no Django.

A interface inclui visão geral, alertas para revisão, gestão de casos, explorador de fontes/evidências/entidades/relacionamentos, perfis de entidades e grafo investigativo. As operações administrativas exigem usuário com permissão apropriada.

## Dados e interpretação

- Os indicadores refletem o banco local; não significam que todas as fontes externas foram consultadas em tempo real.
- Os coletores precisam ser executados separadamente e respeitar filtros, limites, credenciais e disponibilidade de cada fonte.
- Relações e alertas são registros documentais ou hipóteses explicáveis para revisão humana; não constituem prova de irregularidade ou culpa.
- A proximidade no grafo não demonstra causalidade.
- A interface não substitui a conferência dos documentos e das publicações oficiais.

## Publicação da interface

A publicação pelo GitHub Pages é opt-in. O workflow permanece desativado enquanto a variável de repositório `NEXO_ENABLE_GITHUB_PAGES` não estiver definida como `true`. Antes de habilitar, decida se a interface pode ficar publicamente acessível e configure a URL da API, CORS e HTTPS de forma compatível.

GitHub Pages publica somente os arquivos estáticos. A API, o banco PostgreSQL e o armazenamento privado de evidências precisam de hospedagem própria. Para implantação completa, consulte [docs/DEPLOYMENT.md](DEPLOYMENT.md).

## Limites da versão atual

A interface e a API estão implementadas, mas a cobertura nacional não é integral e a implantação em servidor real não foi realizada por este repositório. O estado de cada fonte, as limitações de cobertura e os conectores disponíveis estão descritos em [coverage-and-sources.md](coverage-and-sources.md).
