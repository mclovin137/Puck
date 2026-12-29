# Governança de agentes de IA

## Agentes e subagentes

Equipe por papel (decisão do dono, 18/11/2026; substitui a divisão anterior em agentes de domínio e subagentes): **coordena** — Oráculo; **decide** — Sherlock (produto), Yoda (arquitetura) e Zima Blue (UX/UI); **revisa** — Neo (segurança), Patrick Jane (testes e QA; não implementa feature, pode escrever testes e não aprova o que escreveu) e McQueen (desempenho de sistema e de dados); **executa** — Severino, Jarvis, Mr. Robot, Tyrion e Spock. **Quem executa não aprova:** o papel que produziu uma mudança não a aprova como revisão independente; a aprovação vem de quem revisa ou decide. É regra de processo, não barreira técnica: todos os papéis usam a mesma conta GitHub, então nada impede tecnicamente a aprovação própria. "Decide" vale dentro do domínio do papel; custo novo, merge e release seguem exigindo autorização do dono. Modelos, esforços e permissões seguem os adaptadores vigentes. McQueen é consultivo e somente leitura (não implementa, não altera produção nem mede por rotina). Observabilidade é a skill `observabilidade` (Jarvis e Yoda); diagnóstico de redes é do Jarvis. Tyrion responde pela comunicação, documentação, artefatos e C4; relatórios para pessoas são curtos, simples e usam exemplo prático quando útil. O mecanismo de chamada nativa disponível em cada cliente é preservado; esta organização não cria execução automática no Puck IA.

A política canônica está em [agents/rules.md](../agents/rules.md). O [AGENTS.md](../agents/AGENTS.md) aponta para ela; este documento e o SVG servem à navegação.

![Mapa da governança](assets/governanca-agentes.svg)

## Classificação e execução

O Oráculo recebe a demanda, classifica o risco e pode implementar. O script calcula pisos por caminhos; prevalece o maior rigor. Especialistas entram por gatilho. O autor nunca apresenta sua verificação como revisão independente.

| Papel | Uso |
| --- | --- |
| Oráculo | Contexto, classificação, execução ou delegação |
| Severino | Código, testes e documentação afetada |
| Yoda | Arquitetura, contratos e governança material |
| Patrick Jane | Estratégia e suficiência dos testes |
| Neo | Revisa segurança, mapa de superfície e triagem de achados |
| Jarvis | Operação, recuperação, liberação, diagnóstico de redes e observabilidade (skill `observabilidade`) |
| Sherlock | Problema, valor, recorte e aceite |
| Zima Blue | Responsável principal por UX/UI: experiência, direção visual, Figma, estados e acessibilidade |
| Tyrion | Comunicação, documentação, artefatos e C4 com fontes verificáveis |
| Mr. Robot | Pentest e validação ofensiva: CI/CD de pentest e testes pela tela, com mapa e triagem do Neo |
| Spock | Analista de IA: métricas de tokens, qualidade observada e propostas de melhoria |
| McQueen | Revisa desempenho de sistema e de dados (consultivo, somente leitura): CPU, memória, I/O, concorrência, consultas, índices e transações |

| Nível | Validação |
| --- | --- |
| Leve | Prova pertinente, sem agentes obrigatórios |
| Normal | Testes afetados e uma revisão independente |
| Crítica | Invariantes/provas integradas pertinentes, revisão e QA independentes; segurança/operação por gatilho |

## Rótulos e critério para papel novo

| Rótulo | Papéis | Regra |
| --- | --- | --- |
| Coordena | Oráculo | Classifica, delega e integra |
| Decide | Sherlock, Yoda, Zima Blue | Decide no domínio (produto, arquitetura, UX/UI) |
| Revisa | Neo, Patrick Jane, McQueen | Avalia e aconselha; não implementa feature (Patrick Jane pode escrever testes, mas não aprova o que escreveu) |
| Executa | Severino, Jarvis, Mr. Robot, Tyrion, Spock | Produz a mudança; **não aprova o próprio trabalho** |

No Claude, o hook `guarda-escrita-papel.py` conhece a lista de papéis: nome fora dela fica somente leitura, e todo papel consulta o acervo e a memória (restritos só em leitura); fronteiras em [agentes/README.md](../agents/agentes/README.md#decisões-desta-configuração).

Papel novo só entra com os quatro itens abaixo; sem eles, o caminho é uma skill ou um modo de papel existente (foi o que ocorreu com Atlas incorporado ao McQueen, Hórus virando a skill `observabilidade` e o Macintyre, cancelado; refinamento colaborativo é modo da skill `explorar-ideia`):

1. problema observado, com evidência (PR, falha, retrabalho ou métrica), e não preferência;
2. papel atual e skill existente já tentados e insuficientes;
3. fronteira de ferramentas impositível (adaptador `tools:`/sandbox e hook), não só instrução;
4. caso de eval que mostre a diferença com e sem o papel.

## Documentação e rotina

Criar documento somente para pergunta real e utilidade durável; consultar [rules.md](../agents/rules.md#documentação-por-necessidade). Tarefa/PR guarda execução, Git guarda histórico e memória guarda continuidade útil.

Ajuste, incidente e lançamento são rotinas distintas do risco. Lançamento valida o candidato integrado, compatibilidade e recuperação pertinentes e exige autorização para publicar.

Segredos, integridade, independência da revisão e evidência verdadeira permanecem obrigatórios. Merge, release, custo novo e ações destrutivas respeitam autorização explícita.

Para projetos com regras antigas, seguir o [guia de migração](migracao-rules.md); instalação global não modifica regras nem CI locais. Atualizar este mapa/SVG quando mudar a política ou o conjunto de papéis.

## Spock e economia de tokens

Esforço máximo medium. Reutilizar contexto útil no mesmo bloco; tarefas independentes no Codex recebem briefing autocontido, sem histórico integral por rotina. O coletor guarda somente metadados locais e não faz chamadas a modelo.

Às segundas-feiras, 00:00 America/Sao_Paulo, a rotina do Spock analisa agregados e prepara PR de achados no Puck quando houver evidência. O documento inclui métricas por agente/tarefa/skill quando disponíveis, assertividade com amostras e método, logs sanitizados e propostas verificáveis. Lacunas ficam explícitas; associação com skill não é atribuição causal de custo. Sem merge automático nem divulgação de conversas.

## Sincronização da configuração

A sincronização é da configuração compartilhada, sem código dos produtos. Máquina → repositório usa `exportar.sh`, revisão do diff, gitleaks, commit e push; GitHub → máquina usa fetch/integração e `instalar.sh`, com backup, preservação das preferências locais e atualização dos clientes.

Hook de fim de sessão e rotina diária coletam métricas em qualquer branch. A rotina diária só faz `fetch` de `origin/main` e avisa quando há commits a integrar; `git pull --ff-only` e `manutencao/instalar.sh` são manuais, depois de revisar. A exportação roda numa worktree, passa o gitleaks e abre PR numa branch `sync/<host>`, nunca direto na `main`. Conflito ou scanner bloqueado interrompe a sincronização. O [README](../README.md#sincronização-e-segurança-da-própria-configuração) resume o fluxo; o comportamento está em `manutencao/sincronizar-diario.sh`.
