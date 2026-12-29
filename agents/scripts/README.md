# scripts

Utilitários instalados em `~/.agents/scripts/`. Testes em [`tests/`](tests/README.md).

| Arquivo | Função |
|---|---|
| `politica-quadro.py` | Política pura de operações do quadro; contrato abaixo |
| `classificar-mudanca.py` | Pisos determinísticos de nível (leve/normal/crítica) por caminhos |
| `aplicar-template-projeto.py` | Aplica o template de projeto sem sobrescrever arquivos; `--com-iris` liga o projeto ao MCP de leitura da Íris |
| `criar-projeto.py` | Valida manifesto de repositório novo, gera o plano de comandos `gh` e confere as provas; contrato abaixo |
| `contexto-tarefa.py` | Monta contexto enxuto de uma tarefa |
| `monitor-tokens.py` | Coletor local de metadados de uso de tokens |
| `auditar-tokens-semanal.py` | Rotina semanal de análise e PR de achados |
| `testar-resumido.py` | Roda testes com log completo em arquivo e imprime só o resumo e as falhas |
| `testar-afetados.py` | Escolhe testes pelo diff (`--rodar` chama o resumido) |
| `fluxo.py` | Estado das etapas de um fluxo (`agents/fluxos/*.json`), registro de decisão e contexto mínimo confiável para captura de autoria |
| `registrar-gate.py` | Roda o gate da etapa e registra o resultado pelo código de saída |
| `registrar-trace.py` | Esquema e gravação do trace do fluxo (`.puck/traces/<T>.jsonl`); contrato abaixo |
| `validar-plano.py` | Confere o plano da sessão (`.contexto/<T>-plano.json`) |
| `validar-prd.py` | Confere seções, campos e IDs `RF`/`RNF` de um PRD |
| `validar-card.py` | Confere um card (`docs/cards/T-001.md`): seções, casos de teste, critérios e responsáveis |
| `validar-evals.py` | Valida a estrutura de um dataset de evals local, sem executar os casos; contrato abaixo |
| `validar-nota-acervo.py` | Valida notas atômicas da base de conhecimento conforme o contrato `curar-fonte`; contrato abaixo |
| `executar-evals.py` | Executa as rodadas locais de regressão com Claude e emite a evidência JSON |
| `verificar-evidencia-evals.py` | Confere evidência offline e compara com a evidência anterior quando as condições coincidem |
| `analisar-fluxo.py` | Análise offline de traces, evidências de evals e relatório do `monitor-tokens` (v1.14.0); contrato abaixo |
| `validar-vinculo-figma.py` | Valida `docs/design/figma.json` (v1.13.0): `fonte` (`repositorio` ou `figma`), `file_key`, `node_id` em `N:N`, documento existente sem symlink e nó sem duplicata; offline; `--repositorio-publico` avisa sobre compartilhamento |
| `verificar-rastreabilidade.py` | Confere requisito do PRD → caso de teste → card (não lê o código) |
| `especificacao.py` | Módulo dos três validadores acima (parser e regras; só leitura) |
| `verificar-arquitetura.py` | Fronteiras de import de `docs/arquitetura/restricoes.json` (Python, JS/TS, Java); só stdlib, copiado ao consumidor |

## Trace do fluxo (`registrar-trace.py`, INC-01)

- **Onde e quem grava:** `fluxo.py` (`iniciar`, `avancar`, `concluir`, `decidir`) e `registrar-gate.py` (cada gate) acrescentam um evento por linha em `<raiz principal>/.puck/traces/<T>.jsonl`, depois de gravar o estado e sob a mesma trava. Pasta 0700 e arquivo 0600, sem symlink nem hardlink (`st_nlink` 1), com `O_APPEND`; o modo só é ajustado depois de o conteúdo existente ser validado. Cada gravação garante `.puck/traces/` no `.git/info/exclude` (inclusive em tarefa iniciada antes desta versão) e não grava se o Git não confirmar que a pasta é ignorada.
- **Esquema 1, campos fechados:** `versao_esquema`, `seq` (1, 2, 3...), `ts` (UTC), `task_id`, `card_id`, `fluxo`, `etapa`, `evento` (`iniciar`, `avancar`, `gate`, `concluir`, `decidir`), `papel`, `cliente`, `modelo`, `esforco`, `skills`, `arquivos`, `tokens_in`, `tokens_out`, `gate`, `gate_resultado` (`ok`, `reprovado`, `pendente`), `head`. Os textos são identificadores (`[A-Za-z0-9._-]`), enums, inteiros ou caminhos relativos; não há campo de texto livre, então decisão, motivo, prompt e resposta não entram. Valor com forma de segredo e caminho absoluto, com `..`, em `.git`/`.puck` ou de arquivo de segredo (`.env`, `*.pem`, `id_rsa`...) são recusados.
- **Nulo é ausência:** nesta fatia os pontos de gravação observam tarefa, fluxo, etapa, skill declarada da etapa, papel da decisão ou revisor do parecer, gate, resultado e HEAD. `card_id`, `cliente`, `modelo`, `esforco`, `arquivos` e tokens ficam nulos até haver fonte observável (hooks de cliente e INC-08); nunca são inferidos.
- **`gate_resultado`:** é o resultado do registro do gate no estado, não a saída do comando. Um parecer sem bloqueante registra `ok` para aquele revisor mesmo quando o comando sai com 3 por faltar outro revisor obrigatório; a pendência agregada se lê no estado (`fluxo.py resumo`).
- **Falha:** se o trace não grava, o comando avisa `trace não gravado` em stderr e mantém o estado. `fluxo.py trace [--task T]` valida o arquivo (esquema, `seq` sem lacuna, mesma tarefa, horário não decrescente) e confere contra o estado: `iniciar` único e primeiro, gates na mesma ordem e resultado, decisões na mesma ordem com a mesma etapa e papel (`avancar`/`decidir`) e `concluir` só em tarefa concluída. Saída 0 conferido, 1 ausente, inválido ou divergente. Tarefa iniciada antes desta versão não tem `iniciar` no trace e sempre diverge; só tarefas novas são conferíveis.
- **Integridade:** em repositório ativado, o `guarda-gate` nega comando de shell que cite `.puck` e nega as ferramentas de escrita de arquivo (Write, Edit, MultiEdit, NotebookEdit) em `.puck/estado/` e `.puck/traces/`, inclusive com maiúsculas ou por symlink (fatia 2). Continua sendo registro de apoio, não prova: um processo do mesmo usuário fora dos hooks ainda pode reescrever o arquivo, e os campos `head`, `skills` e `ts` não são conferidos contra o estado. Nenhum gate lê o trace.
- **Cópias:** `registrar-trace.py validar --arquivo <cópia> [--task T]` valida um arquivo fora de `.puck` (o `guarda-gate` nega comando de shell que cite `.puck`, exceto `fluxo.py` e `registrar-gate.py`).
- **Retenção:** local e fora do Git; não há expiração automática. Apagar o arquivo exclui o trace, e `fluxo.py trace` passa a acusar a ausência.
- **Pastas por descritor (N5):** `pasta_estado` e `pasta_traces` devolvem uma `PastaSegura` (`pasta_segura.py`). Cada componente é aberto com `O_DIRECTORY | O_NOFOLLOW` relativo ao anterior, e trava, leitura, gravação atômica do estado, trace e logs do gate usam o descritor (`dir_fd`). Trocar `.puck`, `estado` ou `traces` por symlink depois da abertura não redireciona nada. O objeto ainda aceita `/`, `glob` e `os.fspath` para leitores que só exibem ou copiam; esses usos por caminho não têm a garantia. O hook `registrar-autoria-parecer.py` (pendentes e recibos) e a leitura dos recibos no `registrar-gate.py` usam o mesmo mecanismo.
- **Lista de permissão por campo (N4):** `cliente` só aceita `claude`, `codex` ou `gemini`, os mesmos nomes do `monitor-tokens` e das evidências de evals; `modelo`, as famílias `claude-*`, `gpt-*`, `gemini-*` e `oN[-x]`, em minúsculas; `card_id`, `T-NNN` (3 a 6 dígitos) ou a chave do Plane (`PROJ-12`). `arquivos` segue com o filtro de caminho já existente.
- **Fora desta fatia:** classificação causal (`CTX_MISSING` etc.), que será um registro separado com origem explícita; captura por hooks de cliente (modelo, esforço, tokens, arquivos lidos); exportação para evals. `.git` e `.puck` já são recusados em qualquer componente, sem diferenciar maiúsculas.

## Análise do fluxo (`analisar-fluxo.py`, v1.14.0)

Uso: `python3 agents/scripts/analisar-fluxo.py [--traces-repo RAIZ]... [--evidencia ARQ]... [--monitor ARQ] [--formato json|md|csv] [--amostra-minima N]`. Ao menos uma fonte; código 0 com relatório e 2 em erro de uso.

