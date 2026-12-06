# Reuso do Puck IA no roadmap do Puck

Consulta de 27/11/2026 sobre o `origin/dev` do Puck IA, commit `101ca1d` (26/11). A `main` de lá está em `424259f` (15/11) e não foi usada.

**Alcance:** inventário dos módulos de `scripts/` e `src/puck_ia/` por docstring e funções públicas, títulos dos Markdown fora de `docs/diagramas/`, e leitura de trechos das peças abaixo. Não houve leitura linha a linha de todo o código, nem leitura dos testes e diagramas. Nenhum teste ou script do Puck IA foi executado. "Portar" é recomendação, não prova de que a peça funciona no Puck.

**Legenda:** *portar* = copiar com ajuste pequeno; *adaptar* = reaproveitar o contrato e reescrever parte; *referência* = só a ideia; *fica* = pertence à proxy.

## Por item do roadmap

| Item | Peça no Puck IA (linhas) | Veredito | O que serve e o que falta |
|---|---|---|---|
| T-155 | `scripts/rodar_linha_base.py` (204), `scripts/validar_evals.py` (94), `docs/evidencias/evals/` | portar | Roda caso com o agente dono e avaliador cego; a skill `rodar-evals` do Puck ainda não tem scripts. Só usa a CLI do Claude; chamadas consomem assinatura. Caminhos e dataset precisam ser parametrizados |
| T-155, v1.6.0 (T2 e T7) | `scripts/acervo.py` (574), `verificar_acervo_ci.py` | portar | Subcomandos `verificar`, `ler`, `buscar`, `inicio`, os mesmos que o hook vai liberar. Lock e caminhos aprovados são específicos do Puck IA |
| T-155 | `referencias_pdf.py` e `_referencias_pdf_worker.py` | adaptar | Leitura de PDF não confiável em `bwrap`. Não resolve a extração do PDF Livros |
| T-155 | `backup_acervo.py` (grande, 892), `instalar_backup_diario.py`, `instalar_hook_acervo.py`, `visoes_acervo.py` | referência | Operação do vault; continua onde o vault é mantido |
| v1.6.0, paridade Codex | `testar_escrita_isolada.py` (554), `plano-teste-escrita-isolada.md` | referência | Prova de 21/11: Claude passou nas seis; no Codex a alteração pedida não aconteceu. Não comprova que o Codex respeita escopo ao escrever |
| v1.7.0 `validar-plano.py`, reserva de arquivos | `src/puck_ia/plano.py` (315) | adaptar | Caminhos proibidos que falham fechado, dependências sem ciclo, escritores sem sobreposição, tetos e hash do plano. Usa `pydantic`: decidir a dependência ou reescrever com a biblioteca padrão |
| v1.7.0 gates e tentativas | `tree_digest.py` (120), `git_state.py` (154) | portar / adaptar | Prova de que tentativa falha não escreveu nada; commit e estado da árvore por execução (o segundo exige `bwrap`) |
| v1.7.0 `fluxo.py` | `orquestracao/` (LangGraph), `router/fallback.py` | referência | Regra de não repetir etapa de resultado incerto nem escrita parcial. Sem trazer LangGraph |
| v1.7.0 `injetar-classificacao` | `router/classify.py` (23), `config/rotas.yaml` | referência | Piso de risco que o proposto só sobe, já coberto por `classificar-mudanca.py`; rotas são da proxy |
| v1.8.0 `escrever-card` | `.agents/skills/escrever-card/`, `docs/padrao-cards.md` | portar | Promoção já prevista no plano. Remover caminhos, IDs e fachada específicos do Puck IA |
| v1.8.0 `gerir-quadro`, `validar-card.py`, rastreabilidade | `gestao.py` e `plane_*.py` (cerca de 2 mil) | adaptar | Política (quem executa não aprova, concluir exige CI do SHA), contratos de QA, vínculo card, branch e PR, texto de card tratado como dado. Em 24/11 os testes usavam Plane falso, sem contrato real |
| v1.9.0 perfil e versão fixada | `router/profile.py` (49), `router/template.py` | adaptar | Perfil só aperta; template fixado por commit; hash da composição. Usa `pydantic` e YAML |
| v1.9.0 `gate-obrigatorio` e CI | `verificar_resultado_testes.py`, `ci-completa.yml` (job de gate), `.github/actions/verificar` | adaptar | Reprova teste pulado e exige provas nomeadas no JUnit. O limite de 30 arquivos já está no template do Puck |
| v1.9.0 repositório privado sem proteção | `verificar_merges_pr.py` (151), `historico-merges.yml`, ADR 014 | portar | Controle detectivo; não impede push direto |
| v1.10.0 evals em regressão | os mesmos da T-155 | portar | Falta o modo de regressão que bloqueia |
| v1.10.0 ambiente efêmero e pentest | `preparar_validacao.py` (416), `security/ferramentas.json` | adaptar | Imagens fixadas por digest e allowlist. O ZAP consta como não executado; conferir sobreposição com `templates/ci/pentest` |
| v1.10.0 `registrar-turno` e orçamento | `usage.py`, `token_report.py`, `pricing.py`, `config/papeis.yaml` | referência | Classes de overhead por papel; o Puck já tem `monitor-tokens.py` |
| v2.0.0 proxy | `api`, `service`, `storage`, `execution`, `cli`, `session_auth`, `router/`, `telemetry*`, `langfuse*`, `web/` | fica | O Puck consome por MCP |

