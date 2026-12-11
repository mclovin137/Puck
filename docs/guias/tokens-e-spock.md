# Economia de tokens e Spock

Guia detalhado; o resumo do projeto está no [README](../../README.md). Regras normativas: [agents/rules.md](../../agents/rules.md).

## Economia de tokens

- Instruções globais curtas (cerca de 35 linhas), lidas em toda sessão.
- Detalhes das skills ficam em arquivos de apoio (`UPSTREAM.md`, `references/`), carregados só quando necessários.
- Auditoria híbrida e diff em dois tempos: não se reexecuta o que o CI já provou e não se despeja o patch inteiro.
- `diagnosticar-ci` substitui cerca de 10 chamadas de leitura de log por uma.
- Agentes e testes proporcionais aos níveis; Sherlock e Zima Blue só por necessidade.
- Delegação usa fork sem histórico herdado no Codex, briefing autocontido e mantém o mesmo agente no bloco contínuo. Prefere notificações a polling e resumos a despejo de logs.
- Testes e evidências são reutilizados pelo SHA e pelas entradas relevantes; custos são acompanhados por tarefa concluída, sem meta percentual presumida.
- O humanizer mantém o fluxo curto no núcleo; catálogo e exemplos completos são carregados só quando necessários.
- Uma cópia por skill; duplicatas e skills sobrepostas foram arquivadas.

## Alertas do relatório

`monitor-tokens.py --somente-relatorio --json` inclui: `por_sessao` (respostas por sessão e contexto por papel), `modelo_esperado_vs_observado` (adaptador em `~/.claude/agents` e `~/.codex/agents` contra o modelo das respostas, com `ultima_divergencia`) e `alertas` (contexto médio > 120k, sessão com > 200 respostas, modelo diferente do configurado). São proxies: `session_id` é a sessão, não cada invocação. Em 2026-11-05 o relatório mostrou o Severino do Claude em 3 sessões (duas em Haiku, 30/10 e 04/11, com ~1.160 respostas cada; a de 05/11 em Sonnet), então a divergência de modelo parece anterior à configuração atual.

## Comparar antes e depois

Linha de base: `python3 agents/scripts/monitor-tokens.py --somente-relatorio --json --dias 7 > baseline.json` (fora do Git) e repetir após uma versão fechada. Em 2026-11-05 a coleta tinha 10.324 eventos do Claude e 3.841 do Codex, mas `por_tarefa` vinha só como `desconhecida` e `fluxo`/`qualidade` com 0 amostras: sem `task_id` registrado não existe tokens por tarefa concluída, e o ganho do fluxo não é demonstrável. Registrar o `task_id` do roadmap (e aceite/retrabalho/rodadas) é pré-requisito da comparação.

## Monitoramento local de tokens

O Spock é o analista de IA do fluxo. O agente `spock` (Claude e Codex) consulta métricas existentes sob demanda: Haiku/Luna, esforço medium e sem escrita. O coletor Python roda sem modelo, rede ou serviço novo, no fim de sessão pelo hook de sincronização já existente e na rotina diária. Em branch de trabalho, a sincronização automática coleta métricas e não exporta, commita ou envia alterações; publicação desta branch continua explícita.

```bash
python3 ~/.agents/scripts/monitor-tokens.py --dias 7
python3 ~/.agents/scripts/monitor-tokens.py --somente-relatorio --dias 7
```

Dados em `${XDG_STATE_HOME:-~/.local/state}/Puck/tokens/usage.sqlite3`, fora do repositório, com metadados e contadores de uso por cliente/modelo/esforço/papel quando disponíveis. Não guarda prompts, comandos, respostas, código nem credenciais. Cache já faz parte da entrada; raciocínio já faz parte da saída conforme a origem. Não converter totais em custo ou consumo de assinatura nem atribuir custo exato por skill.

A primeira coleta importa o histórico suportado disponível; as seguintes leem incrementalmente. Cobertura, formatos antigos ausentes, campos desconhecidos e linhas inválidas são limites explícitos. As métricas não comprovam economia antes de comparação entre tarefas equivalentes concluídas. O monitor não mantém um agente LLM em execução contínua.

## Análise semanal Spock de tokens

Às segundas-feiras à meia-noite (America/Sao_Paulo), o timer `Puck-tokens-semanal.timer` consulta somente agregados do coletor local em janelas móveis de 24 horas e 7 dias. O Spock usa Codex `gpt-6-luna` em esforço `medium`, em execução efêmera e sandbox `read-only`, com entrada agregada mínima e saída limitada a JSON validado. Sem métricas ou achados sustentados, registra o resultado localmente e não abre PR.

Com achados, prepara `docs/analises/tokens/AAAA-MM-DD.md` em branch semanal criada de `origin/main`; aplica gitleaks e a guarda habitual antes de push e abertura da PR. A mesma semana é idempotente: PR existente, branch local/remota existente ou publicação concorrente não é sobrescrita. Erros e eventos são registrados sem prompts, saídas do modelo, IDs ou tokens de autenticação em `${XDG_STATE_HOME:-~/.local/state}/Puck/tokens/semanal/`. Execução de diagnóstico sem modelo: `python3 ~/.agents/scripts/auditar-tokens-semanal.py --dry-run`.

