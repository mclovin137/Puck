# Governança de agentes de IA

## Agentes e subagentes

Definição do dono em 17/11/2026: **agentes** — Oráculo, Yoda, Neo, Sherlock, Patrick Jane, Zima Blue e Tyrion. Cada um responde por seu domínio; Oráculo coordena as dependências entre áreas. **Subagentes** — Severino, Mr. Robot, Jarvis e Ultron, acionados para execução ou análise específica no seu escopo. Modelos, esforços e permissões permanecem os atuais. O mecanismo de chamada nativa disponível em cada cliente é preservado; esta organização não cria execução automática no Puck IA.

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
| Neo | Diagnóstico e segurança contextual |
| Jarvis | Operação, recuperação e liberação |
| Sherlock | Problema, valor, recorte e aceite |
| Zima Blue | Responsável principal por UX/UI: experiência, direção visual, Figma, estados e acessibilidade |
| Tyrion | Comunicação, documentação, artefatos e C4 com fontes verificáveis |
| Mr. Robot | Pentest e validação ofensiva: CI/CD de pentest e testes pela tela, com mapa e triagem do Neo |
| Ultron | Analista de IA: métricas de tokens, qualidade observada e propostas de melhoria |

| Nível | Validação |
| --- | --- |
| Leve | Prova pertinente, sem agentes obrigatórios |
| Normal | Testes afetados e uma revisão independente |
| Crítica | Invariantes/provas integradas pertinentes, revisão e QA independentes; segurança/operação por gatilho |

## Documentação e rotina

Criar documento somente para pergunta real e utilidade durável; consultar [playbook](../agents/playbooks/playbook-documentacao.md). Tarefa/PR guarda execução, Git guarda histórico e memória guarda continuidade útil.

Ajuste, incidente e lançamento são rotinas distintas do risco. Lançamento valida o candidato integrado, compatibilidade e recuperação pertinentes e exige autorização para publicar.

Segredos, integridade, independência da revisão e evidência verdadeira permanecem obrigatórios. Merge, release, custo novo e ações destrutivas respeitam autorização explícita.

Para projetos com regras antigas, seguir o [guia de migração](migracao-rules.md); instalação global não modifica regras nem CI locais. Atualizar este mapa/SVG quando mudar a política ou o conjunto de papéis.

## Ultron e economia de tokens

Esforço máximo medium. Reutilizar contexto útil no mesmo bloco; tarefas independentes no Codex recebem briefing autocontido, sem histórico integral por rotina. O coletor guarda somente metadados locais e não faz chamadas a modelo.

Às segundas-feiras, 00:00 America/Sao_Paulo, a rotina do Ultron analisa agregados e prepara PR de achados no Puck quando houver evidência. O documento inclui métricas por agente/tarefa/skill quando disponíveis, assertividade com amostras e método, logs sanitizados e propostas verificáveis. Lacunas ficam explícitas; associação com skill não é atribuição causal de custo. Sem merge automático nem divulgação de conversas.

## Sincronização da configuração

A sincronização é da configuração compartilhada, sem código dos produtos. Máquina → repositório usa `exportar.sh`, revisão do diff, gitleaks, commit e push; GitHub → máquina usa fetch/integração e `instalar.sh`, com backup, preservação das preferências locais e atualização dos clientes.

Hook de fim de sessão e rotina diária coletam métricas em qualquer branch; exportação e mutações automáticas de Git ocorrem somente na main. O hook não faz pull; a rotina diária integra o remoto e reinstala quando recebe mudanças. Conflito ou scanner bloqueado interrompe a sincronização. Branch de trabalho exige publicação explícita por PR. O [README](../README.md#sincronização-local--git) contém comandos e caminhos dos logs.
