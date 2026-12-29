---
date: 2026-12-24
status: proposta
---
# ADR 005 — Íris em serviço à parte, ligada ao Puck por MCP

## Contexto

O dono decidiu em 24/12/2026 que a Íris, gateway de IA dos produtos (Horatio, Ariel, Miranda, Juno), fica em repositório e serviço próprios. Falta definir como o Puck a usa durante o desenvolvimento.

Há dois usos diferentes. O **produto** pede uma resposta para o usuário final e precisa recebê-la aos poucos. O **agente** consulta configuração e medições: quais perfis existem, se um YAML é válido, por que um modelo foi escolhido e quanto se gastou.

O Puck manteve um gateway local em `infra/gateway` (LiteLLM, etapa G1) para scripts e Codex na máquina de desenvolvimento, usando apenas modelos locais. Ele não tinha perfis por produto, chave por cliente, prazo total nem resposta de reserva, e ficava restrito a `127.0.0.1`. Em 24/12/2026 o dono pediu para consolidar em um gateway só; o LiteLLM local foi retirado em seguida (#224).

## Prova

Teste de 24/12/2026 com um servidor descartável em Go (SDK oficial `go-sdk` v1.9.1, HTTP com streaming) e modelo falso que gera dez trechos em 500 ms, na mesma máquina:

| Medida | MCP | HTTP com streaming |
|---|---|---|
| Primeiro texto | 504 ms, só no fim | 51 ms |
| Consulta sem modelo | p50 0,13 ms; p99 0,62 ms | não medido |

- Sem chave, com chave errada e com chave de produto, a conexão foi recusada.
- Erro de ferramenta voltou ao agente como resultado, sem derrubar a sessão.
- O Claude Code 2.1.358 conectou com a chave certa e mostrou HTTP 401 com a errada.
- Codex não foi testado. A prova inicial cobriu o protocolo com servidor descartável; a validação ponta a ponta no Claude Code e Codex contra a Íris real com Ollama segue pendente (IR2).

Na especificação do MCP, o servidor pode enviar notificações de progresso, mas o resultado da ferramenta chega em uma resposta final.

## Opções consideradas

- **MCP para tudo:** uma conexão só, mas o usuário do Horatio veria o texto apenas no fim, e cada produto precisaria de um cliente MCP.
- **HTTP para tudo:** o agente teria de montar chamadas no shell, sem lista de ferramentas nem aprovação por ferramenta.
- **HTTP para o produto e MCP para o agente:** duas entradas no mesmo serviço, com chaves separadas.

## Proposta

Adotar a terceira opção. O MCP da Íris oferece só leitura:

| Ferramenta | Entrada | Saída |
|---|---|---|
| `iris_perfis` | nenhuma | perfis, versão, prazo e se os dados podem sair |
| `iris_validar_perfil` | YAML do perfil | válido ou lista de erros, sem gravar |
| `iris_simular_rota` | perfil e tamanho estimado | modelo escolhido e por que os outros saíram, sem chamar modelo |
| `iris_saude` | nenhuma | estado dos modelos, disjuntores e filas |
| `iris_uso` | perfil e período | pedidos, tokens, custo, aprovação e tamanho da amostra |

- **Mudança de perfil** é feita por PR no repositório da Íris, não por ferramenta.
- **Texto de pedidos e respostas** nunca aparece no MCP.
- **Chave** com escopo `mcp:leitura`, em `IRIS_MCP_TOKEN`; a chave de produto não abre o MCP, nem o contrário.
- **Adesão por projeto** com `--com-iris`. Nada entra na configuração global.
- **Um gateway só:** a Íris passa a atender também o desenvolvimento local, com os apelidos `puck/local` e `puck/leve` como perfis que proíbem saída de dados. `infra/gateway`, `gateway-config.py` e seus testes saem do Puck depois que a Íris passar nos mesmos casos. Fica de fora o formato da Anthropic (`/v1/messages`), sem consumidor. O Codex só aceita provedores com a Responses API e já fala direto com o Ollama.
- **Fronteira com a proxy Puck IA:** ela delega trabalho a outros agentes; a Íris atende produtos. São servidores separados.

## Consequências e revisão

O fluxo do Puck funciona sem a Íris. Papéis restritos não ganham acesso neste ADR: a allowlist nominal depende de revisão do Neo. Nomes de perfil e motivos de rota entram no contexto do agente como dado, não como instrução.

A retirada de `infra/gateway` (#224) pode ser revertida caso seja preciso voltar temporariamente ao LiteLLM local.

Recuperação da conexão: apagar o bloco `iris` do `.mcp.json` e revogar a chave.

Rever se o MCP passar a entregar texto parcial de ferramentas de forma padronizada, se surgir necessidade de escrita pelo agente ou se a proxy Puck IA absorver o gateway.
