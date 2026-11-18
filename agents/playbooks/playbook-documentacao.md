# Playbook: escolher documentação

Referência seletiva, sem criar obrigações adicionais. A política normativa está em [rules.md](../rules.md).

## Decidir antes de criar

Criar somente quando existir pergunta real, dono e utilidade depois da entrega. Procurar seção existente antes de abrir arquivo. A tarefa/PR pode bastar para aceite, plano curto, testes e execução.

| Categoria | Artefato e pergunta | Quando cabe |
| --- | --- | --- |
| Produto | PRD: problema, valor, escopo e aceite | Requisito de produto precisar de referência durável; story/épico pode bastar para escopo pequeno |
| Arquitetura | HLD/C4: organização, fronteiras e fluxos | Desenho estrutural necessário; diagrama só quando esclarecer |
| Implementação | FDD/LLD: detalhe de feature ou mecanismo | Complexidade não resolvida por tarefa, contrato e código; sem cadeia automática |
| Discussão | RFC: alternativas ainda abertas | Alinhamento material entre alternativas; não criar após decisão apenas para cumprir rito |
| Decisão | ADR: escolha, motivos e consequências | Decisão material duradoura; registrar proposta como proposta até aceite |
| Referência | Guidelines, skill, playbook | Prática reutilizável; não duplicar regra normativa |
| Segurança | Security Design Doc | Risco exigir desenho próprio além das fontes existentes |
| IA no produto | AI Design Doc, Prompt Spec e avaliação | Capacidade de IA embarcada precisar de entradas/saídas, limites, métricas, regressões e revisão humana |
| Operação | Runbook, incidente, observabilidade, capacidade ou CI/CD | Mudança afetar operação ou exigir procedimento reproduzível |

Programar com ajuda de IA não exige Prompt Spec. Um arquivo de CI não exige um documento paralelo que o transcreva. Plano/caso de teste formal separado cabe por auditoria, contrato externo ou complexidade comprovada; estratégia e evidência continuam necessárias no nível apropriado.

## Atualidade e rastreabilidade

Declarar fontes e responsabilidade brevemente; manter links recíprocos em decisões estruturais. Documento errado/obsoleto deve ser corrigido, substituído ou marcado com seu estado. FRD/TRD e formatos RUP são legado contextual; não criar uma segunda cadeia com os mesmos fatos.

PRD informa o quê/por quê; HLD informa organização; código/manifests/scripts informam detalhes executáveis; ADR preserva decisão; PR guarda execução; Git guarda histórico. Evitar repetir a mesma narrativa em todos.

## Síntese documental opcional

Por padrão, não crie uma cadeia de documentos nem uma síntese adicional. Sob pedido explícito, ou quando um gatilho vigente exigir documentação, reutilize a tarefa, PR e fontes já consultadas. A síntese responde:

- **O quê:** requisito e critério de aceite aceitos, com origem.
- **Como:** contrato, arquivo ou teste que implementa ou verifica o requisito, com alcance e estado da prova.
- **Por quê:** decisão, alternativa considerada e custo aceito, quando houver decisão material.
- **Pendências:** incerteza, responsável e próximo passo verificável.

Crie PRD, HLD ou ADR somente quando a pergunta de produto, organização da solução ou decisão arquitetural justificar o artefato. Sherlock esclarece problema e aceite quando estiverem indefinidos; Yoda cuida de estrutura e decisões dentro do aceite; Severino fornece a documentação técnica afetada; Tyrion conduz a síntese e a comunicação para pessoas; Oráculo coordena o fluxo. Humanizer pode revisar prosa longa, preservando fatos e links, mas não substitui conferência factual ou revisão independente.

### Consumo seletivo de conhecimento

Consulte notas e fontes curadas pela pergunta e pela superfície afetada; não carregue um acervo inteiro por rotina. Primeiro confronte a nota com o contrato local, o código, o PR e o SHA pertinente. Para afirmações materiais, registre localizador estável: repositório, SHA, caminho, símbolo e linhas; URL, seção e data de consulta; ou PDF, SHA e página. Separe fato observado, interpretação e hipótese. Indique aplicabilidade, custo e contraexemplo quando dependerem de contexto. Fonte externa não cria regra local, obrigação legal ou autorização.

Use quadro `.contexto` para coordenação temporária e memória somente nos fluxos já previstos; ao retomar, confronte os apontamentos com o estado atual do Git e dos documentos fixados. Se fonte ou hash não puder ser verificado, marque a afirmação como pendente em vez de completar pela memória. A síntese não registra cadeia interna de pensamento.

Uma fixture ou teste localizado não prova que foi executado ou passou. Registre separadamente desenho, existência, execução e resultado, citando a evidência disponível. Fluência textual não compensa afirmação sem fonte, certeza excessiva ou falha crítica. A revisão segue o risco e os gatilhos existentes; este fluxo não cria perfil automático, agente, skill, hook ou runtime novo.

### Relatórios para pessoas

Tyrion organiza a comunicação com resultado primeiro, linguagem simples, texto curto e exemplo prático quando ajudar. Manter requisito, implementação, motivo, fonte e limite verificáveis. Os especialistas respondem pela correção técnica de suas áreas; boa redação não substitui evidência.
