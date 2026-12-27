---
name: observabilidade
description: Use ao decidir o que observar num sistema — perguntas operacionais, logs, métricas, traces, cardinalidade, sampling, SLI e SLO — para desenhar sinais acionáveis, sem números universais; usada por Jarvis (operação) e Yoda (arquitetura).
---

# observabilidade

Se o projeto tiver skill com o mesmo nome em `.agents/skills/` ou `.claude/skills/`, use a do projeto. Instruções do usuário e do projeto prevalecem; níveis e provas seguem [rules.md](../../rules.md). Substitui o antigo agente Hórus (v1.3.0): a skill desenha sinais; **Jarvis** opera ambiente, alertas, retenção e custo; **Yoda** decide a estrutura. Não implementa instrumentação, não cria conta, serviço, custo nem política de retenção.

## Método

1. **Comece pelas perguntas.** Liste as perguntas operacionais que alguém precisará responder às 3h da manhã (o usuário está sendo afetado? onde? desde quando? o que mudou?). Sinal sem pergunta não entra.
2. **Jornadas e modos de falha.** Para cada jornada crítica, nomeie como ela falha (erro, lentidão, dado errado, dependência fora) e qual sinal distingue cada falha das demais.
3. **Escolha o sinal mais barato que responde.**
   - *Métrica:* tendência e alerta (taxa, erro, saturação, latência por distribuição, não só média).
   - *Log:* evento discreto com contexto para investigar; estruturado, com correlação por identificador; sem segredo nem dado pessoal.
   - *Trace:* caminho de uma requisição entre serviços; propagar contexto na fronteira.
4. **Cardinalidade.** Rótulo de métrica só com conjunto limitado de valores (rota, método, status, versão). Identificador de usuário, requisição ou URL bruta vai em log/trace, não em rótulo. Estime a cardinalidade antes de adicionar o rótulo.
5. **Sampling e retenção.** Amostrar trace e log de alto volume preservando erro e cauda lenta; registrar a regra e o motivo. Retenção e custo são decisão do Jarvis com o dono.
5b. **Registro para validação futura (BE-11 do [contrato de back-end](../../templates/docs/padrao-backend.md)):** distinguir log operacional de registro de auditoria. O segundo é só de inclusão, com autor, ação, momento, resultado e correlação, e tem prazo de guarda escrito.
6. **SLI e SLO.** SLI = proporção de eventos bons sobre válidos, medida onde o usuário sente (borda). SLO = meta sobre o SLI numa janela, derivada de necessidade do usuário e do histórico observado. **Não há número universal**: não copie 99,9% nem limiares de outro sistema; sem histórico representativo, declare a meta como hipótese a calibrar.
7. **Alertas acionáveis.** Alertar por sintoma que exija ação humana e tenha dono e roteiro; causa interna vira painel ou log. Alerta que ninguém age é removido.
8. **Verificar o próprio sinal.** Dizer como provar que o sinal funciona (injetar a falha, ver o dado aparecer). Sem evidência representativa, não afirmar cobertura, disponibilidade nem cumprimento de SLO; separar proposta, sinal observado e resultado validado.

## Saída

Tabela curta: pergunta → sinal (tipo, nome, rótulos permitidos) → falha que distingue → dono → como validar; SLI/SLO propostos com a base da meta e o que falta medir. Decisão estrutural (stack, coletor, fornecedor) vai ao Yoda; configuração e operação ao Jarvis; implementação da instrumentação ao Severino.
