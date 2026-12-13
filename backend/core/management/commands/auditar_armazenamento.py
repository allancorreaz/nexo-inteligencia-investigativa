import json

from django.core.management.base import BaseCommand, CommandError
from django.db import connection


class Command(BaseCommand):
    help = (
        "Audita consumo de armazenamento, payloads de evidência e candidatos "
        "a dados de teste. Somente leitura; nunca apaga ou altera registros."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--json",
            action="store_true",
            dest="as_json",
            help="Imprime o relatório em JSON para arquivamento.",
        )

    def handle(self, *args, **options):
        if connection.vendor != "postgresql":
            raise CommandError(
                "A auditoria de produção requer PostgreSQL; nenhum dado foi alterado."
            )

        report = {
            "database": None,
            "tables": [],
            "evidence_payload": {},
            "evidence_by_source": [],
            "stale_ingestion_runs": 0,
            "test_data_candidates": {},
            "read_only": True,
        }

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT current_database(),
                       pg_database_size(current_database()),
                       pg_size_pretty(pg_database_size(current_database()))
                """
            )
            database_name, database_bytes, database_pretty = cursor.fetchone()
            report["database"] = {
                "name": database_name,
                "bytes": database_bytes,
                "pretty": database_pretty,
            }

            cursor.execute(
                """
                SELECT c.relname,
                       pg_total_relation_size(c.oid),
                       pg_size_pretty(pg_total_relation_size(c.oid))
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = current_schema()
                  AND c.relkind IN ('r', 'm')
                  AND c.relname LIKE 'core_%'
                ORDER BY pg_total_relation_size(c.oid) DESC
                """
            )
            report["tables"] = [
                {"table": name, "bytes": size, "pretty": pretty}
                for name, size, pretty in cursor.fetchall()
            ]

            cursor.execute(
                """
                SELECT COUNT(*),
                       COALESCE(SUM(pg_column_size(metadata)), 0),
                       COALESCE(AVG(pg_column_size(metadata)), 0),
                       COALESCE(
                           percentile_cont(0.50) WITHIN GROUP (
                               ORDER BY pg_column_size(metadata)
                           ), 0
                       ),
                       COALESCE(
                           percentile_cont(0.95) WITHIN GROUP (
                               ORDER BY pg_column_size(metadata)
                           ), 0
                       ),
                       COALESCE(MAX(pg_column_size(metadata)), 0)
                FROM core_evidence
                """
            )
            count, total, average, median, p95, maximum = cursor.fetchone()
            report["evidence_payload"] = {
                "count": count,
                "metadata_total_bytes": int(total),
                "metadata_average_bytes": round(float(average), 2),
                "metadata_median_bytes": int(median),
                "metadata_p95_bytes": int(p95),
                "metadata_max_bytes": int(maximum),
            }

            cursor.execute(
                """
                SELECT s.name, COUNT(e.id),
                       COALESCE(SUM(e.byte_size), 0),
                       COALESCE(SUM(pg_column_size(e.metadata)), 0)
                FROM core_source s
                LEFT JOIN core_evidence e ON e.source_id = s.id
                GROUP BY s.id, s.name
                ORDER BY COALESCE(SUM(pg_column_size(e.metadata)), 0) DESC
                """
            )
            report["evidence_by_source"] = [
                {
                    "source": name,
                    "evidence_count": count,
                    "declared_payload_bytes": int(payload_bytes),
                    "metadata_bytes": int(metadata_bytes),
                }
                for name, count, payload_bytes, metadata_bytes in cursor.fetchall()
            ]

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM core_ingestionrun
                WHERE status IN ('pending', 'running')
                  AND COALESCE(started_at, created_at)
                      < NOW() - INTERVAL '2 hours'
                """
            )
            report["stale_ingestion_runs"] = cursor.fetchone()[0]

            cursor.execute(
                """
                SELECT
                    COUNT(*) FILTER (
                        WHERE UPPER(external_id) ~ '(^|[-_])(TEST|TESTE|DEMO|DUMMY|FIXTURE|SYNTHETIC)([-_]|$)'
                    ),
                    COUNT(*) FILTER (
                        WHERE source_id IN (
                            SELECT id FROM core_source
                            WHERE name ~* '(teste|test|demo|sandbox|fixture|synthetic)'
                        )
                    ),
                    COUNT(*) FILTER (
                        WHERE metadata @> '{"test": true}'::jsonb
                           OR metadata @> '{"synthetic": true}'::jsonb
                    )
                FROM core_evidence
                """
            )
            external_id_candidates, source_candidates, metadata_candidates = cursor.fetchone()
            report["test_data_candidates"] = {
                "external_id_marker": external_id_candidates,
                "test_like_source_name": source_candidates,
                "explicit_test_metadata": metadata_candidates,
                "note": (
                    "Indicadores para revisão, não autorização para exclusão. "
                    "Nenhuma linha é apagada por este comando."
                ),
            }

        if options["as_json"]:
            self.stdout.write(json.dumps(report, ensure_ascii=False, indent=2, default=str))
            return

        self.stdout.write(self.style.SUCCESS("Auditoria somente leitura concluída."))
        self.stdout.write(
            f"Banco: {database_name} — {database_pretty} ({database_bytes} bytes)"
        )
        self.stdout.write("\nTabelas maiores:")
        for table in report["tables"][:15]:
            self.stdout.write(f"  {table['table']}: {table['pretty']} ({table['bytes']} bytes)")
        self.stdout.write("\nPayloads de evidência:")
        for key, value in report["evidence_payload"].items():
            self.stdout.write(f"  {key}: {value}")
        self.stdout.write("\nCandidatos a dados de teste (revisar antes de excluir):")
        for key, value in report["test_data_candidates"].items():
            self.stdout.write(f"  {key}: {value}")
        self.stdout.write(f"Execuções pendentes/rodando há mais de 2h: {report['stale_ingestion_runs']}")
