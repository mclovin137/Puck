# workflows

| Arquivo | Quando roda | Função |
|---|---|---|
| `ci-rapida.yml` | PRs de implementação (para `dev`) | Segredos e sintaxe |
| `ci.yml` | PR de versão `dev → main` | Code, security, test e architecture review com `gate` |
| `metricas-fluxo.yml` | Agendado/manual | Métricas de eficiência do fluxo |

Atualização diária de Actions: [`../dependabot.yml`](../dependabot.yml).

Modelos para projetos consumidores em [`agents/templates/ci/`](../../agents/templates/ci/README.md).