O relatório mostra configuração por cliente/modelo/esforço/papel, agente, tarefa e skill apenas onde o coletor tem metadados. Relações skill-sessão podem se sobrepor e não são custo aditivo. Qualidade só usa resultados, testes e revisão explicitamente registrados; lacunas e denominadores aparecem como tais. A análise não infere conteúdo de conversas, custo financeiro ou economia percentual.

O relatório semanal também traz indicadores do fluxo de desenvolvimento: etapas/duração quando registradas, rodadas de revisão, retrabalho e tokens associados às entregas. Metadados GitHub são limitados a datas, estados e contagens de PR/CI de `mclovin137/Puck`, sem títulos, nomes de pessoas ou código. Tempo abertura→merge de PR não é lead time completo; a distinção aparece no método.

Na janela de 7 dias, a rotina roda também o `analisar-fluxo.py` instalado (v1.14.0, fatia 2) sobre o relatório do monitor e, com `--traces-repo RAIZ` (repetível), sobre os traces desses repositórios. Ela guarda em `analise_fluxo` só contagens, taxas e rótulos seguros por etapa e os sinais de gargalo, e o relatório ganha a seção "Análise do fluxo". Analisador ausente, falha ou saída fora do contrato deixam a seção como indisponível, sem derrubar a rotina. O timer não passa `--traces-repo` hoje; incluir repositórios na unidade systemd é mudança de infraestrutura (crítica).

Para melhorar a cobertura futura, registrar resultado e fase explicitamente ao concluir um bloco, junto ao comando de verificação já necessário. Não inferir o ID da última sessão de outro projeto. Exemplos com IDs/timestamps ilustrativos:

```bash
python3 ~/.agents/scripts/monitor-tokens.py --registrar-resultado \
  --cliente codex --sessao UUID-DA-SESSAO --tarefa T-123 \
  --resultado aceito --testes-passaram 4 --testes-falharam 0 --revisao aprovada
python3 ~/.agents/scripts/monitor-tokens.py --registrar-fluxo \
  --cliente codex --sessao UUID-DA-SESSAO --tarefa T-123 --fase implementacao \
  --inicio 2026-11-04T12:00:00Z --fim 2026-11-04T12:30:00Z
```

### Fase pelo trace do fluxo (RF07, sem hook)

Em repositório ativado, a fase também sai do trace do fluxo (INC-01), sem registro manual nem hook por turno (decisão do dono de 05/12/2026, no lugar do `registrar-turno.py` do plano). Na coleta, informe a raiz do repositório; o coletor resolve a pasta de traces sozinho, porque o `guarda-gate` nega comando de shell que cite `.puck`:

```bash
python3 ~/.agents/scripts/monitor-tokens.py --dias 7 --traces-repo ~/IdeaProjects/Puck
```

- **Janela:** cada etapa vai do `iniciar` ou `avancar` anterior até o `avancar` que a deixa ou o `concluir`. Mapa: `refinar`, `perguntar` e `reproduzir` → refinamento; `planejar`, `desenhar` e `redigir` → planejamento; `testes`, `implementar` e `corrigir` → implementação; `entregar` → validação; `revisar` e `aceitar` → revisão. `integrar` e a etapa ainda aberta não viram janela; tarefa sem `iniciar` no trace perde só a primeira etapa.
- **Atribuição:** um turno recebe a fase da janela quando o `task_id` dele é igual ao do trace e o horário cai dentro dela; na fronteira, vale a etapa que começa. Sem `task_id` no turno, não há atribuição, porque casar só pelo horário erraria com sessões paralelas. A janela registrada com `--registrar-fluxo` prevalece.
- **Relatório JSON:** `fase_conhecida` separa `com_fase_explicita` e `com_fase_trace`; `fase_por_trace` traz janelas, respostas e tokens (entrada+saída) por fase.
- **Leitura:** pelo validador do `registrar-trace.py`, abrindo `.puck`, `traces` e cada arquivo a partir do descritor da pasta anterior, sem seguir link simbólico em nenhum deles; arquivo inválido é ignorado inteiro e contado em `arquivos ignorados`, assim como o excedente de 2000 arquivos por repositório. O banco guarda tarefa, etapa, fase e horários, nunca o caminho do repositório. Mesmo `task_id` em repositórios diferentes se mistura; use IDs únicos.
- **Limites:** o trace grava horário em segundos, então um turno até 1 s depois de um `avancar` pode cair na etapa seguinte. Janela já gravada não é apagada se o trace for reescrito; para recomeçar, apague o banco ou a tabela `trace_windows`.

Preencher somente resultados e evidências reais. Sem medição, as taxas ficam indisponíveis; associações por sessão/tarefa/skill não são custos causais somáveis. Esse registro não substitui testes, revisão ou aceite do usuário. Para a operação:

```bash
systemctl --user list-timers Puck-tokens-semanal.timer
systemctl --user status Puck-tokens-semanal.service
python3 ~/.agents/scripts/auditar-tokens-semanal.py --dry-run
```

`Persistent=true` recupera a execução quando o host/WSL voltar, se estava desligado. O modo dry-run não chama o modelo, muda Git nem cria PR. A rotina normal faz uma análise efêmera com dados agregados e só publica em Puck; destinos fetch/push divergentes, conflito ou publicação repetida da semana são bloqueados.
