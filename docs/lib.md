# Bibliotecas e ferramentas do config-ia

Inventário do repositório de configuração. Os scripts Python próprios usam somente biblioteca padrão; não há dependências pip/npm de runtime declaradas para eles. Versões abaixo de CLIs são as observadas na verificação local de 04/11/2026, não pins universais. Cada consumidor mantém seu próprio docs/lib.md conferido nos respectivos manifests/lockfiles.

## Runtime próprio e serviços gerenciados

| Componente | Versão/fonte | Finalidade | Estado |
| --- | --- | --- | --- |
| `Python` / stdlib (`sqlite3`, `ast`, `json`, `tomllib`, `zoneinfo`, `unittest`) | Python >= 3.11; local 3.14.4 | Coleta, validação e análise determinísticas | Em uso; sem pacote pip externo |
| `SQLite` | stdlib sqlite3 / distribuição Python | Métricas locais fora do Git | Em uso; não é serviço externo |
| `Bash`, `Git`, `rsync`, `jq`, `flock`, `systemd` | Pacotes do host; Git local 2.53.0 | Instalação e sincronização local, timers e locks | Ferramentas do ambiente |
| `ai-memory` | `akitaonrails/ai-memory:3.1.0` com digest em infra/memoria/compose.yml | Memória compartilhada existente | Serviço local configurado; disponibilidade não presumida |

## CLIs e CI

| Ferramenta | Versão/fonte | Finalidade | Estado |
| --- | --- | --- | --- |
| `Codex CLI` | Local 0.166.0; configuração clientes/codex/config.toml | Clientes e análise semanal Luna/medium | Em uso dentro da assinatura existente |
| `Claude Code` | Local 2.1.318; clientes/claude/settings.json | Cliente e agentes | Em uso dentro da assinatura existente |
| `GitHub CLI` (`gh`) | Local 2.46.0 | Metadados e publicação autorizada de PR | Em uso; autenticação fora do repositório |
| `gitleaks` | 8.30.1; configuração agents/hooks/gitleaks.toml | Verificação de segredos e guarda de push | Em uso; sem autocorreção |
| `fluxo` | 1.2.1; manifestos .claude-plugin/.codex-plugin | Skills compartilhadas | Plugin local; herda conteúdo obra/superpowers e licença indicada no plugin |
| GitHub Actions | SHAs nas definições dos workflows | Jobs determinísticos e artefatos | Fonte de versão: arquivos .github/workflows; permissões por job |
| `agent-browser` | CLI do host; skill de descoberta | Conferência visual do SVG quando solicitada | Ferramenta opcional, não dependência dos coletores/CI |

## Conteúdo de referência

Skills, playbooks e snapshots mantêm proveniência/licença em seus arquivos. Referência não é dependência de runtime nem obrigação do projeto consumidor. O arch-fitness-review `a07ea4184b431308d6379ec5df2f5245b8590c63` (MIT) foi examinado; o pacote Node e a interpretação por LLM não foram instalados. A abordagem base→head é adaptada por código próprio determinístico, com cobertura declarada. Pipelines Freya são referência seletiva; não importam Go, Flutter, GCP, segredos ou autorização de deploy.

Mudança de dependência atualiza este inventário na mesma PR; manifests/lockfiles e digests são fonte de versão. Não listar pacote planejado como usado nem copiar toda transitividade do lockfile para prosa.
