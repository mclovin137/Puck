# ADR 002 — Plane por MCP oficial com política local

Status: aceita para a decisão D4 (dono, 28/11/2026). Detalhamento de implementação: PR4 da v1.8.0. Dono do desenho: Yoda; revisão de segurança do diff permanece obrigatória.

## Contexto

O [roadmap](../roadmap.md#v180--especificação-até-o-card--status-em-andamento-refinada-em-28112026) separa texto de card no repositório e estado no Plane. A D4 escolheu MCP oficial com script local, sem fachada. O [plano](../plano-fluxo-puck-ia.md#gerir-quadro--fronteira-pr4) descreve a fronteira; o [contrato da CLI](../../agents/scripts/README.md#política-do-quadro) define pacotes e decisões.

## Alternativas e decisão

| Opção | Benefício | Custo/limite |
|---|---|---|
| Gestão manual | Nenhum código de integração | Não entrega o procedimento reutilizável previsto |
| Fachada com credencial e diário | Poderia centralizar transporte e política | Mais código, operação e gestão de credenciais; descartada pela D4 |
| MCP oficial e política local | Reaproveita ferramentas conectadas; validação determinística sem token | Depende de a sessão consultar e respeitar a política |

Adotar a terceira opção, conforme D4. O Oráculo consulta fontes, monta pacote, executa política e chama MCP; Sherlock decide produto, preservando as fronteiras atuais. O script não acessa rede, executa comandos ou mantém estado. Não houve autorização nova de infraestrutura, custo ou instalação.

## Consequências e recuperação

A CLI confere schema, vínculos e independência declarada; não autentica papéis, verifica CI remotamente ou intercepta chamadas. Conta compartilhada e corrida entre leitura e escrita continuam sendo limites. Essa é uma exceção consultiva aceita à regra geral dos gates mecânicos; não reduz os demais gates.

Identidade exata, releitura e suspensão após resultado incerto orientam a reconciliação, sem promessa de transação distribuída. Falta de MCP/capacidade mantém a operação pendente. Testes locais e roteiros de mesa não comprovam integração real; o piloto Rastro continua dependente de requisitos, repositório e provas externas.

Recuperação do código: reverter o PR e, pelo dono, reinstalar a versão anterior. Escritas remotas anteriores exigem reconciliação separada, sem exclusão automática. Rever esta decisão se for necessário impedir bypass, autenticar papéis ou se o MCP não permitir o contrato sem fachada.
