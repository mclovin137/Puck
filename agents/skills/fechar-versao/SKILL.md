---
name: fechar-versao
description: Use ao concluir um item do roadmap (versão) — PR de virada dev → main com CI completa, revisão e QA combinadas do bloco inteiro desde a última tag, pentest e operação por superfície, notas (CHANGELOG), roadmap e tag a cada merge na main, por autorização permanente do dono; release e deploy só com autorização explícita.
---

# Fechar versão

Aplicar [rules.md](../../rules.md#fluxo-por-versão-ci-em-todo-pr-revisão-no-fechamento). É aqui, e não em cada PR, que acontece a revisão de qualidade e segurança por agentes. Regras locais do projeto prevalecem.

1. **Delimitar o bloco.** Item do roadmap (`docs/roadmap.md`) e critérios de aceite; última tag (`git describe --tags --abbrev=0`, ou a raiz do repositório na primeira versão); `git diff --stat <tag>..main` e lista de PRs integrados. Diff em dois tempos: o `--stat` decide o que ler; o patch completo só nos arquivos de risco.
2. **Provas mecânicas (CI completa).** Confirmar que todas as tasks da versão (até 10) estão concluídas em `dev`. Abrir o PR de promoção `dev → main`: ele dispara a CI completa (code/security/test/architecture review e gate); aplicar a label `pentest` (pelo dono) quando a versão tocar interface web ou autenticação. Gate verde no SHA candidato; `metricas-fluxo` da janela da versão. Não reexecutar localmente o que a CI provou no mesmo SHA; falha de CI vai para `diagnosticar-ci`.
3. **Uma rodada combinada de revisão e QA** por um agente independente de quem implementou, com briefing curto: item, aceite, `--stat`, arquivos de risco, SHA e relatório da CI.
   - Superfície de segurança (autorização, entrada/saída, segredos, dependências, hooks, CI, config de agentes): o revisor é o **Neo** (`security-audit`).
   - Interface web ou autenticação alterada: **Mr. Robot** roda o pentest (`pentest`), com triagem do Neo.
   - Superfície de desempenho (consulta, ORM, concorrência, chamada externa, cache, fila, migração em tabela grande): **Patrick Jane** (evidência e orçamento de latência) ou **Jarvis** (capacidade e operação) aplica `performance-audit`.
   - Documentação de desenho tocada pelo bloco (HLD, ADR, PRD, `docs/rules.md`): o revisor confere a divergência entre documento e código **só nos documentos que o diff toca** (drift), sem varrer todos. Divergência que contradiz o contrato é bloqueante; as demais viram pendência do próximo item.
   - Operação, migração ou publicação: **Jarvis** confere recuperação e checks operacionais.
   - Sem essas superfícies: Yoda (estrutura) ou Patrick Jane (testes), um só.
   - Resposta: veredito, bloqueantes e médios com arquivo:linha; baixos numa linha.
   - Revisor que falhou ou não respondeu conta como **não executado**, nunca como "sem achados"; tratar achados conforme `receber-revisao` (contestar com evidência, escalar o que depende de contexto externo).
4. **Corrigir no bloco.** Bloqueantes e médios em PRs da própria versão, com CI. A segunda rodada (a última) verifica só o delta. Baixos viram pendência do próximo item do roadmap. Sem resolução após duas rodadas: parar e levar ao usuário.
5. **Notas, roadmap e tag (sempre, a cada merge na `main`).** Autorização permanente do dono (08/11/2026): são parte de fechar a versão e não pedem nova confirmação. Versão: item do roadmap = MINOR; hotfix = PATCH; quebra de compatibilidade = MAJOR, salvo política local; merge na `main` sem item de roadmap (documentação, ajuste, dependência) = PATCH.
   - **Antes do merge, no PR de promoção:** entrada `## vX.Y.Z — AAAA-MM-DD` no `CHANGELOG.md` (modelo em `templates/docs/CHANGELOG.md`: o que mudou para o usuário, riscos e limites reais, migrações e recuperação, pendências; curta) e status do item no roadmap (`docs/roadmap.md`) de `em revisão` para `lançado`, com a versão. Projeto sem esses arquivos: criá-los a partir dos modelos.
   - **Depois que qualquer PR for mesclado na `main` (promoção `dev → main`, hotfix ou atualização crítica de dependência) e a CI da `main` estiver verde, sem pedir autorização:** o workflow `tag-versao.yml` cria a tag sozinho (versão = primeira entrada do `CHANGELOG.md`; sem entrada nova, PATCH seguinte); conferir com `git ls-remote --tags origin`. Projeto sem esse workflow: tag anotada `vX.Y.Z` no commit de merge da `main`, com a entrada do CHANGELOG como mensagem, e `git push origin vX.Y.Z`. Todo merge na `main` ganha tag; nunca antes do merge; CI reprovada ou merge revertido: sem tag e status do roadmap volta para `em revisão`.
   - **Limites:** se o projeto tiver workflow disparado por tag (`grep -rn 'tags:' .github/workflows`), o push da tag aciona deploy: pedir a autorização de deploy antes de enviar a tag. GitHub Release, publicação e deploy continuam exigindo autorização explícita.
6. **Registrar resultado** para o Ultron (`monitor-tokens.py --registrar-resultado --tarefa <versão> ...`) e fechar o quadro da tarefa (`contexto-tarefa.py encerrar <id> --registrar ...`).

Não fazer: revisão por agente em cada PR da versão (salvo a exceção de segurança); repetir rodada por achado baixo; declarar versão revisada sem parecer real; criar tag antes do merge ou sem CHANGELOG e roadmap atualizados; publicar ou consumir `main` como se fosse versão.
