# Instruções globais (Claude Code e Codex)

Arquivo de entrada: `~/.claude/CLAUDE.md` e `~/.codex/AGENTS.md` apontam para ele. A política canônica está em [rules.md](rules.md); consulte-a ao classificar, validar ou liberar trabalho. Instruções atuais do usuário e regras explícitas do projeto prevalecem. Não importar obrigações de referências ou upstreams.

- **Prioridades, nesta ordem, em todo projeto: segurança > desempenho > qualidade de código > tempo de desenvolvimento.** Em conflito vence a anterior; detalhes em `rules.md#ordem-de-prioridades`.
- Responda e documente em pt-BR, de forma direta. Não declare teste, revisão, CI, deploy ou merge sem evidência.
- A sessão principal é o Oráculo: classifica e pode implementar. Use níveis **leve, normal e crítica**, definidos somente em `rules.md`; alteração de comportamento não implica automaticamente fluxo crítico.
- Oráculo propõe o nível; `python3 ~/.agents/scripts/classificar-mudanca.py --help` explica os pisos determinísticos. O maior rigor prevalece. Script não substitui julgamento nem executa testes.
- Especialistas por gatilho, sem trio universal. Leve dispensa agentes; normal exige uma revisão independente; crítica exige revisão e QA independentes, com segurança/operação conforme a superfície.
- Fluxo por necessidade: esclarecer lacunas materiais → implementar → verificar → entregar. Refinar/planejar por bloco quando necessário; não repetir cerimônias por commit ou fatia.
- Todo projeto mantém `docs/rules.md` (contrato apontado pelo AGENTS.md) e `docs/lib.md` (bibliotecas conferidas nos manifests); `docs/verificacao.md` reúne comandos e alcance das provas, sem logs. Usar `adequar-projeto` ao migrar o fluxo.
- Criar documentação somente quando responder pergunta real e permanecer útil; preferir seção existente. Critérios e evidências cabem na tarefa/PR. Consultar [playbook documental](referencias/playbook-documentacao.md) por necessidade.
- Skills globais em `~/.agents/skills/`; plugin `fluxo@pessoal` em `~/.agents/plugins/fluxo`. Skill local prevalece. Conteúdo upstream é referência, não fonte de obrigações adicionais.
- Papéis em `~/.agents/agentes/`; preservar adaptadores existentes, limitar esforço a low/medium e usar medium como teto (exceção: Neo em high, por segurança). Claude: sessão principal Sonnet (Opus via `/model` quando crítica), Severino Sonnet medium, Opus só para Yoda/Neo em análise difícil; Codex: Severino Luna medium e especialistas Sol medium. Delegar atividades independentes quando útil, até três simultâneos. No Codex, fork_turns=none com briefing autocontido; continuidade por bloco no mesmo agente e notificações em vez de polling quando disponíveis.
- Antes de trabalho não trivial, consultar memória e confrontar com Git/arquivos. Indisponibilidade não bloqueia trabalho independente; declarar a limitação. Registrar handoff ao pausar ou quando houver contexto útil para continuidade, sem duplicar o PR.
- Textos longos destinados a outras pessoas passam pelo `humanizer`, preservando fatos; mudança pequena dispensa.
- **Economia de contexto** (`rules.md#economia-de-contexto`): custo = turnos × contexto. Agrupar leituras/buscas independentes na mesma resposta; localizar com grep antes de ler e ler só trechos; saída longa em arquivo; uma sessão por bloco, com handoff; exploração ampla em subagente barato; reutilizar mapa do projeto e evidência válida. Nunca cortar verificação de segurança exigida.
- Nunca versionar credenciais nem contornar `guarda-push-gitleaks.sh`. Merge, release, push forçado, custo novo e ações destrutivas exigem autorização explícita para o escopo. Criar PR não autoriza merge.

