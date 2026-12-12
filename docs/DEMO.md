# NEXO — Demonstração visual

A interface inicial está em `web/` e utiliza HTML, CSS e JavaScript sem dependências de build. O objetivo é permitir validar a navegação e a linguagem visual antes da integração com o backend.

## Executar localmente

Abra `web/index.html` diretamente no navegador ou execute um servidor estático na raiz do repositório:

```powershell
py -m http.server 8000 --directory web
```

Depois acesse `http://localhost:8000`.

## Publicar uma prévia pelo GitHub Pages

O workflow `.github/workflows/deploy-pages.yml` publica o conteúdo de `web/` a cada alteração nessa pasta.

No GitHub:
1. Abra **Settings → Pages**.
2. Em **Build and deployment**, selecione **GitHub Actions** como fonte.
3. Acompanhe a execução em **Actions**.
4. Após o deploy, o GitHub exibirá a URL pública do site.

**Atenção:** o repositório é privado, mas um site publicado pelo GitHub Pages pode ficar publicamente acessível conforme o plano e as configurações da conta. Não habilite a publicação sem decidir conscientemente se deseja tornar a demonstração pública.

## Limites desta versão

- Todos os números, nomes, registros, fontes e alertas são fictícios.
- Não há conexão com órgãos públicos ou APIs.
- Os indicadores não representam resultados de investigação.
- Os botões e filtros são demonstrativos; nenhuma análise real é executada.
- A interface não deve ser usada para atribuir suspeita a pessoas ou organizações reais.

A próxima integração será um backend que registre fontes, execuções de coleta e evidências com proveniência verificável.
