# extras

Scripts de CI opcionais, genéricos, para copiar e adaptar. Não são aplicados automaticamente pelo template.

| Arquivo | Uso |
|---|---|
| `guard-migrations-destrutivas.sh` | Falha se migração SQL pendente tiver `DROP`, `TRUNCATE`, `DELETE FROM` ou troca de tipo (sem bypass) |
| `guard-migrations-destrutivas_test.sh` | Testes do guard (bash puro) |
| `validar-pipeline-local.sh` | `bash -n`, `git diff --check` e `actionlint` antes do push |

Contexto operacional: [playbook SRE](../../../playbooks/playbook-sre.md).
