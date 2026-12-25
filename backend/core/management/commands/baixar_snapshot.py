"""Baixa o snapshot SQLite público gerado pelo GitHub Actions.

Fluxo do modo econômico: o GitHub Actions coleta as fontes oficiais, gera um
arquivo SQLite compactado e o publica como asset de release. Na inicialização,
o servidor baixa esse arquivo, confere o SHA-256 e o instala no caminho
``NEXO_SQLITE_PATH``. Se o download falhar e já houver um arquivo local, ele é
mantido; sem arquivo algum, o servidor inicia com banco vazio (modo degradado).
"""
import gzip
import hashlib
import os
import shutil
import tempfile
import urllib.request
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

DEFAULT_URL = (
    "https://github.com/allancorreaz/nexo-inteligencia-investigativa/"
    "releases/download/snapshot-latest/nexo-snapshot.sqlite3.gz"
)
USER_AGENT = "nexo-snapshot-downloader/1.0"


def _fetch(url, timeout):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 - URL vem de configuração do operador


class Command(BaseCommand):
    help = "Baixa e instala o snapshot SQLite (verifica SHA-256). Não faz nada fora do modo sqlite."

    def add_arguments(self, parser):
        parser.add_argument("--url", default=os.getenv("NEXO_SNAPSHOT_URL", DEFAULT_URL))
        parser.add_argument("--timeout", type=int, default=int(os.getenv("NEXO_SNAPSHOT_TIMEOUT", "120")))
        parser.add_argument("--forcar", action="store_true", help="Roda mesmo fora do modo sqlite.")

    def handle(self, *args, **options):
        if settings.NEXO_DB_MODE != "sqlite" and not options["forcar"]:
            self.stdout.write("NEXO_DB_MODE não é 'sqlite'; nada a baixar.")
            return
        target = Path(settings.NEXO_SQLITE_PATH)
        target.parent.mkdir(parents=True, exist_ok=True)
        url, timeout = options["url"], options["timeout"]
        try:
            expected = self._expected_hash(url, timeout)
            installed = self._download(url, target, expected, timeout)
        except Exception as exc:  # rede/arquivo corrompido não pode derrubar o servidor
            if target.exists():
                self.stderr.write(self.style.WARNING(f"Snapshot não atualizado ({exc}); mantendo o arquivo local existente."))
                return
            self.stderr.write(self.style.WARNING(f"Snapshot indisponível ({exc}); iniciando com banco vazio (modo degradado)."))
            return
        self.stdout.write(self.style.SUCCESS(f"Snapshot instalado em {target} ({installed / 1048576:.1f} MB, sha256 conferido)."))

    def _expected_hash(self, url, timeout):
        with _fetch(url.removesuffix(".gz") + ".sha256", timeout) as response:
            text = response.read(4096).decode("ascii", "replace").strip()
        digest = text.split()[0].lower() if text else ""
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise CommandError("Arquivo .sha256 inválido.")
        return digest

    def _download(self, url, target, expected, timeout):
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            raw = Path(tmp) / "snapshot.sqlite3"
            sha = hashlib.sha256()
            with _fetch(url, timeout) as response, gzip.GzipFile(fileobj=response) as stream, raw.open("wb") as out:
                while chunk := stream.read(1 << 20):
                    sha.update(chunk)
                    out.write(chunk)
            if sha.hexdigest() != expected:
                raise CommandError("SHA-256 do snapshot não confere; arquivo descartado.")
            with raw.open("rb") as handle:
                if handle.read(16) != b"SQLite format 3\x00":
                    raise CommandError("O arquivo baixado não é um banco SQLite.")
            for suffix in ("-wal", "-shm"):
                Path(str(target) + suffix).unlink(missing_ok=True)
            shutil.move(str(raw), str(target))
            return target.stat().st_size
