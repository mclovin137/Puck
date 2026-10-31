# Conteúdo de interface: mensagens, orientação e escrita

Complemento do [padrão visual](padrao-visual.md). Consultar ao criar ou alterar mensagens, formulários, ajuda ou textos de interface; aplicar somente à superfície afetada. Designer cuida da experiência/conteúdo, implementador preserva o contrato real e QA verifica os estados pertinentes. Não exigir novo agente, relatório ou revisão global por troca de texto.

## Mensagem que ajuda a agir

Explicar **o que aconteceu**, **qual o efeito conhecido** e **qual o próximo passo disponível**. Mensagem curta pode resolver os três em uma frase; detalhe só quando necessário. Não impor fórmula ou três parágrafos a todo aviso. Não culpar a pessoa, fazer piada com perda de dados, usar exclamações/caixa alta para assustar ou inventar causa/prazo.

| Situação | Evitar | Exemplo orientativo |
| --- | --- | --- |
| Obrigatório vazio | Campo obrigatório | Informe o nome do aluno. |
| Formato inválido | E-mail inválido | Informe um e-mail como nome@exemplo.com. |
| Limite de arquivo | Erro no upload | A foto excede 5 MB. Escolha uma imagem JPG ou PNG de até 5 MB. |
| Login recusado | E-mail não cadastrado | Não foi possível entrar. Confira e-mail, matrícula e senha. |
| Sem autorização | Erro 403 | Você não tem permissão para editar este cadastro. Volte à listagem ou solicite acesso pelo canal disponível. |
| Serviço indisponível | Você preencheu algo errado | O serviço está indisponível. Não foi possível carregar os projetos. Tente carregar novamente. |
| Gravação incerta | Falhou. Tente salvar de novo | Não foi possível confirmar o salvamento. Confira a listagem antes de enviar novamente. |
| Sucesso parcial | Cadastro salvo com sucesso | Os dados foram salvos, mas a foto não foi confirmada. Tente enviar apenas a foto novamente. |
| Filtro sem resultado | Nada aqui | Nenhum aluno corresponde aos filtros. Altere a busca ou limpe os filtros. |
| Primeira utilização | Nenhum registro | Você ainda não cadastrou alunos. Use “Cadastrar aluno” para começar. |
| Ação irreversível | Tem certeza? | Excluir este cadastro? Essa ação não pode ser desfeita. |

Exemplos não criam limite, permissão, canal ou comportamento novo. Usar 5 MB apenas se esse for o contrato; oferecer retry, desfazer, recuperar acesso e canal de suporte somente se existirem. Não afirmar “nada foi salvo”, “seus dados estão seguros” ou “será resolvido em breve” sem confirmação. Em operações financeiras ou assíncronas, separar recebido, pendente e concluído.

Credenciais recebem falha genérica para não revelar existência de conta; registro/recuperação também respeitam o contrato de segurança. Não mostrar stack trace, SQL, token ou informação pessoal desnecessária. Código de correlação pode ficar em detalhes copiáveis para suporte, sem substituir a explicação útil.

## Onde e quando mostrar

| Apresentação | Usar quando | Comportamento |
| --- | --- | --- |
| Ajuda junto ao campo | Requisito/formato pode evitar erro | Visível antes da entrada; exemplo real e label persistente |
| Erro junto ao campo | Entrada rejeitada e corrigível ali | Texto específico associado ao controle; não depender de vermelho |
| Resumo de erros | Vários erros ou erro fora da área/aba visível | Links levam a campo/aba correspondente; foco pertinente após envio falho; mensagem consistente com o campo |
| Aviso no contexto | Risco/limitação pode orientar decisão | Explicar consequência e ação sem tratar instrução comum como erro |
| Banner de serviço | Indisponibilidade afeta área/jornada | Distinguir falha do sistema de problema de entrada; ação de recuperação real |
| Toast/status discreto | Confirmação não exige ação imediata | Anúncio sem roubar foco; não ser a única fonte de informação necessária |
| Modal de confirmação | Decisão de impacto justifica interromper | Nomear objeto/efeito, ação específica e alternativa; sem confirmação ritual para cada salvar |

Não marcar erro antes que a pessoa tenha oportunidade de responder. Por padrão, validar ao enviar; validação ao sair do campo cabe quando ajuda sem interromper e não pune entrada incompleta. Depois de erro exibido, permitir correção com feedback oportuno. Não validar caractere por caractere de forma hostil. Condição óbvia de limite, como tamanho de arquivo selecionado, pode ser informada imediatamente.

Preservar dados válidos após falha. Em abas, manter rascunho e revelar a seção/campo com problema no envio. Erro de serviço não deve pintar todos os campos como inválidos. Não insistir em retry automático de gravação sem garantias contra duplicação.

## Acessibilidade das mensagens

- Erro de entrada identificado em texto (3.3.1 A); sugestão conhecida de correção quando não prejudica segurança/finalidade (3.3.3 AA). A norma não obriga resumo/modal universal: escolher conforme contexto.
- Associar ajuda/erro por IDs reais, por exemplo aria-describedby, e aria-invalid quando houver erro. Resumo usa links para os controles e abre a aba necessária antes de focar. Texto ao lado e no resumo mantém o mesmo significado.
- Atualizações relevantes usam semântica de status sem exigir foco (4.1.3 AA). Preferir anúncio discreto; role=alert só para urgência adequada. Não anunciar cada tecla, linha ou percentual de animação.
- Informação que exige correção permanece disponível até resolver/dispensar de maneira apropriada; não esconder em toast temporário. Não comunicar sucesso/erro apenas por som, cor, ícone ou movimento.
- Ajuda repetida entre páginas mantém ordem relativa coerente, quando aplicável (3.2.6 A); isso não exige criar chat, tutorial ou central de ajuda inexistente.

