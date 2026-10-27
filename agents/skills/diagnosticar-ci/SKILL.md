---
name: diagnosticar-ci
description: Use quando um check de CI (GitHub Actions) falhar em PR ou branch — extrai em uma chamada os jobs/steps reprovados e as linhas de falha relevantes, sem ler o log inteiro.
---

# diagnosticar-ci

```bash
python3 ~/.agents/skills/diagnosticar-ci/diagnosticar_ci.py <PR|run-id> [--repo dono/repo] [--contexto 25] [--ignorar REGEX]
```

- Aceita número de PR (usa o head atual) ou ID de run. Mostra cada run reprovada com SHA, job e step, e os blocos de falha (Playwright, Maven/Surefire, JUnit, pytest, Vitest/Jest, Go, `##[error]`), com contexto limitado.
- `--ignorar` remove ruído conhecido (ex.: falhas injetadas de propósito pelos testes).
- O log completo fica salvo em arquivo temporário indicado na saída, para leitura pontual (`grep`/`sed -n`) se precisar.
- Compare com a última run verde do mesmo PR (o script informa) para separar regressão de intermitência; só o diff entre os SHAs explica a mudança.

Depois do diagnóstico, siga `depurar-sistematicamente`. Não declare intermitência sem evidência (mesmo teste falhando com diff irrelevante entre SHAs).
