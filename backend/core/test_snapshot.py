import gzip
import hashlib
import io
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings


def _sqlite_bytes():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.sqlite3"
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE t (id INTEGER)")
        conn.commit()
        conn.close()
        return path.read_bytes()


class BaixarSnapshotTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.target = Path(self.tmp.name) / "nexo.sqlite3"
        self.raw = _sqlite_bytes()
        self.digest = hashlib.sha256(self.raw).hexdigest()

    def _fake_fetch(self, digest=None, payload=None):
        gz = gzip.compress(payload if payload is not None else self.raw)

        def fetch(url, timeout):
            if url.endswith(".sha256"):
                return io.BytesIO(f"{digest or self.digest}  nexo-snapshot.sqlite3\n".encode())
            return io.BytesIO(gz)
        return fetch

    def _run(self, fetch):
        with override_settings(NEXO_DB_MODE="sqlite", NEXO_SQLITE_PATH=self.target), \
                patch("core.management.commands.baixar_snapshot._fetch", fetch):
            call_command("baixar_snapshot", url="https://x/nexo-snapshot.sqlite3.gz")

    def test_instala_snapshot_com_hash_correto(self):
        self._run(self._fake_fetch())
        self.assertEqual(self.target.read_bytes(), self.raw)

    def test_hash_errado_nao_instala_e_nao_derruba(self):
        self._run(self._fake_fetch(digest="0" * 64))
        self.assertFalse(self.target.exists())

    def test_hash_errado_preserva_arquivo_local(self):
        self.target.write_bytes(b"SQLite format 3\x00antigo")
        self._run(self._fake_fetch(digest="0" * 64))
        self.assertEqual(self.target.read_bytes(), b"SQLite format 3\x00antigo")

    def test_rejeita_arquivo_que_nao_e_sqlite(self):
        bad = b"nao sou sqlite"
        self._run(self._fake_fetch(digest=hashlib.sha256(bad).hexdigest(), payload=bad))
        self.assertFalse(self.target.exists())

    def test_ignora_fora_do_modo_sqlite(self):
        with override_settings(NEXO_DB_MODE="postgres", NEXO_SQLITE_PATH=self.target), \
                patch("core.management.commands.baixar_snapshot._fetch", side_effect=AssertionError("não deveria baixar")):
            call_command("baixar_snapshot")
        self.assertFalse(self.target.exists())


class PrepararSnapshotTests(TestCase):
    def test_reprova_snapshot_vazio(self):
        with self.assertRaises(CommandError):
            call_command("preparar_snapshot", minimo_evidencias=1)