## Ajuda contextual e tutoriais

A interface primeiro deve explicar a si mesma por nomes, agrupamento, estado e ações previsíveis. Tutorial não corrige arquitetura confusa, botão sem rótulo ou processo sem feedback.

Preferir orientação no momento em que a dúvida aparece: exemplo junto ao campo, estado vazio com primeira ação, explicação curta em “Como funciona” ou detalhe expansível. Dica essencial não vive só em tooltip/hover: precisa funcionar por teclado e toque. Tooltip não deve esconder dado necessário nem conter interação complexa inadequada ao padrão usado.

Tutorial guiado é opcional para fluxo novo ou complexo que realmente exija aprendizado. Explicar a tarefa, não listar todos os botões. Permitir pular, fechar e reabrir; preservar trabalho ao sair. Não disparar a cada login nem acumular dicas/modais. Lembrar dispensa quando apropriado sem rastrear dados pessoais desnecessários. Não implementar isso em todo produto apenas porque o padrão o reconhece.

Instruções essenciais continuam disponíveis após fechar a ajuda. Se houver vídeo, fornecer alternativa textual e recursos de acessibilidade pertinentes. Validar utilidade observando se a pessoa conclui a tarefa, não só se assistiu ao tutorial; pesquisa com usuários é etapa contextual, sem inventar resultado ou obrigação em toda manutenção.

## Texto claro e objetivo em pt-BR

Começar pela informação/ação que a pessoa precisa agora. Voz ativa, palavras familiares e uma ideia por frase; manter precisão do domínio e explicar termo inevitável na primeira ocorrência. Orientação inglesa de linguagem simples inspira o método, sem impor contagem/estrutura do inglês ao português.

| Evitar | Preferir |
| --- | --- |
| Proceder com a efetivação do cadastramento | Cadastrar aluno |
| A operação foi realizada com êxito | Aluno cadastrado |
| Para fins de alteração de dados, faz-se necessário… | Para editar, abra o cadastro e selecione “Editar”. |
| Clique aqui / Saiba mais | Ver alunos / Como a matrícula é gerada |
| Sim / Não em decisão ambígua | Excluir cadastro / Manter cadastro |
| Não há resultados | Nenhum projeto corresponde à busca. Altere o nome ou limpe os filtros. |

Título descreve assunto/tarefa; label identifica campo; botão descreve ação; ajuda explica requisito; erro informa problema/correção. Evitar duplicar a mesma frase nas cinco posições. Preservar o mesmo termo para o mesmo conceito, sem alternar “pessoa”, “usuário” e “aluno” se forem entidades distintas.

Escrever números, datas, moeda e unidades sem ambiguidade, conforme localidade/contrato. Não truncar silenciosamente instrução essencial; permitir quebra e zoom. Organizar texto longo por títulos informativos, parágrafos curtos e listas quando facilitarem passos/comparação. Não transformar toda tela em manual, nem impor limite arbitrário de palavras.

## Aceite proporcional

Na mudança afetada, conferir: a mensagem é verdadeira? indica o problema/estado e o próximo passo possível? preserva dados e privacidade? é localizável e acessível? usa os mesmos termos e formato da interface? oferece ajuda no contexto sem interromper por rotina? Não criar teste automatizado para provar tom de voz por contagem de palavras; testar comportamento de erro/recuperação quando houver mudança funcional.

## Fontes consultadas em 31/10/2026

Síntese de pesquisa, sem reprodução extensa nem alegação de teste com usuários destes produtos.

- NN/g, [Error-Message Guidelines](https://www.nngroup.com/articles/error-message-guidelines/): visibilidade, recuperação e respeito ao esforço. Exemplos desta base são autorais e condicionados ao contrato.
- GOV.UK, [Error message](https://design-system.service.gov.uk/components/error-message/), [Error summary](https://design-system.service.gov.uk/components/error-summary/) e [Validation](https://design-system.service.gov.uk/patterns/validation/): separar entrada de falha de serviço, contexto e recuperação. São padrões de referência; não importam todos os ritos do GOV.UK.
- NN/g, [Onboarding Tutorials vs. Contextual Help](https://www.nngroup.com/articles/onboarding-tutorials/): priorizar ajuda na tarefa, evitando interrupções e memorização desnecessárias.
- GOV.UK, [Use clear language](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/): simplicidade e legibilidade; adaptar ao pt-BR e ao domínio.
- WAI, [Error Identification](https://www.w3.org/WAI/WCAG22/Understanding/error-identification), [Error Suggestion](https://www.w3.org/WAI/WCAG22/Understanding/error-suggestion.html), [Status Messages](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html) e [Consistent Help](https://www.w3.org/WAI/WCAG22/Understanding/consistent-help.html): critérios de acessibilidade e seus limites. Copy bem escrita sozinha não certifica WCAG.
