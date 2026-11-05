---
name: mapear-codebase
description: Use ao chegar num repositório desconhecido ou antes de refatoração/migração ampla — gera, em modo somente leitura, um mapa curto de funcionalidades, entradas, arquitetura observada, integrações, stack, testes e lacunas.
---

# mapear-codebase

Somente leitura: não altere arquivos nem rode comandos com efeito. Primeiro consulte a memória do projeto; se já existir mapa recente, atualize só o que mudou.

1. **Inventário barato:** `git ls-files` agrupado por pasta, manifests (pom, package.json, go.mod…), README, AGENTS.md/CLAUDE.md, CI e compose. Não abra arquivos grandes inteiros.
2. **Entradas:** endpoints, consumidores, jobs, CLIs e telas — com arquivo:linha.
3. **Arquitetura observada:** módulos, camadas e direção de dependências; compare com `padroes-backend` e ADRs; marque o que é decidido vs. só observado.
4. **Integrações e dados:** bancos, filas, APIs externas, segredos esperados (nomes, nunca valores).
5. **Testes e qualidade:** tipos de teste, como rodar, gates de CI, cobertura por fluxo conhecida.
6. **Lacunas e riscos:** `❓ LACUNA` para o que não dá para afirmar.

Saída: um resumo de até ~80 linhas (tabelas curtas). Salve-o na memória do projeto (`ai-memory-durable-pages`, quando o usuário pedir) ou no documento indicado, para que próximas sessões não precisem remapear. Procedimento completo de referência: `~/.agents/referencias/doadores/minervafinancas/skill-mapear-codebase.md`.
