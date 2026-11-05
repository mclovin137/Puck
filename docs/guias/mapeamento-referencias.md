# Mapeamento de `agents/referencias/`

Histórico da migração: a pasta `agents/referencias/` foi removida. Pode ser apagado quando deixar de ser útil.

| Origem (em `referencias/`) | Destino ou decisão |
|---|---|
| `README.md` (índice) | Removido; substituído por `agents/playbooks/README.md` |
| `playbook-documentacao.md` | `agents/playbooks/playbook-documentacao.md` (sem referência ao projeto doador) |
| `doadores/*/playbooks/playbook-documentacao.md` | Removido (duplicata) |
| `doadores/minervafinancas/playbooks/playbook-backend.md` | `agents/playbooks/playbook-backend.md` (exemplos neutralizados) |
| `doadores/minervafinancas/playbooks/playbook-database.md` | `agents/playbooks/playbook-database.md` |
| `doadores/minervafinancas/playbooks/playbook-security.md` e `doadores/freya/playbooks/playbook-security.md` | Uma versão: `agents/playbooks/playbook-security.md` (base genérica + §22 de rotação e risco aceito; seções específicas de produto descartadas) |
| `doadores/freya/playbooks/playbook-sre.md` | Reescrito genérico em `agents/playbooks/playbook-sre.md` (pipeline, expand-contract, rollback, RPO/RTO) |
| `doadores/freya/ci/scripts/guard-migrations-destrutivas.sh` e `_test.sh` | `agents/templates/ci/extras/` (adaptados, sem nomes de projeto) |
| `doadores/minervafinancas/ci/validar-pipeline-local.sh` | `agents/templates/ci/extras/validar-pipeline-local.sh` (versão genérica) |
| `doadores/freya/ci/dependency-audit.yml` | Removido: coberto por `agents/templates/ci/dependencias/` |
| `doadores/freya/ci/classificar-task.yml` e `scripts/classificar-task*.sh` | Removido: coberto por `agents/scripts/classificar-mudanca.py` |
| `doadores/freya/ci/{app-ci,backend-ci,cd-production,e2e,export-clinico,rollback}.yml` | Removido: específicos de stack/produto; rollback e CD descritos no playbook SRE |
| `doadores/minervafinancas/ci/{review,testes-e2e,testes-integracao,validar-template}.yml` | Removido: duplicam `agents/templates/ci/ci.yml` ou são específicos do produto |
| `doadores/freya/pre-push-gitleaks.sh` | Removido: duplicata de `agents/hooks/guarda-push-gitleaks.sh` |
| `doadores/minervafinancas/skill-api-design.md`, `skill-error-handling.md` | `agents/skills/padroes-backend/references/` |
| `doadores/minervafinancas/skill-security-scan.md` | `agents/skills/security-audit/references/superficies-agentes.md` (condensado) |
| `doadores/minervafinancas/skill-mapear-codebase.md` | Removido: coberto pela skill `mapear-codebase` |
| `doadores/minervafinancas/skill-auditar-dependencias.md` | Removido: coberto por `agents/templates/ci/dependencias/` |
| `doadores/freya/skills/auditoria.md` | Removido: coberto pela skill `pr-audit` |
| `doadores/freya/skills/{coding-standards,docker-patterns,fluxo-git,postgres-patterns}.md` | Removido: genéricos ou cobertos por `playbook-database.md` e regras de Git do `rules.md` |
| `doadores/freya/skills/lgpd.md` | Removido: específico de domínio e jurisdição |
| `doadores/*/README.md` | Removido |
