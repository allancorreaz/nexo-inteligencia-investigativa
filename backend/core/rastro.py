"""Rastro de origem: leva do registro do NEXO ao lugar exato da fonte oficial.

Para cada evidência devolve:
- ``pagina_url``: endereço da página que uma pessoa lê (quando existe);
- ``dado_url``: endereço técnico exato do registro (API/arquivo);
- ``tipo``: "pagina", "api" ou "arquivo" (o que a pessoa vai encontrar no link principal);
- ``campos``: trecho dos campos públicos guardados, para mostrar o que está escrito ali.

Nada aqui inventa páginas: se o padrão do órgão não é conhecido, o link principal
continua sendo o endereço técnico e o tipo avisa isso.
"""
import re

CONFERIDAS_EM = "26/12/2026"
# Fontes cujos links foram abertos de verdade pelo conferidor (GitHub Actions) e responderam 200.
CONFERIDAS = ("Cota Parlamentar", "Parlamentares e mandatos", "Proposições", "Senadores", "PNCP", "Candidaturas", "IBGE", "SICONFI", "Planalto")
MAX_CAMPOS = 10
MAX_VALOR = 140
_OCULTAR = {"cpf", "email", "telefone", "endereco", "senha"}


def _meta(evidence):
    metadata = evidence.metadata or {}
    return metadata if isinstance(metadata, dict) else {}


def _resumo(metadata):
    resumo = metadata.get("summary")
    if isinstance(resumo, dict):
        return resumo
    registro = metadata.get("record")
    return registro if isinstance(registro, dict) else metadata


def _campos(metadata):
    campos = []
    for chave, valor in _resumo(metadata).items():
        if any(parte in str(chave).lower() for parte in _OCULTAR):
            continue
        if isinstance(valor, bool) or valor in (None, "", [], {}):
            continue
        if isinstance(valor, (dict, list)):
            continue
        texto = str(valor)
        campos.append({"campo": str(chave), "valor": texto[:MAX_VALOR]})
        if len(campos) >= MAX_CAMPOS:
            break
    return campos


def _https(url):
    return url if isinstance(url, str) and url.startswith(("https://", "http://")) else ""


def _links(nome_fonte, evidence, metadata):
    """Devolve (pagina_url, dado_url, tipo_do_link_principal)."""
    ext = evidence.external_id or ""
    tecnico = evidence.source_url or ""
    resumo = _resumo(metadata)

    if "Cota Parlamentar" in nome_fonte:
        nota = _https(resumo.get("url_documento"))
        if nota:
            return nota, tecnico, "pagina"
        if ext.startswith("CD-CEAP-TOTAL-"):
            arquivo = _https(resumo.get("arquivo_oficial") or metadata.get("record", {}).get("arquivo_oficial"))
            return "", arquivo or tecnico, "arquivo"
        achou = re.match(r"CD-DESPESA-(\d+)-", ext)
        return (f"https://www.camara.leg.br/deputados/{achou.group(1)}" if achou else ""), tecnico, "pagina"

    if "Proposições" in nome_fonte:
        achou = re.match(r"CD-PROPOSICAO-(\d+)$", ext)
        pagina = f"https://www.camara.leg.br/proposicoesWeb/fichadetramitacao?idProposicao={achou.group(1)}" if achou else ""
        return pagina, tecnico, "pagina" if pagina else "api"

    if "Parlamentares e mandatos" in nome_fonte:
        achou = re.match(r"CD-DEPUTADO-(\d+)-", ext)
        return (f"https://www.camara.leg.br/deputados/{achou.group(1)}" if achou else ""), tecnico, "pagina" if achou else "api"

    if "Senadores" in nome_fonte:
        pagina = _https((resumo.get("IdentificacaoParlamentar") or {}).get("UrlPaginaParlamentar"))
        return pagina, tecnico, "pagina" if pagina else "api"

    if "PNCP" in nome_fonte:
        achou = re.match(r"(\d{14})-\d-0*(\d+)/(\d{4})$", ext)
        if achou:
            cnpj, seq, ano = achou.groups()
            return (
                f"https://pncp.gov.br/app/contratos/{cnpj}/{ano}/{seq}",
                f"https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/contratos/{ano}/{seq}",
                "pagina",
            )
        return "", tecnico, "api"

    if "CEIS" in nome_fonte or "CEAF" in nome_fonte:
        registro = "ceis" if "CEIS" in nome_fonte else "ceaf"
        achou = re.match(r"(?:CEIS|CEAF):(\d+)$", ext)
        pagina = f"https://portaldatransparencia.gov.br/sancoes/{registro}/{achou.group(1)}" if achou else ""
        return pagina, tecnico, "pagina" if pagina else "api"

    if "TSE" in nome_fonte and "Candidaturas" in nome_fonte:
        contexto = metadata.get("source_context") or {}
        return _https(contexto.get("dataset_url")), _https(contexto.get("archive_url")) or tecnico, "arquivo"

    if "IBGE" in nome_fonte:
        achou = re.match(r"MUN:(\d+)$", ext)
        dado = f"https://servicodados.ibge.gov.br/api/v1/localidades/municipios/{achou.group(1)}" if achou else tecnico
        return "", dado, "api"

    if tecnico.endswith(("/api-de-dados/peps",)) or "/api" in tecnico or "api." in tecnico:
        return "", tecnico, "api"
    return tecnico, tecnico, "pagina"


def montar_rastro(evidence):
    metadata = _meta(evidence)
    nome = evidence.source.name
    pagina, dado, tipo = _links(nome, evidence, metadata)
    principal = pagina or dado
    conferido = bool(principal) and any(parte in nome for parte in CONFERIDAS)
    contexto = metadata.get("source_context") or {}
    return {
        "evidencia_id": str(evidence.id),
        "fonte": nome,
        "orgao": evidence.source.publisher,
        "link_principal": principal,
        "tipo_link": tipo if principal else "sem_link",
        "pagina_url": pagina,
        "dado_url": dado,
        "campos": _campos(metadata),
        "arquivo": contexto.get("file_name") or "",
        "linha_no_arquivo": contexto.get("row_number"),
        "coletado_em": evidence.collected_at.isoformat() if evidence.collected_at else None,
        "sha256": evidence.sha256,
        "id_na_fonte": evidence.external_id,
        "conferido": conferido,
        "conferido_em": CONFERIDAS_EM if conferido else None,
        "aviso_conferencia": (
            f"Padrão de link aberto e conferido automaticamente em {CONFERIDAS_EM}." if conferido else
            "Link não conferido automaticamente (o site do órgão bloqueia robôs ou exige chave). Confirme se abre."
        ),
        "aviso": (
            "Link para uma página de leitura do órgão." if tipo == "pagina" and principal else
            "Este link abre dados técnicos (API/arquivo); os campos acima mostram o que está registrado."
            if principal else "A fonte não oferece endereço individual para este registro."
        ),
    }
