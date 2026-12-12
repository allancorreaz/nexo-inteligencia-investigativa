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