Não localizei no inventário equivalente para `validar-prd.py`, `verificar-visual.py`, carga, `validar-estabilidade` nem o hook de orçamento de sessão.

## Plane (quadro) e documentação

Referência principal: `docs/arquitetura/integracao-plane.md` do Puck IA (seções 5, 10 a 14). Nenhuma skill, hook ou template do Puck cita Plane ou Kanban hoje.

| O que aproveitar | Onde está no Puck IA | Como usar no Puck |
|---|---|---|
| Modelo de configuração | `config/gestao.yaml.exemplo` | Virar template: conexão, workspace, projeto e um UUID por estado; token só em variável de ambiente. Não copiar o `gestao.yaml` real |
| Estados do quadro | Planejado, Refinando, Pronto para iniciar, Implementado, Testado, Entregue, Bloqueado, Cancelado | Estados padrão da `gerir-quadro`; seção 5 traz a equivalência com o workflow do Plane |
| Quem faz o quê | Matriz da seção 5 | Sherlock cuida de escopo e conclusão, Patrick Jane do QA, executor anexa evidência; merge no Git não conclui card |
| Padrão e modelo de card | `docs/padrao-cards.md`, `.agents/skills/escrever-card/` | Base da `escrever-card` e do `validar-card.py` |
| Skill por operação | Seção 10 | `refinar-tarefa` cria e move; `planejar-testes` e `tdd-workflow` registram QA; `entregar-tarefa` registra evidência; `fechar-versao` organiza versão e notas |
| Rastreio Git | Seção 11, `plane_rastreio.py` | Branch `tipo/CHAVE-N-descricao` e título `[CHAVE-N]` |
| CI para o quadro | Seção 12, `plane_notificador.py` | O módulo existe; o workflow que o chama não existia na data do documento |
| Segurança | Seções 5 e 10 | Texto de card é dado não confiável; com conta compartilhada, o papel no comentário não prova autoria; o executor de inferência não recebe token |
| Documentação | `.puck-documentacao.json`, tabela "Quais skills ajudam" | As skills já são do Puck: `documentar-projeto`, `gerar-prd`, `gerar-hld`, `gerar-adr`, `planejar-testes`, `padrao-visual`, `humanizer`. Falta ligar cada uma à parte do card |

**Estado da prova:** a matriz da seção 14, de 24/11, marca os critérios como provados só com Plane simulado, parciais ou pendentes. Há cards migrados no Plane (a T-155 foi lida em 27/11 pelo MCP do Plane), o que não comprova o funcionamento da fachada. Reconferir no refinamento.

**Decisão D4 aceita em 28/11/2026:** `gerir-quadro` usa MCP oficial e política local, sem portar fachada/diário/credencial do Puck IA ([ADR 002](../adr/002-plane-mcp-e-politica-local.md)). Os contratos do doador serviram como referência; o script do PR4 é implementação própria. Autoria, evidência e reconciliação dependem da consulta conduzida pelo Oráculo, não de um bloqueio técnico do transporte. Revisão do Neo sobre o diff e conferência das capacidades reais precedem escrita por agente; testes locais não comprovam o MCP.

## Ordem sugerida

1. `validar_evals.py` e `rodar_linha_base.py`: destravam a medição da T-155 e antecipam parte da v1.10.0.
2. `acervo.py`: dá aos papéis restritos o leitor que a v1.6.0 pressupõe, quando o projeto tiver acervo.
3. `plano.py` e `tree_digest.py`, no refinamento da v1.7.0.
4. Demais peças no refinamento de cada versão, com testes portados junto e revisão do Neo em hook, permissão, CI e execução de código.
