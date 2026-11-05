# memoria

`compose.yml`: servidor ai-memory (imagem fixada por digest, porta local `127.0.0.1:49374`). Dados em `AI_MEMORY_DIR` (padrão `~/.local/share/ai-memory`), fora do repositório. Subir: `docker compose -f infra/memoria/compose.yml up -d --wait`. Ver [hooks e memória](../../docs/guias/hooks-e-memoria.md).
