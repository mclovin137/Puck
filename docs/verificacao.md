# Comandos de verificação

Este arquivo guarda comandos e alcance, não histórico de resultados. Evidências executadas pertencem ao PR, com SHA e limitações. Pré-requisitos: Python >= 3.11, Bash, Git e gitleaks; clientes autenticados só para instalação e rotina semanal efetiva.

| Comando, na raiz | O que comprova | Limite |
| --- | --- | --- |
| `python3 -B -m unittest discover -s agents/scripts/tests -v` | Classificação, configuração, coleta e rotinas com fixtures | Não comprova API externa, disponibilidade de cliente nem qualidade geral do código |
| `python3 -B -m unittest agents.scripts.tests.test_documentar_projeto agents.scripts.tests.test_contexto_tarefa agents.scripts.tests.test_docflow_diretorios -v` | Contrato do hook de documentação, estado privado no workspace, leitura não bloqueante e vínculo/projeção, com isolamento de sessão/revisão, troca determinística de diretórios e payloads simulados dos dois clientes | Não comprova carregamento da configuração, execução da skill ou smoke em Claude Code/Codex reais |
| `python3 -B -m unittest agents.scripts.tests.test_guarda_escrita_papel -v` | Hook de fronteira de escrita por papel (allowlist): caminhos permitidos/negados, `..`, symlink, MultiEdit, todos os campos de caminho, fail-closed, Bash por papel, adaptadores, registro no settings do Claude | Payloads sintéticos; não comprova que o Claude Code real entrega `agent_type` em cada versão nem confina Bash de Neo/Spock |
| `python3 -B -m unittest agents.scripts.tests.test_git_endurecido -v` | git do docflow/contexto-tarefa com ambiente limpo, hooks e fsmonitor neutralizados, timeout, opt-in checado antes do git; `exportar.sh` sem apagar `effortLevel` | Repositório de outro dono falha fechado (sem `safe.directory` global); não exercita Claude Code real |
| `python3 -B -m unittest agents.scripts.tests.test_alerta_sessao_longa agents.scripts.tests.test_verificar_contrato -v` | Alerta escalonado de sessão (faixas 120k/150k, uma vez por faixa, estado 0700) e runner do modelo `verificar-contrato` com servidor HTTP falso local | Payloads sintéticos; não comprova o hook no Claude Code real nem a API de um projeto |
| `python3 manutencao/verificar-config.py` | Configurações/invariantes determinísticas declaradas | Flags e superfícies verificadas estão no --help e na implementação; não é revisão semântica |
| `python3 manutencao/revisar-arquitetura.py --help` | Interface do verificador arquitetural próprio | Execução base/head deve usar refs válidas; cobertura e método constam do relatório |
| `python3 manutencao/verificar-instalacao.py` | Divergência entre repositório e instalação (aplica a troca `__HOME__`) | Só leitura; skills `ai-memory-*` não versionadas são ignoradas; não valida `~/.claude`/`~/.codex` |
| `bash -n manutencao/*.sh agents/hooks/*.sh` | Sintaxe shell | Não executa instalação, rede ou efeitos dos hooks |
| `gitleaks dir --redact --config agents/hooks/gitleaks.toml .` | Scanner de segredos no diretório | Não substitui a guarda de commits antes do push |
| `python3 agents/scripts/monitor-tokens.py --somente-relatorio --json --dias 7` | Agregados persistidos e lacunas de coleta | Não coleta nem chama modelo; ausência de dados não é ausência de uso |
| `python3 agents/scripts/monitor-tokens.py --somente-relatorio --json --dias 7` (campos `alertas`, `por_sessao`, `modelo_esperado_vs_observado`) | Sessões longas, contexto > 120k e modelo diferente do configurado | Proxy por sessão; lê os adaptadores instalados; não mede custo em dinheiro |
| `python3 agents/scripts/auditar-tokens-semanal.py --dry-run` | Pré-requisitos/plano da rotina semanal | Não chama modelo, publica PR nem comprova execução externa futura |
| `python3 manutencao/gerar-governanca-svg.py docs/assets/governanca-agentes.svg` | Regenera o mapa visual da governança (o teste compara com o arquivo publicado) | Não valida a renderização; conferir visualmente após mudar textos |
| `python3 -B -m unittest agents.scripts.tests.test_papeis_v130 agents.scripts.tests.test_papeis_docs_v130 -v` | Doze papéis canônicos, Atlas/Hórus removidos dos adaptadores, McQueen em sistema e dados, skill `observabilidade`, redes no Jarvis com links resolvidos, "Base do domínio" e rótulos | Texto e estrutura; não mede a qualidade das respostas dos agentes |
| `python3 agents/scripts/aplicar-template-projeto.py <dir> --dry-run` | Plano de aplicação do template de projeto | Não escreve; com o diretório real, nunca sobrescreve |
| `python3 agents/templates/ci/metricas/metricas-fluxo.py --repo mclovin137/Puck --dias 30` | Métricas de eficiência do fluxo (o workflow `metricas-fluxo` roda o mesmo) | Usa `gh` autenticado; métricas são acompanhamento, não gate |
| `python3 agents/scripts/classificar-mudanca.py --base <base> --head <head> --nivel normal --politica manutencao/politica-classificacao.json` | Piso de risco com a política aditiva do Puck (clientes, manutenção e infra = crítica) | Não executa checks nem aprova |
| `python3 agents/scripts/gateway-config.py validar` | Política do gateway: só provedores locais, sem segredo literal, `apis_pagas` falso, aliases válidos | Não sobe o motor nem chama modelo |
| `python3 agents/scripts/gateway-config.py smoke` | Gateway local de pé: chave exigida, alias responde, modelo fora da política recusado, latência | Exige gateway rodando e Ollama com o modelo; gasta 1 token local |
| `systemd-analyze calendar 'Mon *-*-* 00:00:00 America/Sao_Paulo'` | Agenda da rotina Spock | Execução exige host/WSL e credenciais; Persistent recupera execução perdida |

Os workflows separam code-review, security-review, test-review e architecture-review; o gate integra resultados obrigatórios. Scripts não chamam LLM nesses checks. O deploy padrão é template manual a adaptar ao ambiente autorizado, sem publicação fictícia.
