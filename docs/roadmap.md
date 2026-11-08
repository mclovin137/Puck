# Roadmap

Cada bloco é uma **versão** com **até 10 tasks**, entregue numa sprint sem data e fechada com a skill `fechar-versao`. A ordem das versões é a prioridade; reordenar é decisão do dono.

## v1.0.0 — fluxo por versão e revisão estilo EGM · status: lançado

- **Objetivo e aceite:** fluxo `dev` → `main`, agentes e skills, interação/artefato/revisão. Aceite: CI completa verde e promoção mesclada (#32).

## v1.1.0 — tag automática · status: em revisão

- **Objetivo e aceite:** toda integração na `main` gera tag sem autorização; aceite: `tag-versao.yml` com permissões mínimas, verificação em `verificar-config.py` e teste.
- **Superfícies de risco:** CI e permissões (rodada curta do Neo).

Status da versão: `planejado` → `em andamento` → `em revisão` (PR `dev` → `main`) → `lançado`. Pendências baixas viram task da próxima versão.
