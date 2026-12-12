# memoria

`compose.yml`: servidor ai-memory (imagem fixada por digest, porta local `127.0.0.1:49374`). Dados em `AI_MEMORY_DIR` (padrão `~/.local/share/ai-memory`), fora do repositório. Subir: `docker compose -f infra/memoria/compose.yml up -d --wait`. Ver [hooks e memória](../../docs/guias/hooks-e-memoria.md).

## Provedor de LLM da consolidação (v1.16.0, M3)

Decisão do dono de 12/12/2026: a consolidação da memória roda no servidor, com um provedor de LLM. É **custo novo** (chamadas à API do provedor) e uma **chave nova**, que nunca entra no repositório.

1. Crie o arquivo de ambiente do host (fora do repositório) e restrinja a leitura:

   ```bash
   mkdir -p ~/.config/ai-memory
   install -m 600 /dev/null ~/.config/ai-memory/env
   chmod 600 ~/.config/ai-memory/env
   ```

2. Preencha com o provedor, o modelo e a chave (exemplo com a Anthropic; troque `<sua-chave>` pela chave real só nesse arquivo):

   ```text
   AI_MEMORY_LLM_PROVIDER=anthropic
   AI_MEMORY_LLM_MODEL=<modelo de baixo custo>
   ANTHROPIC_API_KEY=<sua-chave>
   AI_MEMORY_CONSOLIDATE_ON_SESSION_END=true
   ```

   Outro caminho: `AI_MEMORY_ENV_FILE=/caminho/env docker compose ...`. Sem o arquivo o compose sobe como antes, sem LLM.

3. Recrie o contêiner: `docker compose -f infra/memoria/compose.yml up -d --wait`.

Com o provedor, o servidor consolida no PreCompact e sob demanda (`memory_consolidate`); no fim da sessão, só com `AI_MEMORY_CONSOLIDATE_ON_SESSION_END=true`, que vem desligada por padrão (documentação do ai-memory v3.1.0, `docs/design-decisions.md`). Defina um teto de custo mensal no painel do provedor. Revisão do Neo antes de ligar (credencial no host e saída de rede para a API).
