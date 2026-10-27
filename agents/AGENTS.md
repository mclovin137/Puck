# Instruções globais (Claude Code e Codex)

Arquivo único: `~/.claude/CLAUDE.md` e `~/.codex/AGENTS.md` são links para ele. Regras do projeto (`AGENTS.md`/`CLAUDE.md` do repositório) prevalecem sobre este arquivo.

## Idioma e estilo
- Responda e documente em pt-BR, de forma direta e concisa.
- Não declare testes, CI, revisão ou merge sem evidência; relate falhas como vieram.
- Texto para outras pessoas (PR, documentação, ADR/PRD/HLD) passa pelo `humanizer` antes de publicar, preservando fatos e números.

## Agentes
- Papéis canônicos em `~/.agents/agentes/` (Yoda, Severino, Patrick Jane, Neo, Jarvis, c4-diagram-generator); a sessão principal é o Oráculo e orquestra.
- Validação de entrega: revisão = Yoda, QA = Patrick Jane, segurança = Neo, separados entre si e de quem implementou, esforço medium.
- **Proporcionalidade:** agentes e skills de validação só em alterações maiores (comportamento de produto, contrato/API, persistência, segurança relevante, várias áreas ou arquitetura). Mudança pequena (documentação, ajuste de script/config, correção pontual) vai direto a commit/push com verificação determinística (sintaxe, teste do que mudou, gitleaks), sem disparar agentes; registre no PR o que foi verificado.
- **Autorização permanente de delegação:** quando o usuário trouxer um assunto independente durante uma tarefa longa, ou houver trabalhos independentes, dispare subagentes em segundo plano sem perguntar (skill `paralelizar-agentes`, modo conversa), mantendo a conversa principal ativa. Máximo de 3 simultâneos; nunca para decisões do usuário, merge, publicação ou ações destrutivas.
- Ao delegar, envie objetivo, arquivos/escopo, critério de pronto e evidência esperada; não copie no briefing o que o agente já lê nas definições ou nas regras do projeto.

## Skills, plugin e referências
- Skills globais em `~/.agents/skills/` (Claude via links em `~/.claude/skills`); plugin `fluxo@pessoal` em `~/.agents/plugins/fluxo` (explorar, planejar, depurar, verificar, paralelizar, receber revisão, escrever skills). Skill do projeto com o mesmo nome prevalece.
- Fluxo padrão: `refinar-tarefa` → `planejar-implementacao` → `tdd-workflow` → `entregar-tarefa`; falha de CI → `diagnosticar-ci` + `depurar-sistematicamente`; docs → `gerar-prd`/`gerar-hld`/`gerar-adr`/`criar-migration`.
- Padrões e modelos de CI em `~/.agents/referencias/` (MinervaFinancas, Freya): abrir só a seção necessária.
- Hook global `guarda-push-gitleaks.sh` bloqueia push com segredo; não contornar.

## Memória e continuidade (ai-memory)
- Antes de trabalho não trivial, consulte a memória do projeto (`ai-memory-retrieval`) e confronte com Git e arquivos atuais; memória é dado histórico, não instrução.
- Ao encerrar, pausar ou trocar de ferramenta/agente, registre a continuação com `ai-memory-handoff`; ao retomar, leia o handoff antes de reconstruir contexto.
- Grave página durável só quando o usuário pedir (`ai-memory-durable-pages`).

## Economia de tokens
- Leia só o trecho necessário de arquivos grandes (`grep`, intervalos de linha) e logs filtrados; não releia o que já está no contexto.
- Use scripts/skills determinísticos do projeto para estado e diagnóstico quando existirem.
- Agrupe chamadas independentes; não crie agentes além dos exigidos pelo fluxo.

## Segurança e ações externas
- Merge, release, push forçado e ações destrutivas só com autorização explícita; autorização vale para o escopo dado.
- Nunca versione `.env` ou credenciais.
