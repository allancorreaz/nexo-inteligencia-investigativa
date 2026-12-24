from django.core.management.base import BaseCommand
from django.db.models import Count
from core.models import EntityIdentifier, PublicWork, WorkSignal
from core.obras import evaluate_work, signal_fingerprint

class Command(BaseCommand):
    help = "Gera sinais explicáveis de obras (revisão humana, não prova de crime)."
    def add_arguments(self, parser):
        parser.add_argument("--limite", type=int, default=5000)
    def handle(self, *args, **options):
        sanctioned = set(EntityIdentifier.objects.filter(identifier_type="cnpj",
            entity__relationships__relationship_type__icontains="sanc").values_list("value", flat=True)[:20000])
        concentration = {(r["agency_cnpj"], r["company_cnpj"]): r["n"] for r in
            PublicWork.objects.exclude(company_cnpj="").values("agency_cnpj", "company_cnpj").annotate(n=Count("id"))}
        created = examined = 0
        for work in PublicWork.objects.all()[:options["limite"]]:
            examined += 1
            for rule_key, title, explanation, points in evaluate_work(
                    work, sanctioned_cnpjs=sanctioned,
                    agency_company_works=concentration.get((work.agency_cnpj, work.company_cnpj), 0)):
                _, was_created = WorkSignal.objects.get_or_create(work=work,
                    fingerprint=signal_fingerprint(work.id, rule_key, explanation),
                    defaults={"rule_key": rule_key, "title": title, "explanation": explanation, "score": points})
                created += int(was_created)
        self.stdout.write(f"Obras analisadas: {examined}. Sinais novos: {created}. Sinal não é prova de crime.")
