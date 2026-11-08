# gateway

Gateway de IA local do Puck: um endpoint em `127.0.0.1:4000` que recebe chamadas em formato OpenAI (`/v1/chat/completions`) ou Anthropic (`/v1/messages`), aplica a política de `gateway.toml` e encaminha ao modelo. Motor: LiteLLM `1.106.2`, imagem fixada por digest.

**Etapa atual: G1, só modelos locais (Ollama).** API paga é recusada pelo validador até a etapa de orçamento (G5). O modo padrão do Claude Code e do Codex continua sendo a assinatura, sem gateway.

| Arquivo | Conteúdo |
|---|---|
| `gateway.toml` | Política: provedores (só loopback), modelos e aliases `puck/*`. Sem segredos |
| `compose.yml` | Motor em Docker, rede do host com bind em `127.0.0.1`, hardening como o `infra/memoria` |

## Uso

```bash
ollama pull qwen2.5-coder:7b                                        # ou o modelo de gateway.toml
python3 agents/scripts/gateway-config.py chave                      # ~/.config/puck-gateway/gateway.env (600)
python3 agents/scripts/gateway-config.py gerar                      # ~/.config/puck-gateway/config.yaml (600)
docker compose -f infra/gateway/compose.yml up -d --wait
python3 agents/scripts/gateway-config.py smoke                      # 1 token em puck/local + recusas
```

Clientes chamam um alias (`puck/local`, `puck/leve`) com a chave local em `Authorization: Bearer` (OpenAI) ou `x-api-key` (Anthropic). `puck/local` nunca sai da máquina. Desligar: `docker compose -f infra/gateway/compose.yml down`.

## O que o validador garante

- Só provedores em loopback (`127.0.0.0/8`, `::1`, `localhost`); remoto é recusado.
- `apis_pagas` só aceita `false`.
- Segredo nunca no TOML: provedor com chave usa `chave_env` (nome da variável).
- Config gerada com `turn_off_message_logging` (metadados sim, conteúdo nunca) e `master_key` lida do ambiente.
- Ordem do alias = reserva: o 2º e o 3º modelo viram fallback do 1º.

## Comportamentos conferidos (LiteLLM 1.106.2 via pip, backend Ollama falso)

| Caso | Resultado |
|---|---|
| Sem chave / chave errada | Recusado sem chegar ao modelo, mas com **500 / 400**, não 401 (sem banco, o LiteLLM tenta validar chave virtual) |
| Modelo fora dos aliases | 400 |
| Alias com 1º modelo fora do ar | Fallback para o próximo (~3 s com 1 retry) |
| Streaming `/v1/chat/completions` e `/v1/messages` | Funcionam |
| Texto do prompt nos logs do motor | Ausente |
| Overhead do gateway (backend local, aquecido) | ~20 ms |

O `compose.yml` não foi executado no ambiente de desenvolvimento desta etapa (sem Docker); rode o smoke após o primeiro `up`.

## Limites conhecidos

- **Claude Code só com modelos Claude.** A Anthropic não suporta Claude Code roteado para modelos não-Claude por gateway; `puck/local` serve a scripts e ao Codex, não ao Claude Code.
- Política por nível de tarefa, registro no SQLite do `monitor-tokens` e perfis de cliente entram nas etapas G2 a G4. Arquitetura completa no documento do projeto (gateway de IA, v0.2).
