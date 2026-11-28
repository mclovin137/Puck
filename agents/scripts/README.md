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
- Nomes em `Implementa:`/`Revisa:` aceitam letras latinas, espaço, hífen e apóstrofo, separados por vírgula; abreviação com ponto no meio ("J. Silva"), dígito e parênteses reprovam. Não detecta apelido, nome parcial ("Patrick" e "Patrick Jane") nem letras latinas parecidas; a lista de placeholders é fixa.
- Não confere se o caso de teste existe no código nem executa comandos.