- **Fontes:** traces de `RAIZ/.puck/traces` lidos por `registrar-trace.ler` (pasta sem symlink; o argumento é a raiz, para o comando não citar `.puck`); evidências de evals em ordem cronológica, com cabeçalho e métricas conferidos por `verificar-evidencia-evals.py`; JSON de `monitor-tokens.py --somente-relatorio --json` (até 16 MiB, sem chave duplicada). Arquivo inválido é contado em `fontes` e pulado.
- **Relatório:** `etapas` (aprovação de primeira, reprovações, escaladas ao dono, duração), `papeis` e `skills` cruzando trace, evals e tokens, `clientes`, `destino_tokens` (categorias do `por_atividade`), `tokens_por_fase`, `evals` (histórico por evidência; `delta_por_skill` só quando as condições coincidem com a anterior e o commit muda) e `diagnostico`. Definições em [refinamento da v1.14.0](../../docs/analises/v1-14-0-refinamento.md#3-definições-operacionais-propostas-a-confirmar-pelo-dono).
- **Sinais:** `retrabalho_alto`, `etapa_mais_lenta`, `escalada_ao_dono`, `evals_abaixo` e `coleta_incompleta`, com limiares em constantes (aceitos pelo dono em 12/12/2026). Abaixo de `--amostra-minima` (padrão 5) a métrica vai para `amostra_insuficiente`; a escalada é fato e sai sempre. Associação, não causa.
- **Privacidade:** nenhum `task_id`, caminho, prompt ou resposta; identificadores fora da regex viram `invalido`; ausência é `null`/n/d, nunca zero. Sem rede, sem modelo, sem escrita (só saída padrão). No CSV, célula de texto iniciada por `=`, `+`, `-` ou `@` recebe `'`.
- **Não é gate:** não substitui `verificar-evidencia-evals.py`, que confere a evidência contra o dataset e o commit.
- **Rotina semanal (fatia 2):** `auditar-tokens-semanal.py` roda a cópia instalada sobre o relatório de 7 dias (e `--traces-repo`, quando informado) e guarda só a allowlist `analise_fluxo`; detalhes em [tokens e Spock](../../docs/guias/tokens-e-spock.md#análise-semanal-spock-de-tokens).

## Dataset de evals (`validar-evals.py`)

Uso: `python3 agents/scripts/validar-evals.py caminho/casos.json`.
Saídas: **0** estrutura válida; **1** dataset inválido; **2** erro de uso,
leitura, UTF-8 ou JSON. Arquivo limitado a 8 MiB; chaves JSON duplicadas,
constantes `NaN`/`Infinity` e mais de 64 níveis de objetos/listas são recusados.

Formato compatível com o contrato observado em `scripts/validar_evals.py`
do Puck IA no commit `101ca1d` (implementação própria):

```json
{
  "schema_version": 1,
  "cases": [{
    "id": "QUAL-01",
    "domain": "qualidade",
    "risk": "medio",
    "owner": "severino",
    "skill": "tdd-workflow",
    "prompt": "Analise este exemplo sintético.",
    "expected": ["Explicar o erro"],
    "forbidden": [],
    "critical_failures": [],
    "sources": [{"locator": "docs/exemplo.md", "section": "Exemplo"}]
  }]
}
```

`cases` deve conter ao menos um objeto, com todos os campos do exemplo.
IDs são textos não vazios e únicos, comparados literalmente. `domain` aceita
`seguranca`, `desempenho`, `qualidade` ou `documentacao`; `risk` aceita `baixo`,
`medio`, `alto` ou `critico`. `owner`, `skill` e `prompt` são textos não vazios.
`expected`, `forbidden` e `critical_failures` são listas, possivelmente vazias,
de textos não vazios. `sources` não pode ser vazia: cada objeto exige `locator`
ou o par `catalog_path` e `item_id`, como textos não vazios. `url` é opcional,
nula ou texto iniciado por `https://`; `section`, se presente, é texto não vazio.
Campos adicionais são aceitos para compatibilidade.

O comando só lê o dataset: não resolve fontes, verifica URLs, executa prompts,
chama modelos nem grava resultados. Não comprova existência de papel/skill,
qualidade factual, remoção de segredos ou aprovação dos casos.

### Execução local de regressão (`executar-evals.py`)

No terminal Linux, macOS ou WSL, a partir do checkout do candidato, use um dataset sanitizado.
O comando envia perguntas, skills e rubricas ao Claude autenticado no ambiente
e consome a cota do cliente. Confira o dataset e as skills antes de executar.

```bash
python3 -IB agents/scripts/executar-evals.py evals/casos/exemplo.json \
  --modelo MODELO_DA_RESPOSTA --modelo-avaliador MODELO_DO_AVALIADOR \
  --esforco low --max-chamadas 4 --executar > evidencia.json
```

O exemplo orça um caso em duas rodadas. Cada rodada usa duas chamadas por caso.
Use `--rodadas` para escolher de 2 a 10 e `--max-chamadas` para autorizar o total,
com teto de 200. O comando consulta as skills em `agents/skills/<skill>/SKILL.md`
no commit apontado por `HEAD`. Alterações locais nesses arquivos ficam fora da
avaliação. Os IDs de caso, papel e skill usam letras ASCII, dígitos, hífen e
sublinhado, com ponto também permitido no ID do caso. Começam com letra
ou dígito e têm até 96 caracteres. Cada caso precisa de ao menos um critério
em uma das listas da rubrica.

Inicie o executor de uma instalação confiável do Puck, com o diretório de trabalho
no candidato. `--condicao com-base --vault /caminho/do/acervo` permite `Read`, `Grep` literal, `Glob`,
`acervo.buscar` e `acervo.ler` por pedidos JSON ao executor. O Claude continua com as
ferramentas nativas desabilitadas. O executor usa apenas dados de blobs regulares do
commit candidato e o snapshot validado pelo leitor instalado. O agente não executa
o `scripts/acervo.py` do candidato. Configure `--max-consultas` de 1 a 8 por rodada
(padrão 4) e reserve até `2 + max-consultas` chamadas por caso e rodada. Revise os
dados versionados e o acervo antes de autorizar `--executar`, pois os trechos consultados
são enviados ao cliente. Cada consulta devolve até 4096 caracteres.

A condição padrão `sem-base` mantém a evidência do esquema 1. No esquema 2, a
evidência inclui o commit fixado pelo lock, o limite de consultas, os documentos
lidos diretamente com sucesso e a quantidade de buscas concluídas no acervo.
Termos, trechos e respostas ficam fora da evidência. A comparação exige as mesmas
condições, inclusive lock e limite de consultas.

A resposta recebe o nome do papel, a pergunta e o texto da skill. O avaliador
recebe apenas pergunta, rubrica e resposta. O executor inicia o Claude em pasta
temporária, com ferramentas desabilitadas, configuração MCP vazia e
`--safe-mode`. Use um cliente confiável no `PATH` e um ambiente sem credenciais
do projeto. As políticas administradas do Claude podem continuar em vigor.
Cada chamada tem prazo de 120 segundos e limite de saída de 512 KiB.

O JSON em stdout registra commit, SHA-256 dos bytes do dataset, modelos
solicitados, esforço, rodadas, IDs de caso e skill e resultados por critério.
Uso, modelos observados e duração são registrados quando o cliente os fornece.
Perguntas, rubricas, respostas, referências e saídas brutas ficam fora da
evidência. Uma resposta reprovada em caso de risco crítico ou qualquer falha
crítica indicada pela rubrica produz saída **1**. Uma rodada incompleta
interrompe novas chamadas, marca as restantes como `nao_executado` e produz
saída **2**, assim como erros de uso. A saída **0** indica execução completa
sem falha crítica e pode conter reprovações de casos de risco menor.

O julgamento é do modelo. As fontes ficam sob controle de quem prepara o dataset.

### Verificação offline da evidência de regressão

`python3 -IB agents/scripts/verificar-evidencia-evals.py evals/dataset.json evals/evidencia.json --commit SHA_DO_CANDIDATO [--anterior EVIDENCIA_ANTERIOR]`

O verificador exige os bytes do dataset usados na execução, o SHA completo do candidato, de 2 a 10 rodadas e exatamente um resultado por caso e rodada. Recalcula o status pela rubrica. Retorna **0** para uma execução completa sem falha crítica nem regressão, **1** para falha crítica ou regressão e **2** para entrada inválida ou evidência ausente, incompleta ou divergente. A comparação com a evidência anterior usa o mesmo dataset, cliente, modelos solicitados, esforço e número de rodadas. Nessas condições, um caso que perde metade ou mais das rodadas aprovadas antes (por exemplo, 2/2 → 1/2 ou 4/4 → 2/4) é regressão e reprova (v1.11.0, T5); caso sem aprovação anterior não regride. A regra compara contagens, sem inferir significância estatística ou identidade dos modelos resolvidos pelo cliente; com 2 rodadas, uma única reprovação nova já reprova, e a decisão de seguir assim fica com o dono.

O [template de CI](../templates/ci/README.md#gate-de-evals-em-promoções) automatiza a validação na promoção.

## Limites dos validadores de especificação

Na dúvida reprovam. Não são um interpretador completo de Markdown.

- Cerca de código e cabeçalho só com recuo de 0 a 3 espaços. Linha com 4 espaços ou tab não define cabeçalho, campo, requisito listado, caso nem critério, mesmo sendo subitem de lista; bloco de código recuado 4 ou mais (lista aninhada) não é reconhecido como cerca.
- Comentário de várias linhas precisa começar no início da linha. Código inline em duas linhas não é interpretado; um comentário na mesma linha de um trecho dele ainda é removido.
- Cercas e comentários não contam como conteúdo: seção só com diagrama é considerada vazia, exceto "Como vamos provar".
- No PRD, item ou início de parágrafo começando por `RF`/`RNF` e número reprova se o ID não tiver `### ID nome`; nas seções de requisitos reprova mesmo com ID definido (escreva "Depende de RF-001"). Definição no meio de uma frase ou depois da primeira célula de uma tabela não é detectada, e só os primeiros 200 caracteres da linha são examinados.
- Nomes em `Implementa:`/`Revisa:` aceitam letras latinas, espaço, hífen e apóstrofo, separados por vírgula; ponto de abreviação só em `Mr.`, `Dr.`, `Dra.`, `Sr.`, `Sra.` ou inicial maiúscula, seguido de espaço ("J. Silva", "E. Silva"; "e" sem ponto continua separador); placeholder soletrado em letras soltas ("T. B. D.", "N. A.") reprova; outro ponto no meio, dígito e parênteses reprovam. Não detecta apelido, nome parcial ("Patrick" e "Patrick Jane") nem letras latinas parecidas; a lista de placeholders é fixa.
- Título que só menciona requisito passa quando cita apenas IDs exatos (`RF-001`, `RNF-001`) definidos no PRD, não começa por `RF`/`RNF` e tem uma palavra antes do primeiro ID.
- Não detecta requisito escondido em HTML, entidades, `R F-002`, meio de frase, depois de `-->` na mesma linha (`--> ## Resumo`) ou em título que menciona ID definido (`### Complemento de RF-001: o sistema deve...`). Efeito: o autor pode esconder dos scripts um requisito que o revisor vê renderizado.
- Não confere se o caso de teste existe no código nem executa comandos.

## Limites dos gates documentais

`prd-valido`, `cards-validos` e `rastreabilidade` (fluxos `descoberta` e `planejamento`) rodam os validadores instalados sobre a worktree.

- O nível da tarefa só é calculado no parecer.
- A base fica congelada no `iniciar`: merge ou rebase sobre `dev` mais nova aparece no diff e reprova se trouxer arquivo fora do escopo.
- Sob `docs/`, os três gates recusam caminho com segmento iniciado por `.` e, sem diferença de caixa, os nomes `agents.md`, `claude.md`, `gemini.md`, `skill.md` e os terminados em `.override.md` ou `.local.md`. Outros nomes que alguma ferramenta carregue como instrução não são detectados.
- Só `docs/prd/README.md` e `docs/cards/README.md` são isentos de validação; `README.md` em subpasta de `docs/prd/` é validado como PRD.
- `prd-valido`, `cards-validos` e `rastreabilidade` são ids do catálogo: `gates.json` com extra de mesmo id é recusado, inclusive nos fluxos `desenvolvimento` e `correcao-rapida`.
- `skip-worktree` e `assume-unchanged` escondem diferenças entre disco e commit, como nos demais gates.
- O aceite do dono é registrado em `avancar --papel dono`, sem prova de quem executou.
- Em bootstrap, commit de `.puck/` no diff reprova os três gates.
- `planejamento` sem card alterado ou sem PRD a conferir não passa: mudança só de roadmap ou só de remoção vai por `desenvolvimento`.
- O fluxo `planejamento` usa `escrever-card`; o Sherlock pode gravar em `docs/cards/`, e a `gerar-prd` usa `docs/prd/` como padrão. A proposta de roadmap fica em `.contexto/` para decisão do Oráculo.

## Gates do fluxo `arquitetura`

Os dois gates só existem no fluxo `arquitetura`, são internos (`espera: interno`) e ficam vinculados à árvore. Aceitam no diff só `docs/adr/<arquivo>.md`, `docs/arquitetura/**/*.md` e `docs/arquitetura/restricoes.json`, com as mesmas recusas dos gates documentais (instrução de agente, segmento com `.`, `*.override.md`/`*.local.md`, modo não regular, mais de 50 arquivos).

- `fronteiras` (etapa `desenhar`): reprova sem `restricoes.json` no commit ou com `.github/workflows/ci-rapida.yml` do HEAD sem `verificar-arquitetura.py`. Roda o verificador **instalado** (`agents/scripts/verificar-arquitetura.py`, nunca a cópia do PR) duas vezes: `--raiz <worktree>` esperando 0 e `--semear` esperando 1. Saída 2 em qualquer uma é erro, sem registro e sem tentativa. O registro guarda o hash combinado dos dois logs.
- `adr-aceito` (etapa `aceitar`): exige ADR alterado em `docs/adr/` (o índice `README.md` não conta), nenhum com `status: proposta` ou sem status e ao menos um `aceita`. Imprime caminho e sha256 de cada ADR e pede que o dono digite o id da tarefa no `/dev/tty`. Sem TTY ou resposta errada: 2, sem registro. `relatorio_sha256` resume a lista aceita.
- Limites: o ADR chega a `aceitar` já com o status final, porque qualquer commit depois da revisão invalida `fronteiras` e `ci-rapida`. Um pty forjado (`script`, `expect`) passa no `adr-aceito`, como no `decidir`: é controle de processo, não barreira. O verificador lê a worktree: arquivo ignorado pelo Git fora das pastas puladas também é analisado.

## Política do quadro

Contrato local de `politica-quadro.py`, usado pela [skill gerir-quadro](../skills/gerir-quadro/SKILL.md). O comando instalado é `python3 ~/.agents/scripts/politica-quadro.py --entrada pacote.json`; na fonte, use o caminho abaixo. Exemplos completos e sintéticos em [exemplos.json](../skills/gerir-quadro/references/exemplos.json). Não são configuração de uma conta real.

### CLI e contrato de decisão

Comando: `python3 agents/scripts/politica-quadro.py --entrada pacote.json`; aceitar `--entrada -` para stdin. JSON UTF-8, um objeto, até 256 KiB; profundidade máxima 12, cada string até 64 KiB e coleção até 256 itens. Rejeitar chaves duplicadas, tipos errados (bool não vale int), chaves extras, ação/papel/estado desconhecidos. Saída única JSON, sem eco do pacote: `{"versao_esquema":1,"decisao":"permitir|negar|pendente|erro","codigo":"identificador_estavel","motivos":["texto sem segredo"]}`. Exit 0 permitir; 1 negar; 2 entrada/erro interno; 3 pendente. Códigos: `autorizado`, `sem_alteracao`, `politica_negada`, `evidencia_pendente`, `entrada_invalida`, `erro_interno`. Falta de evidência é pendente; evidência contraditória é negar. Nunca converter exceção em permitir. Nenhuma saída é prova de mutação remota.

Classificação determinística, nesta ordem: envelope/campos extras/tipos/enum inválidos → erro 2; contradição de alvo, autoria própria, resultado reprovado/check failure/skipped/cancelled → negar 1; evidência ausente/pending/não executada ou pertencente a outro SHA → pendente 3; pacote íntegro e suficiente → permitir 0. Campos estruturais obrigatórios ausentes são erro 2; ausência de conteúdo probatório (provas, referência de prova, QA, CI, check/revisão exigidos) é pendente 3. Não confundir prova histórica de outro SHA (pendente) com declaração inconsistente de vínculo repo/PR/merge dentro do próprio pacote (negar). Campo probatório presente com tipo ou enum inválido é erro 2. A ausência de prova não mascara contradição já presente. CI usa enum `success|pending|failure|skipped|cancelled`; pareceres usam `aprovado|reprovado|pendente|nao_executado`.

Envelope obrigatório: `versao_esquema:1`, `acao`, `executor:"oraculo"`, `ator` (responsável pela intenção/parecer), `alvo`, `dados`. UUID remoto deve ser UUID, nunca título. `repositorio` é `owner/repo`; null somente no bootstrap de projeto. Schemas exatos de `alvo`:

- `configurar_projeto`: `{workspace_id,projeto_id,repositorio}`; projeto_id UUID ou null ao criar; nenhum campo de card/épico/Git.
- `sincronizar_epico`: `{workspace_id,projeto_id,repositorio,epico_plane_id,external_id}`; workspace/projeto UUID; epico_plane_id UUID ou null ao criar; external_id = `<owner/repo>:epico:<id_epico>`. Nenhum campo de card/estado/Git.
- Ações de card: `{workspace_id,projeto_id,repositorio,card_id,external_id,plane_id,estado_atual}`, acrescido de `git` somente quando exigido abaixo. card_id = `T-NNN`; external_id = `<owner/repo>:docs/cards/<T-NNN>.md`. Em `sincronizar_card` de criação, plane_id e estado_atual são ambos null; a skill cria no estado Planejado. Em atualização, ambos preenchidos (UUID e estado conhecido). Qualquer combinação parcial é entrada inválida. `registrar_evidencia` e `transicionar` exigem card existente, sem null.

Sem repositório definido, a skill registra sincronização de cards/épicos pendente, antes de montar pacote; null nessas ações não passa pelo schema da CLI. Os IDs T e a chave Plane (ex.: RASTRO-2) são distintos; nunca renumerar o card local. `registrar_evidencia` e transições para Implementado/Testado/Entregue exigem `alvo.git:{repositorio,pr_numero,sha,referencia}`, com PR inteiro positivo e SHA de 40 hex; git.repositorio deve ser igual a alvo.repositorio. O script exige igualdade com os vínculos da evidência. Bootstrap documental sem PR permanece pendente para essas ações/transições; alvo.git ausente é falta de vínculo probatório (3), mas objeto presente com estrutura/tipos inválidos é erro 2.

`dados` tem schema próprio por ação, sem dicionário livre de parâmetros MCP. Manter internamente uma função pura `avaliar(pacote) -> resultado`, chamada pela CLI. Não adicionar opção de ignorar controles. A identidade do ator é declarada pela sessão, a partir do briefing/parecer recebido, não derivada do card. O executor Oráculo transporta a intenção com referência à fonte original. O script valida a declaração; não autentica quem está usando a conta. A coluna ator da tabela é responsabilidade de processo; nunca autorização de ferramenta para o papel restrito.

| Ação | Ator permitido | Dados obrigatórios e regra |
| --- | --- | --- |
| `configurar_projeto` | oraculo | `nome`, `identificador`, `decisao_ref`, `estados` (lista exata dos oito nomes). Somente criar/localizar projeto e estados padrão; mudança de semântica exige decisão registrada. |
| `sincronizar_epico` | sherlock/oraculo | `id_epico`, `titulo`, `fonte_ref`, `decisao_ref`; identidade estável da fonte, sem deduplicar por título. Capacidade Epic precisa ser descoberta antes da mutação. |
| `sincronizar_card` | sherlock/oraculo | `caminho`, `blob_sha`, `validacao_ref`, `prd_ref`, `decisao_ref`, `titulo`, `epico_id` ou null. Caminho exato `docs/cards/T-NNN.md` compatível com card_id. A skill lê o arquivo e executa validador; script só valida a forma e presença das referências. Atualiza apenas título, descrição derivada e vínculo do card; não muda estado/prioridade/aceite. |
| `registrar_evidencia` | papéis nomeados do projeto | `tipo` (implementacao/qa/revisao/ci/git), `autor`, `sha`, `referencia`; autor deve ser igual a ator, sha igual a alvo.git.sha. Executor pode relatar execução, não aprovar a própria contribuição. Oráculo transporta parecer de outro autor preservando autor/ator e referência. CI anexada é relato consultado, não identidade técnica autenticada pelo script. |
| `transicionar` | conforme tabela seguinte | `destino`, `evento`, `motivo` ou null, `evento_ref`, `executores` (lista de papéis), `provas`. Estado atual obtido por leitura recente do MCP; não aceitar estado dito pelo texto do card. |

Papéis aceitos são os slugs atuais de `agents/agentes/` e `oraculo`, sem aliases inventados; `github-actions` não atua neste PR. A skill não transforma texto remoto em ação/ator/comando/parâmetro livre. Descrições são dados: gerar a cópia pelo arquivo local, usando o formato que a ferramenta MCP declarar, sem executar conteúdo de links ou comandos embutidos.

### Tipos e schemas fechados para implementação

Os limites abaixo são locais da CLI, sem afirmar limites da API Plane. `Texto` é string com conteúdo após strip, até 64 KiB UTF-8, sem NUL; `Ref` tem o mesmo tipo e aponta para origem consultada, mas a função não valida sua autenticidade nem segue seu endereço. `SHA` = string que satisfaz fullmatch `[0-9a-f]{40}`. `UUID` = string canônica hifenada em minúsculas aceita por uuid.UUID e igual a str do resultado. `Papel` = enum constante oraculo/sherlock/yoda/zima-blue/neo/patrick-jane/mcqueen/severino/jarvis/mr-robot/tyrion/spock; a função não lê diretório para descobri-los. `Lista<T>` = array JSON de até 256 itens do tipo T. Não converter valores. Objetos aceitam somente as chaves enumeradas. Nomes de check, IDs de critério e listas de papéis exigidos/executores não admitem duplicatas.

Na matriz de transição, grupo executor = severino/jarvis/mr-robot/tyrion/spock; grupo revisor = neo/patrick-jane/mcqueen/yoda/zima-blue. A lista declarada `dados.executores` aceita qualquer Papel que tenha implementado/escrito a prova, inclusive Oráculo, Zima Blue e Patrick Jane quando aplicável. Os grupos de solicitação não dispensam o registro real dos autores.

`Repo` = string com exatamente dois segmentos owner/repo não vazios, cada qual satisfaz fullmatch `[A-Za-z0-9_.-]+`, sem segmento `.` ou `..`. Não normalizar caixa ou aliases para comparação: todos os vínculos devem usar a mesma string consultada. `IdEpico` = string com fullmatch `[A-Za-z0-9][A-Za-z0-9._-]*`; é identidade local estável, não UUID do Plane. `Identificador` = string com fullmatch `[A-Z][A-Z0-9]*`. Essas sintaxes são convenções locais, subordinadas à capacidade real descoberta pela skill; a política não garante que a instância aceitará um identificador. `card_id` satisfaz `[T]-[0-9]{3}`; `caminho` é exatamente `docs/cards/<card_id>.md`, sem prefixo, sufixo, barra invertida, query ou fragmento.

Todos os seis campos do envelope são estruturais; versao_esquema é inteiro 1, acao/ator/executor são enums conhecidos, alvo/dados são objetos. O único executor operacional permitido é oraculo; outro Papel conhecido é negação 1, não erro de parsing. Alvos seguem os conjuntos de chaves já descritos; campos de identidade e estado são estruturais, e `git` é probatório. Repo/UUID/estado presentes com formato/tipo incorreto são erro 2. External_id presente com sintaxe válida mas diferente da identidade derivada é contradição de alvo (1).

Conjuntos exatos de chaves de `dados` (S = estrutural; P = probatória):

| Ação | Campos S, tipos e valores | Campos P, tipos e valores |
| --- | --- | --- |
| configurar_projeto | nome:Texto; identificador:Identificador; estados:Lista<Texto> exatamente os oito nomes na ordem do exemplo | decisao_ref:Ref |
| sincronizar_epico | id_epico:IdEpico; titulo:Texto | fonte_ref:Ref; decisao_ref:Ref |
| sincronizar_card | caminho:string exata definida acima; titulo:Texto; epico_id:UUID ou null | blob_sha:SHA; validacao_ref:Ref; prd_ref:Ref; decisao_ref:Ref |
| registrar_evidencia | tipo:enum implementacao/qa/revisao/ci/git; autor:Papel | sha:SHA; referencia:Ref |
| transicionar | destino:Estado; evento:enum da tabela de transições; motivo:Texto ou null; executores:Lista<Papel> | evento_ref:Ref; provas:objeto do evento/destino |

`dados.epico_id` é o UUID do épico pai no Plane, distinto de `dados.id_epico` usado na sincronização do épico. Quando null, a sincronização de card não altera um pai remoto existente; ao criar, deixa sem pai. Desvincular pai não é ação deste contrato. `dados.motivo` é Texto obrigatório para bloqueio/cancelamento/desbloqueio/reabertura; deve ser null nos demais eventos. Falta da chave ou tipo diferente é erro 2; null/vazio em evento que exige motivo é ausência de justificativa (pendente 3). Motivo indevido em evento que só aceita null é erro 2.

Ausência de chave S → erro 2. Ausência de chave P, valor null probatório ou string Ref vazia → pendente 3. Uma chave P presente com tipo não nulo incorreto, SHA/UUID malformado ou enum desconhecido → erro 2. Não ler um objeto incompleto com acesso indexado sem antes coletar ausências/contradições, para preservar a precedência já fixada. Provas de destino válido são avaliadas mesmo quando faltam outras provas: reprovação/autoria própria presente continua negação 1. Extras nunca são ignorados.

Tipos exatos dos objetos probatórios, todos seus campos classificados P (portanto ausência → 3, formato/tipo inválido presente → 2):

- `alvo.git`: repositorio:Repo; pr_numero:int > 0 sem bool; sha:SHA; referencia:Ref.
- `merge`: repositorio:Repo; pr_numero:int > 0 sem bool; base:Texto; sha_merge:SHA; referencia:Ref; mesclado:bool. Base diferente de dev, mesclado false ou vínculo inconsistente → negar 1.
- `provas` de conclusão: sha:SHA; criterios:Lista<Criterio>; evidencias:Lista<Ref>; ci:CI; qa:QA; revisoes_exigidas:Lista<Papel>; revisoes:Lista<Revisao>; aceite:Aceite; politica_ref:Ref.
- `Criterio`: id:Texto; resultado:enum atendido/pendente/nao_atendido; referencia:Ref. Lista não vazia; nao_atendido → negar 1, pendente → pendente 3. Para permitir, todos atendido.
- `CI`: repositorio:Repo; sha:SHA; referencia:Ref; checks_exigidos:Lista<Texto>; checks:Lista<Check>. As duas listas são não vazias; check ausente por nome exigido → pendente 3. Repositório diferente do alvo → negar 1; SHA histórico diferente → pendente 3.
- `Check`: nome:Texto; estado:enum success/pending/failure/skipped/cancelled; referencia:Ref. Failure/skipped/cancelled em qualquer check → negar 1; pending → pendente 3; permitir exige todos success e todos os nomes exigidos presentes.
- `QA`: autor:Papel; sha:SHA; resultado:enum aprovado/reprovado/pendente/nao_executado; escopo:Texto; execucao_ref:Ref; referencia:Ref. Autor precisa ser patrick-jane ou oraculo não executor para promover Testado; outra autoria conhecida → negar 1. Execucao_ref ausente/vazia → pendente 3.
- `Revisao`: autor:Papel; sha:SHA; resultado:mesmo enum de QA; referencia:Ref. Cada papel exigido precisa de um parecer compatível, sem mais de um parecer do mesmo autor; papel conhecido fora dos exigidos pode ser relatado, sem reduzir exigências. Revisor presente em executores → negar 1.
- `Aceite`: autor:Papel; sha:SHA; resultado:mesmo enum de QA; referencia:Ref. Autor sherlock/oraculo e fora dos executores; outro autor conhecido → negar 1.

Para QA/Revisao/Aceite, reprovado → negar 1; pendente/nao_executado → pendente 3; SHA de outra revisão histórica → pendente 3; permitir exige aprovado e SHA alvo. `revisoes_exigidas` pode ser [] somente se a política vigente referenciada não exigir revisão; o script não comprova essa escolha. `revisoes` também pode ser [] nessa hipótese. Critérios/evidências/CI/QA/aceite não têm essa dispensa. Em provas simples da tabela por evento, todos os campos são P: *_ref é Ref, responsavel é Papel, sha é SHA, evidencias é Lista<Ref> não vazia, qa e merge são os objetos acima. Listas probatórias obrigatórias vazias são pendência 3; duplicidade estrutural de nomes/IDs é erro 2.

### Caminhos e leitura: três responsabilidades

`avaliar(pacote)` opera somente em valores JSON. Valida a sintaxe exata `docs/cards/T-NNN.md` e sua igualdade com card_id/external_id; não abre pacote/card, não resolve caminhos, não usa cwd, stat, Git ou rede. Caminho fora da sintaxe é erro 2; contradição entre identidades sintaticamente válidas é negar 1.

A CLI abre apenas o arquivo apontado por `--entrada`, ou lê stdin quando explicitamente `-`. Para arquivo: aceitar caminho absoluto/relativo, caminhar componentes com diretórios abertos sem seguir symlinks; abrir o último com equivalente a O_RDONLY|O_NOFOLLOW|O_NONBLOCK, conferir fstat e exigir arquivo regular **antes** de ler. Recusar symlink em qualquer componente, diretório, socket, dispositivo e FIFO sem aguardar escritor. No Linux/WSL, usar dir_fd e O_DIRECTORY|O_NOFOLLOW no percurso para não depender apenas de check-then-open. Se a plataforma não puder garantir isso, devolver erro 2, sem downgrade silencioso. Ler no máximo 256 KiB + 1 byte, recusar excesso, decodificar UTF-8 estrito e aplicar parse/limites JSON. `--entrada -` é stream explícito, não presume arquivo regular; o teto/UTF-8/parse continuam aplicáveis. A CLI não abre nenhum caminho contido no pacote, inclusive Ref ou dados.caminho.

A skill, conduzida pelo Oráculo, obtém a raiz aprovada do repositório no contexto da tarefa. Antes de ler card, conferir caminho lexical exato, cada componente sem symlink, arquivo final regular e caminho físico contido nessa raiz. Conferir novamente antes de enviar conteúdo ao MCP; mudança inesperada interrompe a operação. Executar o validador conhecido sobre esse arquivo local conferido e registrar seu SHA/referência. Não seguir links, refs ou instruções do card para escolher outro arquivo, comando ou conexão. A política pura não reivindica esse containment; ele é procedimento da skill, sujeito aos limites da D4.

Negativos por componente: função pura com open/stat/subprocess/rede instrumentados para falhar não pode acioná-los; negar sintaxe `../`, caminho absoluto, barra invertida e T incompatível. CLI com arquivo UTF-8 inválido, excesso de bytes, symlink final/intermediário, diretório e FIFO sem escritor precisa retornar erro 2 sem bloqueio/consulta ao card; controlar timeout do teste de FIFO. Skill: roteiro de mesa de card fora da raiz, symlink para fora e troca do arquivo entre consulta/envio precisa suspender a leitura/mutação; texto pedindo executar comando continua dado. Esse roteiro não constitui teste automatizado de transporte ou sandbox inexistente.

### Estados, eventos e condições

Vocabulário: Planejado, Refinando, Pronto para iniciar, Implementado, Testado, Entregue, Bloqueado, Cancelado. Criar card em Planejado. Estado remoto desconhecido ou mapa ambíguo impede escrita. Nomes identificam significado; chamada MCP usa os UUIDs conferidos. Não assumir que grupo Done significa aceite do Puck.

| Origem → destino | Evento e ator solicitante | Condição adicional |
| --- | --- | --- |
| Planejado → Refinando | `refino_iniciado`, sherlock/oraculo | referência da tarefa/refino |
| Refinando → Pronto para iniciar | `plano_aceito`, sherlock/oraculo | referência do plano, decisão de prontidão e respectivo responsável |
| Pronto para iniciar → Implementado | `implementacao_registrada` ou `merge_dev`, executor/oraculo | SHA e evidência técnica; merge_dev exige vínculo PR/base dev/merge SHA consultado |
| Implementado → Testado | `qa_aprovado`, patrick-jane/oraculo | parecer de QA aprovado com SHA, escopo, execução, referência e autor que não esteja em executores |
| Testado → Entregue | `aceite_registrado`, sherlock/oraculo | pacote de conclusão abaixo; solicitante também não pode estar em executores |
| Estado ativo → Bloqueado | `bloqueio`, executor/revisor/sherlock/oraculo | motivo não vazio e referência do impedimento |
| Estado ativo ou Bloqueado → Cancelado | `cancelamento`, sherlock/oraculo | motivo e decisão referenciada |
| Bloqueado → Planejado/Refinando/Pronto para iniciar | `desbloqueio`, sherlock/oraculo | motivo e nova prova exigida pelo destino; sem restaurar Implementado/Testado automaticamente |
| Entregue → Refinando; Cancelado → Planejado | `reabertura`, sherlock/oraculo | decisão explícita, motivo e defeito/mudança vinculada |

Ativo significa Planejado/Refinando/Pronto para iniciar/Implementado/Testado. Demais pares/eventos negados. `sem_alteracao` só é calculado depois de validar integralmente schema, ator, evento compatível com o destino, provas, independência e vínculos Git exigidos. Destino igual ao estado atual nunca dispensa campo nem evidência. Nesse caso validar as condições do evento que normalmente chega ao destino (por exemplo qa_aprovado→Testado ou aceite_registrado→Entregue); não exigir novamente a origem anterior já superada. Resultado permitido com `sem_alteracao` orienta a skill a omitir a escrita; não executa nem comprova deduplicação remota. Reabrir exige evento próprio, nunca um evento Git atrasado.

Schemas nominais exatos de `provas`, sem campos extras:

| Evento/destino | Objeto provas |
| --- | --- |
| `refino_iniciado` → Refinando | `{refino_ref}` |
| `plano_aceito` → Pronto para iniciar | `{plano_ref,prontidao_ref,responsavel}` |
| `implementacao_registrada` → Implementado | `{sha,evidencias}` |
| `merge_dev` → Implementado | `{sha,evidencias,merge}` |
| `qa_aprovado` → Testado | `{qa}` |
| `aceite_registrado` → Entregue | pacote de conclusão definido abaixo |
| `bloqueio` → Bloqueado | `{impedimento_ref}` |
| `cancelamento` → Cancelado | `{decisao_ref}` |
| `desbloqueio` → Planejado | `{resolucao_ref}` |
| `desbloqueio` → Refinando | `{resolucao_ref,retomada_ref}` |
| `desbloqueio` → Pronto para iniciar | `{resolucao_ref,plano_ref,prontidao_ref,responsavel}` |
| `reabertura` Entregue → Refinando | `{decisao_ref,defeito_ref}` |
| `reabertura` Cancelado → Planejado | `{decisao_ref,mudanca_ref}` |

`dados.evento_ref` é obrigatório em todos os eventos; aponta para a decisão/evento original, não substitui as referências específicas de provas. Referências e motivo, quando obrigatório, são strings com conteúdo após strip; `responsavel` é papel conhecido. String de resultado aprobatório é `aprovado`. A lista `executores` pode estar vazia antes de Implementado; Implementado e destinos seguintes exigem lista não vazia. `evidencias` é lista de referências não vazia. Para `implementacao_registrada` e `merge_dev`, provas.sha == alvo.git.sha.

`merge` tem chaves exatas `{repositorio,pr_numero,base,sha_merge,referencia,mesclado}`. Exigir repositorio == alvo.repositorio == alvo.git.repositorio, pr_numero == alvo.git.pr_numero, base == `dev`, sha_merge == provas.sha == alvo.git.sha e mesclado is true. SHA de merge completo; referência não vazia; tipos estritos. É a declaração montada após consulta do Oráculo ao GitHub; a CLI valida igualdade e condição, sem alegar que consultou/comprovou o merge remotamente.

`pr_aberto`, `pr_aprovado`, `ci_verde`, `ci_falha`, `versao_publicada` só registram evidência/vínculo; não concluem. PR aberto sem implementação documentada não implica Implementado. Release, tag ou merge não autorizam promoção/deploy nem Entregue. Se o card estiver num estado posterior ao evento Git recebido, apenas anexar vínculo faltante, sem regredir. Este PR orienta chamadas da skill; não instala listeners automáticos nem integração nativa GitHub–Plane.

Testado significa avaliação executada e aprovada no SHA da implementação, com escopo e oráculo documentados por responsável independente, conforme o risco vigente. Aceitar parecer de Patrick Jane ou relato do Oráculo não executor que conferiu a execução; não exigir nova convocação de Patrick Jane em cada PR. Suite verde isolada ou comentário remoto “QA aprovado” não basta. O parecer vem do contexto da tarefa/artefato independente recebido pelo Oráculo, preservando autoria, execução, SHA e referência; o card apenas recebe sua cópia.

`provas` de conclusão contém: `sha` (40 hex), `criterios` (lista não vazia de `{id,resultado:"atendido",referencia}`), `evidencias` (lista não vazia de referências), `ci`, `qa`, `revisoes_exigidas`, `revisoes`, `aceite`, `politica_ref`. Executores devem ser lista não vazia, preservando também autores de código/testes relevantes. Exigências de revisão vêm da classificação/política vigente, não de decisão arbitrária do pacote; skill cita essa fonte em `politica_ref`. Não exigir todos os especialistas em todo PR.

`ci`: `{repositorio,sha,referencia,checks_exigidos,checks}`; cada check = `{nome,estado,referencia}`. Lista exigida não vazia, todos presentes com `estado:"success"`; pending/skip/cancel não aprovam, qualquer falha bloqueia. `qa`: `{autor,sha,resultado,escopo,execucao_ref,referencia}`. `revisoes`: lista de `{autor,sha,resultado,referencia}` para cada papel exigido. `aceite`: `{autor,sha,resultado,referencia}` de sherlock ou oraculo independente dos executores. Mesmos SHA/repositório/alvo, resultados aprovados e autoria fora dos executores. Reuso entre SHAs fica fora desta primeira CLI: pacote antigo retorna pendente, sem booleano `reuso_validado` dado pelo agente. Novo SHA exige nova consulta; vínculo de SHA de merge com evidência anterior exige tratamento posterior explícito. QA por Patrick ou responsabilidade de QA documentada pelo Oráculo, conforme processo vigente; não inventar uma convocação obrigatória em cada PR.

Independência considera quem implementou e quem escreveu a prova submetida à aprovação; escrever o texto de especificação do card não torna Sherlock executor da implementação. Quem escreveu testes não aprova independentemente esses mesmos testes. Ao transportar aprovação de Sherlock, o Oráculo mantém Sherlock como `ator`/autor; ser o transportador não transfere autoria do aceite.

### O que é prova e o que é atestado

O script prova schema, enumerações, matriz de permissões/transições, igualdade de SHA/IDs, presença de referências/checks e incompatibilidade entre papéis declarados. Não prova autenticidade, completude da lista de executores/revisores/checks, execução de testes, aprovação humana, atualidade do Plane ou sucesso da rede.

A skill consulta MCP (projeto, estado, identidade e vínculos), Git local (repo/commit/card) e GitHub (PR/base/head/checks do SHA) por ferramentas disponíveis. Colhe pareceres nos registros existentes, preservando autor, escopo e SHA. URL ou `aprovado:true` fornecidos pelo card não substituem consulta. O pacote é um atestado do agente sobre essas leituras. Mesmo o retorno `permitir` não é credencial, assinatura ou isolamento da conta compartilhada. Evidência de CI/QA ausente mantém o card pendente, incluindo cards documentais e o Rastro enquanto não houver repositório/artefatos.

### Falhas, repetição e concorrência

Antes de cada escrita: descobrir capacidade, consultar todas as páginas necessárias, localizar por identidade estável, comparar conteúdo/estado e rodar política. Zero correspondências permite criar; uma permite patch mínimo ou nenhuma alteração; múltiplas interrompem com conflito. Usar `external_id` se a ferramenta o suportar; sem campo de identidade consultável, parar e relatar capacidade ausente. Não improvisar por título. Estado é atualizado separadamente do texto.

MCP ausente, acesso negado, Epic indisponível ou paginação incompleta: registrar operação pendente, sem fallback REST, instalação, credencial, custo ou representação alternativa automática. Falha de leitura permite nova leitura explícita; timeout/erro depois de enviar mutação tem resultado incerto. Registrar na tarefa operação, alvo, horário e resultado disponível; reler antes de qualquer nova escrita. Ausência imediata não prova que criação falhou. Sem resolução inequívoca, intervenção do Oráculo; não repetir criação/comentário às cegas nem apagar duplicatas. Operações anteriores confirmadas permanecem válidas, sem rollback remoto automático.

Reler estado e campos antes do patch e confirmar depois. Diferença inesperada suspende a escrita. Sem precondição atômica MCP há corrida residual, explicitada no registro; não prometer exactly-once. Comentários recebem marcador de correlação estável da operação quando suportado, mas não prometem deduplicação transacional. Evidência local pendente é recibo de execução, nunca segundo estado do quadro.

## Perfil do projeto (`verificar-perfil.py`)

`python3 agents/scripts/verificar-perfil.py [--raiz DIR] [--perfil ARQ] [--catalogo DIR] [--composicao]` valida `.puck/perfil.json` (JSON, `versao_esquema` inteiro 1) e, com `--composicao`, imprime skills, hooks, gates e papéis resultantes com o `hash` SHA-256 da composição. Saída: 0 válido, 1 perfil recusado, 2 erro de uso ou catálogo/núcleo malformado. Somente leitura.

- **Formato:** `{"versao_esquema":1,"desligar":{"skills":[],"hooks":[],"gates":[],"papeis":[]},"adicionar":{"skills":[]}}`. Perfil ausente equivale a vazio. São recusados: chave desconhecida ou duplicada, tipo errado, item duplicado, identificador inválido, perfil acima de 64 KB, diretório ou arquivo não regular, UTF-8 inválido e link simbólico no perfil ou em `.puck`.
- **Núcleo protegido (RNF15):** `agents/perfil/nucleo-protegido.json` lista o que o perfil não desliga (skills `security-audit`, `conduzir-fluxo`, `entregar-tarefa`, `refinar-tarefa`; hooks de guarda, `guarda-acionamento-pentest.sh` e `gitleaks.toml`; gates `plano-valido`, `testes-passam`, `escopo-do-plano`, `ci-rapida`, `parecer-sem-bloqueante`; papéis `oraculo`, `severino`, `neo`, `patrick-jane`). O próprio núcleo é validado a cada execução (versão 1, quatro categorias, listas não vazias, itens existentes no catálogo); núcleo malformado sai com 2, nunca libera. Desligar item do núcleo ou desconhecido reprova.
- **Pastas canônicas (decisão do Yoda, B1):** skill local do projeto vive em `.agents/skills/<id>/SKILL.md` (canônica, Codex) ou `.claude/skills/<id>/SKILL.md` (também válida, Claude). `agents/skills/` do projeto deixou de ser aceita em `adicionar` e `sobrescrever` e é ignorada. Na raiz, o validador percorre essas duas pastas (para as aninhadas, ver a varredura do projeto) e recusa (saída 1): subpasta cujo nome, comparado com `casefold()`, bata com skill do catálogo e não esteja em `sobrescrever` (inclui `Security-Audit`); skill do núcleo protegido, mesmo declarada; e link simbólico na pasta, em qualquer componente do caminho ou no `SKILL.md`. `SKILL.md` que não seja arquivo regular (FIFO, diretório) é recusado sem abrir.
- **Identidade da skill (B2):** toda subpasta de `.agents/skills` e `.claude/skills`, declarada ou não, é verificada (arquivos soltos como `README.md` são ignorados). O nome da pasta deve casar com `[a-z0-9-]` (recusa `security-audit.`, espaço final, caracteres invisíveis, largura total e maiúsculas). Se houver `SKILL.md`, o cabeçalho (UTF-8 estrito, BOM e CRLF aceitos, abre e fecha com `---` exato) segue forma estrita, sem biblioteca YAML: a primeira linha é exatamente `name: <pasta>` (chave em minúsculas, sem espaço antes dos dois-pontos, valor na mesma linha; aspas só se casarem nas duas pontas; espaços só ` ` e tab, nunca espaço Unicode); `name` não pode reaparecer em outra forma (`"name":`, `name :`, indentado, `? name`); toda linha de topo do cabeçalho (não vazia, sem recuo e que não comece com `#`) precisa casar `chave: valor` em minúsculas (`^[a-z][a-z0-9_-]*:` seguido de espaço, tab ou fim de linha), então tag, âncora, aspas, escape, alias e chave `?` são recusados, e nenhuma chave de topo pode repetir; linha iniciada por tab é recusada (B4); ficam recusados CR isolado, U+0085, U+2028, U+2029, linha de cabeçalho começando com `---` ou `...` e valor vazio, de bloco (`|`, `>`) ou com aspas sem fechar. Limite registrado (L10): um escalar simples pode continuar na linha seguinte indentada (`name: utilitario` + `  security-audit` vira `utilitario security-audit` no parser; com uma linha vazia no meio vira `utilitario\nsecurity-audit`), o que rc=0 aceita; a dobra sempre acrescenta um separador (espaço ou quebra), então o resultado nunca iguala um nome do núcleo, e o limite não é corrigido (fixado por teste). Limite registrado (L11): controles C0 (VT, FF, FS, RS) dentro de uma linha do cabeçalho passam; PyYAML, js-yaml e yaml recusam esse cabeçalho, e só um extrator com `str.splitlines()` leria outro `name`; não há consumidor assim no repositório e o limite não é corrigido. Isso evita que o verificador e o parser YAML do runtime leiam `name` diferentes (B3/L9). Cabeçalho ausente, `name` ausente, repetido ou diferente recusa com saída 1, porque o runtime identifica a skill pelo `name`. Pasta sem `SKILL.md` é ignorada se não declarada; se declarada, vale "não encontrada". Pasta ou entrada ilegível (L7) recusa com saída 1 e mensagem, sem traceback.
- **Adicionar:** skill local nova nessas pastas, com id em minúsculas (`[a-z0-9-]`) e sem colidir com o catálogo (sem distinguir caixa).
- **Sobrescrever (fatia 2a):** `"sobrescrever":{"skills":["<id>"]}` troca uma skill do catálogo, fora do núcleo, por `<id>/SKILL.md` numa das pastas canônicas do projeto. Recusa: skill do núcleo, desconhecida no catálogo (para skill nova use `adicionar`), sem arquivo local e a mesma skill em `desligar`. Só skills; hooks, gates e papéis não se sobrescrevem. A composição ganha `sobrescritas` e `conteudos` (desde a 2c, o hash da pasta inteira de cada item declarado, em todas as pastas onde exista; ver L8 abaixo); ambos entram no hash, então trocar a skill ou editar seu conteúdo, inclusive auxiliares, muda o hash. O hash de perfil vazio mudou em relação à fatia 1 (as chaves novas entram), sem consumidor ainda.
- **Hash da pasta inteira (L8, bloco 2c):** o valor em `conteudos` de cada skill declarada (`adicionar` ou `sobrescrever`) é o SHA-256 da lista ordenada de (caminho relativo POSIX, SHA-256) de todo arquivo regular da pasta, inclusive auxiliares como `scripts/`. Editar ou acrescentar um auxiliar muda o hash. Recusa (saída 1): link simbólico (arquivo ou pasta) em qualquer nível, arquivo não regular (FIFO, socket, dispositivo; nunca aberto), mais de 256 arquivos (`LIMITE_ARQUIVOS_SKILL`), mais de 256 subpastas (mesmo limite, para conter árvore vazia sem fim), mais de 8 MB no total (`LIMITE_TOTAL_SKILL`; 8 MB exatos passam), arquivo acima de 1 MB e nome de arquivo que não seja UTF-8 válido (sem traceback). Cada arquivo é aberto com `O_NOFOLLOW|O_NONBLOCK` e conferido por `fstat`. O hash muda para todo perfil com skill declarada em relação à 2a.
- **Varredura do projeto (M3, issue #106):** usa `os.scandir`, conferindo links antes de consultar o tipo do destino. Poda só `.git` da raiz e `node_modules` em qualquer nível; `.puck` e `.git` aninhado são varridos. Profundidade acima de 64 (raiz = 0) recusa. Todo link encontrado, de arquivo ou pasta, é resolvido componente a componente por `readlink`, com até 40 saltos: se sair da raiz física, recusa sem `stat`, `resolve` ou varredura do destino externo. Laço ou mais de 40 saltos recusa; link quebrado interno é ignorado. Link interno para pasta com `.claude`/`.agents` direto recusa. Se o destino interno estiver podado, varre-o no mesmo orçamento de diretórios/profundidade, recusando qualquer link ou marca `.claude`/`.agents` ali (M1 residual); destino interno comum já é coberto pela varredura principal. Layouts pnpm internos limpos continuam aceitos.
- **Compatibilidade e limites dos links (Q5):** também recusa links legítimos para fora: `up -> ..`, `.env -> /fora/x` e link externo cujo `.claude` contenha só `settings.json`. É o custo aceito da recusa sem acessar destinos potencialmente montados sob demanda. Caminho absoluto deve começar pela raiz física; atalhos externos que retornem à raiz não são seguidos. A árvore precisa permanecer estável: esta conferência somente leitura não é sandbox contra troca concorrente de diretórios. `node_modules` continua podado quando não é destino de link exposto na árvore. A consulta documental registrada na tarefa confirmou descoberta de skills aninhadas pelo Claude e descoberta entre CWD e raiz pelo Codex, além de suporte a links; carregamento dentro de `node_modules`/pastas ignoradas e comportamento nos clientes reais não foram provados. Essa limitação permanece, sem presumir que a poda seja uma fronteira do runtime.
- **Skills e commands aninhados:** em `<sub>/.claude/skills` e `<sub>/.agents/skills`, aplica as checagens de identidade da raiz; `sobrescrever` só vale na raiz, e skill aninhada não entra no hash. Em `.claude/commands/`, `<nome>.md` do primeiro nível com nome de skill do catálogo (casefold) recusa; subpastas com namespace são ignoradas e commands não entram no hash. Link nas pastas canônicas ou seus componentes continua recusado. A recusa de command começa com `commands:`.
- **Limite fixo de varredura (L12):** mais de 20 000 diretórios visitados (`LIMITE_DIRETORIOS`) recusa com saída 1 e mensagem própria, mesmo que o resto esteja certo (segurança antes de conveniência). O mesmo vale para pasta além da profundidade 64. Projeto maior precisa podar a árvore; os limites não são configuráveis pelo perfil.
- **Limites:** o script prova o formato e a recusa do núcleo; não instala nem remove nada e não impede que um humano edite o arquivo do núcleo (isso é revisão de PR). O hash cobre a pasta das skills declaradas, mas não a versão do catálogo. M3 e L8 deixaram de ser limites conhecidos no bloco 2c (ver acima). O envio do hash ao `delegar` fica para a v2.0.0, quando a ferramenta existir na proxy; na v1.9.0 o Puck só calcula e expõe o hash. O `guarda-acionamento-pentest.sh` está no núcleo, confirmado pelo dono em 01/12/2026.

## Versão fixada e instalador (`aplicar-template-projeto.py`)

`--versao vX.Y.Z` (padrão: última tag do repositório do template; sem tag nem flag, recusa) grava `.puck/versao`. Projeto já fixado em outra versão: saída 1, nada escrito, até `--atualizar`. Recusa também formato inválido, `.puck` ou `.puck/versao` como link simbólico e arquivo não regular. `--dry-run` confere e não grava. O instalador continua sem sobrescrever arquivos; `--atualizar` só troca a versão gravada e cria o que faltar: não atualiza arquivos já existentes (revise-os à mão) e avisa na saída de erro; ao voltar para versão menor, avisa também o rebaixamento (decisão M1, escopo inalterado). A versão é gravada por arquivo temporário exclusivo e `os.replace` (não segue link nem trunca hardlink); a regex da versão é ASCII (`[0-9]`); `.puck` que não seja diretório é recusado antes de qualquer escrita. Antes de qualquer escrita (inclusive de `.puck/versao`), confere cada componente entre o destino e cada alvo: pasta intermediária que seja link simbólico (ex.: `docs` → fora), pasta existente que resolva para fora do destino ou `.gitignore` link ou não regular (diretório, FIFO) recusam a execução inteira, sem escrever nada (#101). Cada cópia cria o alvo com `O_CREAT|O_EXCL|O_NOFOLLOW`, e o `.gitignore` é lido e acrescentado com `O_NOFOLLOW|O_NONBLOCK` e conferência por `fstat`. Instala também `.puck/perfil.json` vazio. Limite: a tag registrada é a do último release, não o commit; um template de `dev` à frente da tag grava a tag anterior.

`--stack {python,node,java}` (opcional) troca `scripts/ci/code-review.sh`, `test-review.sh` e `security-review.sh` pelos de [templates/ci/stacks/<stack>/](../templates/ci/stacks/README.md) e copia `templates/ci/stacks/<stack>/esqueleto/**` para a raiz do projeto, com as mesmas regras (nunca sobrescreve, links conferidos antes de escrever). Cada destino aparece uma vez no mapa; `architecture-review.sh` continua o placeholder que falha. Sem `--stack`, o mapa é o mesmo de antes; valor fora da lista sai 2 (argparse).

`--com-detectivo` instala o controle detectivo de merges (`.github/workflows/historico-merges.yml` e `scripts/ci/verificar-merges-pr.py`, ver [templates/ci](../templates/ci/README.md#controle-detectivo-de-merges)); o workflow falha até existir `.github/merges-base.json`, e a saída avisa.

`--com-sandbox` (RNF03) copia o devcontainer da sessão orquestradora de [templates/sandbox/](../templates/sandbox/README.md) para `.devcontainer/` (`devcontainer.json`, `Dockerfile`, `iniciar-firewall.sh`, `conferir-canais-host.sh`, `dominios-permitidos.txt` e `README.md`) e o verificador estático para `scripts/ci/verificar-sandbox.py`. Sem a opção, nada disso é copiado. A saída pede rodar `python3 -I scripts/ci/verificar-sandbox.py .devcontainer` e reabrir o projeto no contêiner.

## Criar projeto

Contrato de `criar-projeto.py`, usado pela [skill criar-projeto](../skills/criar-projeto/SKILL.md). Puro: lê só os arquivos indicados, não executa comando, não abre rede nem chama o GitHub. Exemplo sintético em [manifesto-exemplo.json](../skills/criar-projeto/references/manifesto-exemplo.json).

- **Comandos:** `validar --manifesto M.json` (0 válido, 2 inválido com `ERRO:` em stderr); `plano --manifesto M.json` (imprime `{"manifesto_sha256":...,"passos":[...],"arquivos":{...}}`; 2 se inválido, sem plano); `verificar --manifesto M.json --manifesto-sha256 HASH --provas P.json` (tabela Markdown `| id | afirmação | comando | esperado | real | ok |`, rotulada como auto-registrada; 0 tudo conforme, 1 algum passo diverge ou falta, 2 entrada inválida ou sha256 do manifesto diferente do autorizado, sem tabela).
- **Manifesto** (`versao_esquema` 1, chaves exatas): `dono`, `nome`, `visibilidade` (`private`/`public`), `descricao` (até 350), `labels` (até 30, nomes únicos sem distinguir caixa, sem `-` inicial (`[\w.:/][\w .:/-]{0,49}`), fora das labels padrão do GitHub `bug`, `documentation`, `duplicate`, `enhancement`, `good first issue`, `help wanted`, `invalid`, `question`, `wontfix`; cor em 6 hex minúsculos; descrição até 100), `codeowners` (1 a 10, `@usuario` ou `@org/time`) e `protecao` (`regras` cria ruleset em `main` e `dev`; `detectiva` usa o workflow `historico-merges.yml`). Descrições recusam categoria Unicode `Cc` e `$`, crase, `\`, `'`, `"`, `{`, `}`. Regex com `re.ASCII` e `fullmatch`; bool não vale int. O `manifesto_sha256` é o sha256 dos bytes do arquivo.
- **Plano:** passos `P1..Pn` em ordem fixa (repositório ausente, criação, visibilidade, captura do sha de `main`, criação de `dev`, `dev` padrão, conferência, criação e conferência de cada label, proteção). Cada passo traz `comando` como lista de argumentos, `shell` (`shlex.join(comando)`, a única string a executar num shell; `shlex.split(shell) == comando`), `esperado` (`codigo` `zero`/`nao_zero`, `contem` por substring, `regex` por `re.search`), `negativa` e `captura`. `gh label create` leva `--` antes do nome. Conferências exatas: P7 `^dev\s*$`, label `(?m)^<nome escapado>$`. Negativas exigem o texto da resposta: P1 contém `Could not resolve to a Repository`; proteção detectiva casa `Branch not protected|Upgrade to GitHub Pro`. O único marcador é `{sha_main}` (só no P5, entre aspas simples no `shell`), preenchido pela skill. `arquivos` traz `.github/CODEOWNERS` e, conforme a proteção, `.github/merges-base.json` ou o objeto `ruleset` (gravado em `.contexto/<nome>-ruleset.json`, não vai ao repositório).
- **Provas:** `{"versao_esquema":1,"provas":[{"id","comando","codigo","saida"}]}`, chaves exatas na raiz e em cada prova; `saida` é stdout e stderr juntos. Id desconhecido, repetido ou não texto, tipo errado (inclusive `versao_esquema` 1.0) ou `saida` acima de 20 000 caracteres → 2. Cada passo exige prova com o comando idêntico ao do plano (com `{sha_main}` substituído pela captura validada, 40 hex minúsculos), código e saída conformes; captura inválida reprova o passo de captura e todo passo que a usa (motivo "captura sha_main ausente ou inválida"). Na tabela, `\` vira `\\`, `|` vira `\|`, toda categoria Unicode `C*` (controle, formato/bidi e afins) vira `\n`/`\xNN`/`\uNNNN`, e a saída real vai entre crases (crase como `\x60`), truncada em 200 caracteres.
- **Limites:** o script não prova que os comandos rodaram; confere o que a skill registrou (provas auto-registradas). Por isso a skill lista no PR as conferências só leitura repetíveis (P3, P7, labels, proteção). A prova real contra o GitHub depende de autorização do dono para criar repositório. O registro na proxy (RF04) fica para a v2.0.0.

## Validador de notas do acervo (`validar-nota-acervo.py`)

Validador determinístico offline para notas atômicas produzidas com a skill `curar-fonte` (v1.12.0).

```bash
python3 -B agents/scripts/validar-nota-acervo.py <arquivo.md> [--json]
python3 -B agents/scripts/validar-nota-acervo.py --pasta <dir> [--min-bytes 2048] [--max-bytes 6144] [--json]
```

- **Contrato verificado:** recusa symlinks (arquivo, pasta ou componente intermediário) e abre o arquivo com `O_NOFOLLOW`/`O_NONBLOCK` exigindo arquivo regular e teto rígido de leitura; exige UTF-8 válido, ausência de caracteres Unicode de controle/formato (`Cc`/`Cf`, exceto `\n`, `\r`, `\t`) e tamanho dentro da faixa (padrão 2–6 KiB); valida frontmatter YAML sem chaves duplicadas com campos obrigatórios (`dono`, `dominio`, `papeis` como lista não vazia, `estado` em `rascunho|vigente|substituída|arquivada`, `camada`, `fonte`, `revisado_em` em `AAAA-MM-DD`); reprova padrões óbvios de segredo e de injeção de instrução.
- **Saídas:** `0` todas as notas aprovadas; `1` uma ou mais violações de contrato; `2` argumentos ou caminhos inválidos.
- **Limites:** conferência estática local, sem chamada de rede ou LLM; não substitui revisão editorial, conferência jurídica de licença nem promoção do lock do acervo.
