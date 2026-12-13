# NEXO — criptografia e restauração de backups

## Por que os backups são criptografados

O repositório é público. Portanto, artefatos do GitHub Actions podem ser baixados por qualquer pessoa com acesso de leitura ao repositório. O workflow passou a criptografar o dump PostgreSQL com GPG antes do upload.

- Chave pública versionada: `ops/nexo-backup-public.asc`
- Fingerprint: `69850ED8BB67B0616EDC347EE412EFCED7113F58`
- Artefato: `nexo-postgres-backup-encrypted-<run_id>`
- Conteúdo: dump PostgreSQL compactado e criptografado (`.gpg`) + `SHA256SUMS`
- Retenção GitHub Actions: 30 dias.
- O workflow remove artefatos antigos de backup que não tenham o prefixo `nexo-postgres-backup-encrypted-`.

## Proteção da chave privada

A chave privada **não está no repositório**. Ela deve ser guardada pelo responsável operacional em um gerenciador de senhas ou mídia offline segura, com cópia de recuperação protegida.

Fingerprint da chave privada correspondente: `69850ED8BB67B0616EDC347EE412EFCED7113F58`.

O arquivo de chave entregue ao operador não possui passphrase inicialmente. Após importá-lo, proteja a chave no chaveiro local e exporte uma cópia protegida:

```bash
gpg --edit-key 69850ED8BB67B0616EDC347EE412EFCED7113F58
# no prompt do GPG, execute:
passwd
save
gpg --armor --export-secret-keys 69850ED8BB67B0616EDC347EE412EFCED7113F58 > nexo-backup-private-protected.asc
```

Apague a cópia original sem proteção depois de confirmar que a cópia protegida pode ser importada. Se a chave privada for perdida, os backups criptografados não poderão ser restaurados. Nunca envie a chave privada ao GitHub, ao Render, ao Neon ou a este repositório.

## Restaurar no Linux/macOS

1. Baixe o artefato criptografado da execução de backup e extraia o ZIP.
2. Importe a chave privada, mantida fora do repositório:

```bash
gpg --import nexo-backup-private.asc
```

3. Verifique o checksum do arquivo criptografado:

```bash
sha256sum -c SHA256SUMS
```

4. Descriptografe e descompacte:

```bash
gpg --output nexo.dump.gz --decrypt nexo.dump.gz.gpg
gunzip nexo.dump.gz
```

5. Primeiro restaure em um banco isolado de validação:

```bash
pg_restore --no-owner --no-acl --dbname="$DATABASE_URL" nexo.dump
```

Só depois de conferir tabelas, contagens e integridade deve-se planejar uma restauração em produção.

## Restaurar no Windows

Com Gpg4win e PostgreSQL Client Tools instalados:

```powershell
gpg --import .\nexo-backup-private.asc
Get-FileHash .\nexo.dump.gz.gpg -Algorithm SHA256
gpg --output .\nexo.dump.gz --decrypt .\nexo.dump.gz.gpg
gzip -d .\nexo.dump.gz
pg_restore --no-owner --no-acl --dbname="$env:DATABASE_URL" .\nexo.dump
```

Compare o hash calculado com a linha correspondente em `SHA256SUMS` antes da descriptografia.

## Limite operacional

A retenção de 30 dias no GitHub não substitui uma cópia de longo prazo em armazenamento privado e independente. A política de retenção externa e os testes periódicos de restauração do Neon hospedado continuam sendo itens de operação.
