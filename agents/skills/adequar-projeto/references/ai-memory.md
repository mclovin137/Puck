# ai-memory na adequação de um projeto

Configurar o escopo do projeto faz parte do pedido de adequação. Não reinstalar infraestrutura global nem ampliar privilégios por inferência. Não guardar credenciais no marcador ou no Git.

## Identidade e marcador

1. Procurar o `.ai-memory.toml` mais próximo do checkout. Se houver `workspace` e `project`, preservar os valores e o servidor conhecido; confrontar com o remoto/contrato local. Arquivo com identidade de outro produto é conflito material para a configuração dependente, não autorização de migrar/purgar memória. Preservar mudanças e não sobrescrever campos desconhecidos.
2. Sem marcador, resolver o projeto pelo caminho completo do remoto `upstream`, depois `origin`, normalizado sem host (`github.com/acme/api` → `acme-api`). Só usar basename se não houver remoto válido. Reutilizar workspace explícito da instalação/usuário; na ausência, usar `default` e registrar essa escolha. Não adivinhar nomes pela última resposta do servidor.
3. Criar marcador mínimo em TOML válido, com os valores resolvidos, por exemplo (valores ilustrativos, não copiar literalmente):

```toml
workspace = "default"
project = "acme-api"
```

Usar `ai-memory project init` se o CLI instalado e o modo interativo forem adequados; conferir `--help` local. Não inventar flags. `server = "perfil"` só é usado quando o perfil já existe e seu destino foi conferido; não cadastrar endpoint, usuário ou token novo para fazer a configuração parecer concluída. O marcador pode ser versionado apenas se não contiver dados privados e isso fizer parte do escopo; não incluir arquivo local preexistente por acidente.

## Conexão, roteamento e captura

- Preferir o MCP ai-memory já conectado e as skills de retrieval/durable-pages/handoff para o objetivo correspondente. Cliente que encaminha o session id real pode usar o escopo automático atual. Cliente estático informa `workspace` e `project` juntos em cada chamada do projeto; não usar o último projeto ativo do servidor.
- Verificar conexão/escopo por consulta curta e não destrutiva. Com CLI existente, `ai-memory status --json` verifica runtime e `ai-memory doctor --workspace <workspace> --project <project> --json` verifica captura/integração; executar no checkout correto. `status` não comprova sozinho captura do projeto ou publicação de páginas.
- Servidor/skills/CLI indisponíveis: registrar o marcador criado/preservado, o que não foi testado e o próximo passo. Não alegar conexão nem importação. Continuar a governança que puder ser verificada por Git/arquivos.
- Conferir se Claude/Codex usam a instalação e hooks globais existentes. Configuração de projeto não autoriza `setup --yes`, instalação de hooks, troca de servidor, concessão de acesso, migração/purge, backfill de conversas ou alteração global em massa. Se isso for realmente necessário e não estiver autorizado, preparar diagnóstico/ação concreta e limitar o trabalho dependente.
- Não executar `move`, `purge`, `backfill --force` nem trocar identidade para reaproveitar acervo de outro projeto. Preservar grants e restrições de acesso; não torná-lo aberto para contornar erro de permissão.

## Conhecimento e evidência

Ler somente contexto útil, confrontado com fontes aceitas. Regras/decisões duráveis e handoff são registrados quando solicitados ou autorizados no escopo, usando a skill correspondente; não copiar todas as conversas, logs ou acervos externos. Preferir notas curtas com origem/SHA e ponteiros a contratos, inventário e comandos. Escrita só é declarada após leitura de conferência; marcador válido não equivale a memória sincronizada.

Saída na tarefa/PR: identidade resolvida, marcador preservado/criado, cliente/servidor e captura efetivamente verificados, páginas realmente escritas quando houver e limitações. Relatar nomes de escopo somente quando apropriado ao destino do relatório; jamais incluir segredo ou conversa privada.
