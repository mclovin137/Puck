# scripts

Utilitários instalados em `~/.agents/scripts/`. Testes em [`tests/`](tests/README.md).

| Arquivo | Função |
|---|---|
| `classificar-mudanca.py` | Pisos determinísticos de nível (leve/normal/crítica) por caminhos |
| `aplicar-template-projeto.py` | Aplica o template de projeto sem sobrescrever arquivos |
| `contexto-tarefa.py` | Monta contexto enxuto de uma tarefa |
| `monitor-tokens.py` | Coletor local de metadados de uso de tokens |
| `gateway-config.py` | Gateway de IA: valida `infra/gateway/gateway.toml`, gera a config do motor, cria a chave local e faz o smoke |
| `auditar-tokens-semanal.py` | Rotina semanal de análise e PR de achados |
| `testar-resumido.py` | Roda testes com log completo em arquivo e imprime só o resumo e as falhas |
| `testar-afetados.py` | Escolhe testes pelo diff (`--rodar` chama o resumido) |
| `fluxo.py` | Estado das etapas de um fluxo (`agents/fluxos/*.json`) e registro de decisão |
| `registrar-gate.py` | Roda o gate da etapa e registra o resultado pelo código de saída |
| `validar-plano.py` | Confere o plano da sessão (`.contexto/<T>-plano.json`) |
| `validar-prd.py` | Confere seções, campos e IDs `RF`/`RNF` de um PRD |
| `validar-card.py` | Confere um card (`docs/cards/T-001.md`): seções, casos de teste, critérios e responsáveis |
| `verificar-rastreabilidade.py` | Confere requisito do PRD → caso de teste → card (não lê o código) |
| `especificacao.py` | Módulo dos três validadores acima (parser e regras; só leitura) |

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
