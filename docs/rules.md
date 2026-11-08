# Regras do projeto Puck

O contrato canônico deste repositório é [agents/rules.md](../agents/rules.md), que também fornece as regras globais instaladas no Claude e Codex. Este arquivo é a entrada padrão docs/rules.md; não duplica o corpo da política. Alterações de governança acontecem na fonte canônica e seus adaptadores/consumidores pertinentes.

**Prioridades: segurança > desempenho > qualidade de código > tempo de desenvolvimento** ([detalhes](../agents/rules.md#ordem-de-prioridades)). Mudança em hooks, sincronização, permissões, agentes ou regras é **crítica** neste repositório: exige revisão de segurança (Neo) e QA independentes, e chega a `main` só por PR. Atenção: `main` não tem proteção de branch aplicada pelo GitHub (plano atual), então a rotina diária só faz `fetch`, roda de cópia instalada e nunca executa nem instala código do repositório; integrar (`pull --ff-only`) e `manutencao/instalar.sh` são manuais, após conferir o que entrou.

Aplicar níveis leve, normal e crítica; revisão/QA independentes pelo risco; teto medium (Neo e Mr. Robot em high); segurança e autorização preservadas. Modelos, agentes, skills, sincronização e Ultron seguem esse contrato. Configurações e métricas locais não autorizam merge, publicação de dados privados ou contratação de serviço.

[Inventário de bibliotecas](lib.md) e [comandos de verificação](verificacao.md) completam os arquivos padrão. Nenhum resultado de teste, custo ou economia é presumido por existir documentação.
