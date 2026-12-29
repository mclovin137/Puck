# Íris por MCP (opcional)

`aplicar-template-projeto.py <projeto> --com-iris` instala `.mcp.json` na raiz do projeto. Com ele, o Claude Code consulta a Íris, o gateway de IA dos produtos. Decisão e limites no ADR 005 do Puck (`docs/adr/005-iris-por-mcp.md`).

**Não use este MCP para gerar as respostas do produto.** O produto chama `POST /v1/chat/completions` por HTTP; pelo MCP, o texto só chega inteiro, no fim.

| Variável | Valor |
|---|---|
| `IRIS_MCP_TOKEN` | Chave com escopo `mcp:leitura`, fora do repositório. Não reutilize a chave de um produto |

O endereço padrão em `.mcp.json` é fixo em loopback (`http://127.0.0.1:8787/mcp`), sem variável de ambiente para evitar redirecionamento ou envio da chave sem TLS. Fora da máquina local, edite `.mcp.json` explicitamente usando apenas `https://`.

- O Claude Code pede aprovação na primeira vez que abre o projeto.
- Se o projeto já tem `.mcp.json`, o aplicador não o altera: copie o bloco `iris` à mão.
- Sem a Íris no ar, o servidor aparece como desconectado e o restante do fluxo continua.

## Codex

O aplicador não altera o Codex. Acrescente ao `.codex/config.toml` do projeto:

```toml
[mcp_servers.iris]
url = "http://127.0.0.1:8787/mcp"
bearer_token_env_var = "IRIS_MCP_TOKEN"
required = false
default_tools_approval_mode = "prompt"
enabled_tools = ["iris_perfis", "iris_validar_perfil", "iris_simular_rota", "iris_saude", "iris_uso"]
```
