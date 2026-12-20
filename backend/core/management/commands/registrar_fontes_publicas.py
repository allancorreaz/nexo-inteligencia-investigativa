from django.core.management.base import BaseCommand

from core.models import Source


SOURCE_CATALOG = (
    {
        "name": "IBGE — Divisão territorial brasileira",
        "publisher": "Instituto Brasileiro de Geografia e Estatística",
        "description": "Unidades da federação, municípios e divisões regionais oficiais.",
        "base_url": "https://servicodados.ibge.gov.br/api/v1/localidades",
        "access_method": "api",
        "expected_frequency": "Revisar periodicamente; coleta sob demanda.",
    },
    {
        "name": "Portal Nacional de Contratações Públicas (PNCP)",
        "publisher": "Governo Federal",
        "description": "Contratos e contratações públicas publicados no PNCP.",
        "base_url": "https://pncp.gov.br/api/consulta/v1",
        "access_method": "api",
        "expected_frequency": "Conforme atualização do PNCP; coleta por intervalo de datas.",
    },
    {
        "name": "Portal da Transparência — Pessoas Expostas Politicamente (PEPs)",
        "publisher": "Controladoria-Geral da União",
        "description": "Classificação pública PEP; não equivale a vínculo funcional atual nem indica irregularidade.",
        "base_url": "https://api.portaldatransparencia.gov.br/api-de-dados/peps",
        "access_method": "api",
        "expected_frequency": "Conforme atualização e limites da CGU.",
    },
    {
        "name": "Portal da Transparência — Servidores do Poder Executivo Federal",
        "publisher": "Controladoria-Geral da União",
        "description": "Vínculos funcionais publicados do Poder Executivo Federal, consultados por órgão SIAPE.",
        "base_url": "https://api.portaldatransparencia.gov.br/api-de-dados/servidores",
        "access_method": "api",
        "expected_frequency": "Conforme atualização e limites da CGU.",
    },
    {
        "name": "Portal da Transparência — CEIS",
        "publisher": "Controladoria-Geral da União",
        "description": "Cadastro Nacional de Empresas Inidôneas e Suspensas.",
        "base_url": "https://api.portaldatransparencia.gov.br/api-de-dados/ceis",
        "access_method": "api",
        "expected_frequency": "Conforme atualização e limites da CGU.",
    },
    {
        "name": "Portal da Transparência — CNEP",
        "publisher": "Controladoria-Geral da União",
        "description": "Cadastro Nacional de Empresas Punidas.",
        "base_url": "https://api.portaldatransparencia.gov.br/api-de-dados/cnep",
        "access_method": "api",
        "expected_frequency": "Conforme atualização e limites da CGU.",
    },
    {
        "name": "Portal da Transparência — CEAF",
        "publisher": "Controladoria-Geral da União",
        "description": "Cadastro de expulsões da administração pública federal.",
        "base_url": "https://api.portaldatransparencia.gov.br/api-de-dados/ceaf",
        "access_method": "api",
        "expected_frequency": "Conforme atualização e limites da CGU.",
    },
    {
        "name": "Portal da Transparência — Cartão corporativo (CPGF)",
        "publisher": "Controladoria-Geral da União",
        "description": "Transações do Cartão de Pagamento do Governo Federal: portador (CPF mascarado como publicado), órgão, estabelecimento, data e valor. Despesa documentada não é indício de irregularidade.",
        "base_url": "https://api.portaldatransparencia.gov.br/api-de-dados/cartoes",
        "access_method": "api",
        "expected_frequency": "Conforme atualização e limites da CGU; coleta por mês de extrato.",
    },
    {
        "name": "Receita Federal — Dados Abertos CNPJ (QSA)",
        "publisher": "Secretaria Especial da Receita Federal do Brasil",
        "description": "Quadro de Sócios e Administradores do Cadastro Nacional da Pessoa Jurídica; importação seletiva por CNPJ-base com CPF e dados de representantes descartados.",
        "base_url": "https://www.gov.br/receitafederal/dados",
        "access_method": "bulk_download",
        "expected_frequency": "Mensal, conforme publicação da Receita Federal.",
    },
    {
        "name": "TCE-RJ — API de Dados Abertos",
        "publisher": "Tribunal de Contas do Estado do Rio de Janeiro",
        "description": "Prestação de contas, compras, contratos, convênios, licitações, obras, pessoal, receitas, despesas, empenhos, dotações, penalidades e transparência dos órgãos e municípios jurisdicionados, conforme dados informados pelas unidades.",
        "base_url": "https://dados.tcerj.tc.br/api/v1",
        "access_method": "api",
        "expected_frequency": "Conforme atualização dos jurisdicionados e do TCE-RJ.",
    },
    {
        "name": "Câmara dos Deputados — Parlamentares e mandatos",
        "publisher": "Câmara dos Deputados",
        "description": "Cadastro oficial de deputados federais por legislatura, partido e UF; identificadores oficiais e mandatos documentados.",
        "base_url": "https://dadosabertos.camara.leg.br/swagger/api.html",
        "access_method": "rest_api",
        "expected_frequency": "Atualização diária pela API oficial.",
    },
    {
        "name": "Câmara dos Deputados — Cota Parlamentar",
        "publisher": "Câmara dos Deputados",
        "description": "Despesas da Cota para Exercício da Atividade Parlamentar, com CPF de fornecedores PF descartado e CNPJ PJ preservado.",
        "base_url": "https://dadosabertos.camara.leg.br/swagger/api.html",
        "access_method": "rest_api",
        "expected_frequency": "Atualização diária pela API oficial.",
    },
    {
        "name": "Câmara dos Deputados — Proposições",
        "publisher": "Câmara dos Deputados",
        "description": "Proposições legislativas de autoria de deputados federais, com identificadores oficiais e evidências de autoria.",
        "base_url": "https://dadosabertos.camara.leg.br/swagger/api.html",
        "access_method": "rest_api",
        "expected_frequency": "Atualização diária pela API oficial.",
    },
    {
        "name": "TSE — Prestação de Contas Eleitorais — receitas",
        "publisher": "Tribunal Superior Eleitoral — ASEPA",
        "description": "Receitas declaradas por candidaturas em prestações de contas eleitorais, com identificação pública de doadores PJ e descarte de CPF.",
        "base_url": "https://dadosabertos.tse.jus.br/group/prestacao-de-contas-eleitorais",
        "access_method": "bulk_download",
        "expected_frequency": "Por eleição; atualização conforme geração dos arquivos do SPCE.",
    },
    {
        "name": "TSE — Prestação de Contas Eleitorais — despesas-contratadas",
        "publisher": "Tribunal Superior Eleitoral — ASEPA",
        "description": "Despesas contratadas por candidaturas em prestações de contas eleitorais, com identificação pública de fornecedores PJ e descarte de CPF.",
        "base_url": "https://dadosabertos.tse.jus.br/group/prestacao-de-contas-eleitorais",
        "access_method": "bulk_download",
        "expected_frequency": "Por eleição; atualização conforme geração dos arquivos do SPCE.",
    },
    {
        "name": "TSE — Prestação de Contas Eleitorais — despesas-pagas",
        "publisher": "Tribunal Superior Eleitoral — ASEPA",
        "description": "Despesas pagas por candidaturas em prestações de contas eleitorais, com identificação pública de fornecedores PJ e descarte de CPF.",
        "base_url": "https://dadosabertos.tse.jus.br/group/prestacao-de-contas-eleitorais",
        "access_method": "bulk_download",
        "expected_frequency": "Por eleição; atualização conforme geração dos arquivos do SPCE.",
    },
    {
        "name": "TSE — Dados Abertos de Candidaturas",
        "publisher": "Tribunal Superior Eleitoral",
        "description": "Candidaturas, cargos disputados, partidos e resultados eleitorais publicados pelo TSE.",
        "base_url": "https://dadosabertos.tse.jus.br/",
        "access_method": "bulk_download",
        "expected_frequency": "Conforme publicação/atualização dos arquivos oficiais.",
    },
    {
        "name": "Senado Federal — Senadores em exercício",
        "publisher": "Senado Federal",
        "description": "Senadores em exercício, partido, UF e mandato, da API oficial de Dados Abertos Legislativos.",
        "base_url": "https://legis.senado.leg.br/dadosabertos",
        "access_method": "rest_api",
        "expected_frequency": "Atualização diária pela API oficial; coleta semanal basta.",
    },
    {
        "name": "Presidência da República — Executivo federal (Planalto)",
        "publisher": "Presidência da República",
        "description": "Presidente, Vice-Presidente e Ministros de Estado conforme página oficial do Planalto (gov.br), sem chave.",
        "base_url": "https://www.gov.br/planalto/pt-br/conheca-a-presidencia/ministros-e-ministras",
        "access_method": "official_page",
        "expected_frequency": "Revisar mensalmente; ministros mudam por nomeação.",
    },
    {
        "name": "Supremo Tribunal Federal — Composição (ministros)",
        "publisher": "Supremo Tribunal Federal",
        "description": "Ministros do STF em exercício conforme página institucional oficial; cadastro revisado (portal bloqueia acesso automatizado).",
        "base_url": "https://portal.stf.jus.br/institucional/ministros/",
        "access_method": "official_page",
        "expected_frequency": "Revisar a cada posse/aposentadoria; conferência mensal.",
    },
    {
        "name": "TSE — Partidos políticos registrados",
        "publisher": "Tribunal Superior Eleitoral",
        "description": "Partidos registrados no TSE: sigla, nome, deferimento, presidente nacional e número de legenda; cadastro revisado (portal bloqueia acesso automatizado).",
        "base_url": "https://www.tse.jus.br/partidos/partidos-registrados-no-tse",
        "access_method": "official_page",
        "expected_frequency": "Revisar a cada registro/fusão; conferência mensal.",
    },
    {
        "name": "Tesouro Nacional — SICONFI (entes declarantes)",
        "publisher": "Secretaria do Tesouro Nacional",
        "description": "Entes federados declarantes do SICONFI (União, estados, DF e municípios), base para RREO/RGF/DCA.",
        "base_url": "https://apidatalake.tesouro.gov.br/ords/siconfi/tt",
        "access_method": "rest_api",
        "expected_frequency": "Conforme atualização do Tesouro; coleta mensal basta.",
    },
)


class Command(BaseCommand):
    help = "Registra no catálogo NEXO as fontes públicas para as quais há conectores implementados."

    def handle(self, *args, **options):
        created = 0
        existing = 0
        for item in SOURCE_CATALOG:
            _, was_created = Source.objects.get_or_create(
                name=item["name"],
                defaults={
                    **item,
                    "status": Source.Status.PREPARATION,
                    "terms_reviewed": False,
                },
            )
            created += int(was_created)
            existing += int(not was_created)

        self.stdout.write(self.style.SUCCESS(
            f"Catálogo de fontes concluído: {created} cadastradas; {existing} já existentes; "
            f"{len(SOURCE_CATALOG)} no catálogo."
        ))