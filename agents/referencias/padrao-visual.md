# Padrão visual compartilhado

Direção v1: interfaces claras, consistentes e responsivas, com movimento funcional. Dono: usuário; manutenção: Designer e implementador; validação por risco conforme [rules.md](../rules.md). Este é o padrão para interfaces novas dos projetos que adotarem esta configuração. Contrato visual local explícito prevalece; não redesenhar produto existente sem escopo autorizado. Marca, conteúdo e densidade variam; acessibilidade e semântica permanecem.

## Referências visuais e intenção

Capturas fornecidas: login dividido entre apresentação e formulário, navegação lateral, cards sobre fundo neutro, formulários agrupados/abas e timeline de entrega. Aproveitar hierarquia e acompanhamento; não copiar logotipos, ilustrações, dados pessoais ou textos de terceiros. Home do INCRA consultada; dashboard inacessível na consulta, portanto não foi auditado. As capturas de desktop dentro do navegador móvel não comprovam responsividade.

A biblioteca começa com [tokens CSS](../design/tokens.css) e [catálogo interativo](../design/catalogo.html). Nome “Base” é provisório, não marca aprovada. HTML demonstra comportamento local, não componentes Angular empacotados nem backend. O Figma criado anteriormente permanece vazio pelo limite de chamadas do plano; não é fonte de componentes finalizados.

## Fundamentos de uso

- Uma ação principal por contexto; nomes com verbo e resultado. Links navegam, botões executam. Não esconder ações essenciais atrás de hover.
- Navegação previsível, item atual identificado e contexto preservado ao voltar. Informações secundárias podem ser reveladas progressivamente sem esconder requisitos para concluir a tarefa.
- Agrupar campos relacionados, apresentar rótulos persistentes, exemplos e mensagens específicas. Placeholder não substitui label. Preservar o preenchimento após erro.
- Retorno imediato de ação; diferenciar envio recebido, processamento pendente e conclusão real. Não apresentar sucesso antes da confirmação do sistema.
- Evitar confirmações para ações triviais reversíveis; ação destrutiva informa objeto/efeito e oferece cancelamento ou desfazer quando seguro.

## Identidade e tokens

| Aspecto | Padrão inicial | Variação permitida |
| --- | --- | --- |
| Cor de ação | Azul #245CDD no claro; #89ADFF no escuro | Marca pode substituir preservando contraste e papéis semânticos |
| Fundo / superfície | #F4F6FA / branco; #111925 / #192334 no escuro | Não usar branco absoluto como obrigação de todo produto |
| Texto / apoio | #172235 / #58677B no claro; #EDF2FC / #B5C2D4 no escuro | Validar cada par real, incluindo hover e seleção |
| Tipografia | Fonte de sistema; corpo 16 px, linha 1,5; título 20–36 px | Inter quando disponível; sem download obrigatório; tabelas podem usar 14 px se legíveis |
| Espaçamento | 4, 8, 12, 16, 24, 32 e 48 px | Compactar conforme tarefa sem reduzir alvo/foco |
| Forma | Controle 10 px; card 16 px; sombra para elevação | Evitar excesso de cards e sombras decorativas |
| Ícones | Família consistente, traço simples, rótulo quando ambíguo | Ícone decorativo oculto da árvore acessível; botão só com ícone tem nome acessível |

Tokens são a base de valores, não garantia de conformidade. Estados desabilitados continuam compreensíveis; transparência não é a única indicação de indisponibilidade. Bordas decorativas podem ser suaves; contorno necessário para reconhecer um campo deve ser distinguível.

## Contratos dos componentes

| Componente | Estados / comportamento mínimo |
| --- | --- |
| Botão | Default, hover, focus-visible, pressed, disabled; loading quando houver espera. Não duplicar envio; nome/resultado claros |
| Campo / select | Label, valor, ajuda, obrigatório quando aplicável, erro associado; foco visível; autocomplete/inputmode pertinentes. Senha permite colar e gerenciador |
| Card / indicador | Título, valor/unidade, contexto e fonte/tempo quando relevante; card não clicável não recebe papel de botão |
| Navegação / abas | Destino/seleção explícitos; semântica de link para páginas; abas de conteúdo com tablist/tab/tabpanel, setas e ordem de foco |
| Tabela | Cabeçalhos associados, caption pertinente, ordenação anunciada se existir. Lista vazia, erro, filtro sem resultado e carregamento distinguíveis |
| Modal / drawer | Nome acessível, foco inicial pertinente, contenção de foco, Escape e retorno ao acionador; fundo inerte; fechar visível |
| Status / mensagens | Texto além da cor. Sucesso discreto em live region; erro crítico persistente perto do problema, não apenas toast que desaparece |
| Timeline | Lista ordenada, etapa atual identificada, concluído/pendente por texto, data/hora legíveis. Não afirmar “entregue” para etapa futura |
| Gráfico | Rótulos, unidades e alternativas textuais/tabulares; cor não é o único diferenciador |

Não criar todas as variantes/cartões/gráficos para tarefa que não os usa. Reutilizar nativos HTML ou biblioteca acessível existente antes de widget próprio.

## Acessibilidade: meta WCAG 2.2 AA

| Verificação | Aceite |
| --- | --- |
| Texto (1.4.3 AA) | Contraste ≥4,5:1; texto grande ≥3:1 (24 CSS px regular ou aproximadamente 18,67 px em negrito). Não arredondar para aprovar |
| Controles e gráficos (1.4.11 AA) | Partes visuais necessárias para identificar componente/estado ou compreender gráfico ≥3:1 com cor adjacente; considerar exceções da norma |
| Alvos (2.5.8 AA) | Mínimo 24×24 CSS px ou espaçamento/exceções previstos no critério. Preferência do padrão: controles de toque 44×44 px; 44 não é o mínimo AA |
| Teclado / foco | Jornada completa sem mouse, ordem coerente, foco visível e sem armadilha; item focado não fica totalmente oculto por conteúdo autoral (2.4.11 AA) |
| Reflow (1.4.10 AA) | Uso em 320 CSS px sem perda e sem rolagem em duas dimensões; tabelas/mapas essenciais podem ter área própria de rolagem. Texto amplia 200% sem perda |
| Formulários | Nome, instruções e erro associados programaticamente; apontar correção; não depender apenas de cor. Erro não apaga dados válidos |
| Estrutura | HTML semântico, idioma, títulos coerentes, regiões, skip link; nome/papel/valor corretos. ARIA complementa, não conserta controle inadequado |
| Autenticação | Não bloquear colar/gerenciador; respeitar 3.3.8 AA quando aplicável; fornecer alternativa acessível a desafio cognitivo |

Preferência adicional deste padrão: foco de pelo menos 2 px e contraste 3:1, e desligar movimento não essencial por prefers-reduced-motion. Não confundir com requisitos AA: 2.4.13 (aparência do foco) e 2.3.3 (animação por interação) são AAA. A lista é guia das superfícies usuais, não transcrição de todos os critérios AA.

## Movimento para parecer vivo

Movimento comunica causa/efeito, mudança de estado e orientação espacial. Não serve para exigir espera nem atrair atenção continuamente.

| Uso | Valor inicial do padrão | Limite |
| --- | --- | --- |
| Hover/pressed/foco | 140 ms | Mesmo resultado por teclado/toque; foco não depende de animação |
| Abas, abertura/fechamento, feedback | 220 ms | Foco e anúncio não esperam a transição |
| Entrada discreta / progresso atualizado | Até 360 ms | Executar uma vez na mudança; nunca fabricar progresso real |

Durações são escolhas locais, não números prescritos por livros/WCAG. Preferir opacity/transform quando adequado e medir fluidez. Sem parallax, saltos, brilho/loops contínuos ou animação de todos os cards por rotina. Atualização não desloca conteúdo sendo lido. Se houver movimento automático aplicável, oferecer pausa/parada conforme 2.2.2; evitar flashes que violem 2.3.1. Reduzir movimento mantém informação, foco e estado final; não remove feedback textual.

## Aceite proporcional e handoff

Designer entrega componentes/tokens usados, estados, comportamento em larguras pertinentes e aceite visual. Implementador verifica o resultado real; não basta screenshot do Figma. Mudança leve: conferir elemento/estados afetados e contraste quando mudar cor. Componente/fluxo novo: teclado, foco, erros, zoom/reflow, movimento reduzido, semântica e teste automatizado pertinente. Crítica: incluir risco funcional/segurança; estética nunca substitui integridade.

Testes automáticos de contraste/axe detectam parte dos defeitos. Revisão manual de teclado, leitor de tela e uso real continua necessária. Não declarar conformidade WCAG completa com base em teste de tokens, axe sem achados ou screenshot. Não exigir nova suíte/documento/revisão de todas as telas por ajuste local.

A biblioteca não impõe uma stack. Projetos Angular podem adaptar tokens em estilos globais e encapsular componentes já adotados. Não adicionar framework/dependência só para reproduzir o catálogo.

## Fontes e decisões derivadas

Pesquisa de fontes primárias consultadas em 31/10/2026; síntese, sem alegar leitura integral dos livros nem pesquisa com usuários.

| Fonte | Contribuição para o padrão |
| --- | --- |
| Don Norman, [The Design of Everyday Things](https://jnd.org/books/the-design-of-everyday-things-1st-ed/) e [Design as Communication](https://jnd.org/design-as-communication/) | Tornar uso/estado compreensíveis; modelo mental coerente e feedback. Aplicação: nomes claros, etapas explícitas e relação ação/resultado |
| Steve Krug, [Don't Make Me Think, Revisited](https://sensible.com/dont-make-me-think/) | Priorizar facilidade de compreensão e uso web/mobile; aplicação local: navegação previsível e hierarquia escaneável |
| Jakob Nielsen, [10 heurísticas](https://www.nngroup.com/articles/ten-usability-heuristics/) | Consistência, estado visível, prevenção e recuperação de erro; [progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/) para informação secundária |
| NN/g, [The Role of Animation and Motion in UX](https://www.nngroup.com/articles/animation-purpose-ux/) | Movimento com função de orientação/feedback, sem decoração persistente |
| W3C, [WCAG 2.2](https://www.w3.org/TR/WCAG22/) | Meta A+AA; numeração/nível devem ser conferidos na norma |
| WAI: [contraste de texto](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum), [não textual](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html), [alvos](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html), [reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html), [foco não oculto](https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html) | Limiares, contexto e exceções dos critérios; distinguir norma das preferências locais |
| WAI, [modal](https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/) e [notificações de formulário](https://www.w3.org/WAI/tutorials/forms/notifications/) | Padrões de interação/foco e erros acessíveis; APG orienta implementação, não é certificação |
| WAI, [animação por interação](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions) | Preferência de movimento reduzido, explicitamente adicional à meta AA |

## Verificações reproduzíveis da base

Executar `python3 -B -m unittest discover -s agents/design/tests -v` para os pares de contraste prescritos. Servir a raiz do repositório por `python3 -m http.server 8000` e abrir `http://localhost:8000/agents/design/catalogo.html` para experimentar abas, busca, modal, tema e movimento reduzido. Não usar file://: o módulo de tema externo pode ser bloqueado pelo navegador. Os testes de tokens não cobrem cores compostas/transparência nem todas as combinações que um produto pode criar.

Antes de adotar em um produto, verificar pelo menos: jornada por Tab/Shift+Tab/Enter/Escape; retorno de foco do modal; leitor de tela apropriado à plataforma; larguras 320/390/768/1440, zoom e ampliação; modo reduzido; estados de erro/vazio/sucesso. Conferir com conteúdo real, inclusive títulos longos, e sem depender de hover. Não são gates universais para toda manutenção: reaplicar à superfície alterada.

## Acervo visual e prioridade

As [três pranchas aprovadas](../design/referencias/README.md) formam nossa referência de identidade: dashboard/acompanhamento, listagem e login/cadastro com abas. Usá-las no handoff do Designer e na implementação. São propostas gráficas, não prova de comportamento ou medição. Contrato local define campos e regras; tokens e critérios deste padrão prevalecem sobre cores/textos aproximados da imagem. Não reproduzir ilustração ou menu diferente a cada tela: manter a mesma família visual.

## Claro, escuro e preferência do usuário

Novas interfaces desta base oferecem Sistema, Claro e Escuro. Sistema é o inicial; escolha explícita prevalece e pode ser guardada localmente sem dados pessoais. Acompanhar mudanças do sistema somente no modo Sistema. Aplicar antes da primeira pintura quando a arquitetura permitir, sem bloquear renderização; falha de armazenamento não pode impedir uso. Troca preserva formulário, foco, rota e estado.

Usar tokens por papel (superfície, texto, borda, ação, erro, sucesso e seleção), não inversão automática de cores. Ajustar `color-scheme` ao tema efetivo para controles nativos. Conferir texto secundário, placeholders, ícones, gráficos, overlays e estados nos dois temas; não supor que branco sobre o azul claro do escuro passa. Ilustrações e fotos mantêm legibilidade sem inverter conteúdo indiscriminadamente.

Respeitar cores forçadas/alto contraste: não aplicar `forced-color-adjust:none` global; bordas, seleção e foco devem continuar identificáveis com cores de sistema quando necessário. Testar a superfície afetada. Sistema/Claro/Escuro e persistência são escolhas deste padrão, não critérios WCAG. Mecanismos: [CSS Color Adjustment](https://www.w3.org/TR/css-color-adjust-1/) e [prefers-color-scheme](https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-color-scheme).

## Login, cadastro e listagem intuitivos

- Login preserva os campos exigidos pelo produto; permitir colar/gerenciadores, autocomplete correto e mostrar senha com nome/estado acessíveis. Erro genérico de credenciais não revela qual conta existe. Sem autoinscrição/recuperação inventada por conveniência visual.
- Cadastro com abas é divisão de conteúdo, não wizard. Manter rascunho ao alternar; uma aba entra na sequência de Tab e setas percorrem a tablist. Ativação automática só sem atraso perceptível; caso contrário Enter/Espaço ativa. Ao salvar, validar todas as seções pertinentes e revelar aba/resumo/campo com erro; não esconder erro em painel invisível. [APG Tabs](https://www.w3.org/WAI/ARIA/apg/patterns/tabs/) orienta implementação, não cria por si só critério WCAG.
- Não repetir entrada já fornecida no mesmo processo quando puder ser reaproveitada/selecionada, observadas exceções (3.3.7 A). Isso não obriga persistir informações entre sessões. [Redundant Entry](https://www.w3.org/WAI/WCAG22/Understanding/redundant-entry.html).
- Busca/filtros indicam aplicação, contagem, vazio e forma de limpar. Não mover foco a cada resultado nem anunciar cada tecla. Status relevante é anunciado discretamente (4.1.3 AA); mensagem de erro crítica permanece disponível. [Status Messages](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html).
- Paginação preserva filtros/ordenação; ações de linha têm contexto acessível. Seleção em lote informa alcance e quantidade. Exportação esclarece se abrange página, seleção ou filtro; nunca exportar dados além da autorização.
- Em telas estreitas, reorganizar conteúdo sem perder ação principal. Tabela pode ter região rolável rotulada; cards são opção quando preservam relações e ações. Abas não escondem campos necessários para comparação simultânea; usar outra composição se essa for a tarefa.

## Testes adicionais pertinentes

Espaçamento de texto (1.4.12 AA): verificar conteúdo sem corte quando usuário ajustar linha 1,5×, parágrafo 2×, letras 0,12× e palavras 0,16×. São condições de teste, não valores tipográficos obrigatórios. [Text Spacing](https://www.w3.org/WAI/WCAG22/Understanding/text-spacing.html).

Se houver drag-and-drop, fornecer alternativa por ponteiro sem arrastar, salvo exceções; alternativa apenas por teclado não cobre sozinha 2.5.7 AA. [Dragging Movements](https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html).

Modal tem foco contido e retorno; drawer só recebe esse comportamento quando realmente modal. Não usar tabindex positivo para remendar ordem. Para mudança de cor: pares/estados afetados. Para componente novo: semântica, foco/teclado e alvos. Para fluxo novo: rascunho, erros entre abas e ida/volta de foco. Para infraestrutura de tema: Sistema/Claro/Escuro, preferência, controles nativos e cores forçadas. Sem auditoria global repetida a cada ajuste.

## Síntese da pesquisa de UX e temas

Aplicação das fontes ao padrão, sem atribuir a elas nossas medidas de raio, fonte ou duração:

| Fonte complementar | Decisão derivada |
| --- | --- |
| Evan Sunwall, NN/g, [Tabs, Used Right](https://www.nngroup.com/articles/tabs-used-right/) | Poucas seções bem nomeadas do mesmo registro; evitar esconder conteúdo que precisa de comparação simultânea |
| [Apple HIG: Dark Mode](https://developer.apple.com/design/human-interface-guidelines/dark-mode) | Adaptar superfícies, ativos e hierarquia ao escuro; borda/superfície distinguem elevação sem depender só de sombra |
| [Material: Color roles](https://m3.material.io/m3/pages/color-roles) | Definir pares conteúdo/superfície e papéis de estado, sem copiar uma paleta do framework por obrigação |
| [Apple HIG: Motion](https://developer.apple.com/design/human-interface-guidelines/motion) e NN/g motion | Animação comunica resposta/orientação; sem atraso artificial ou movimento universal em abas/navegação |

Ao voltar de uma ficha à listagem, preservar filtro, ordenação e página quando fizer parte da jornada. Busca vazia, sem resultado e falha são situações distintas. Contagem e filtros ativos devem ser visíveis. Feedback fica próximo da ação; informação necessária não pode desaparecer apenas em toast. Esses comportamentos são aplicações locais das heurísticas, não novas funcionalidades automáticas de cada produto.

Estado da base: as imagens incluem login/cadastro/listagem; o catálogo executável demonstra componentes e tema. Ele ainda não implementa um cadastro completo multiaba, login real ou listagem com paginação de servidor. O Figma não tem biblioteca finalizada. O projeto consumidor só declara componente pronto depois de implementar e verificar o contrato pertinente.

## Mensagens, orientação e escrita

Aplicar o [guia de conteúdo de interface](conteudo-interface.md) ao criar/alterar avisos, erros, ajuda e textos. Explicar estado verdadeiro e ação possível, preservar dados, preferir ajuda contextual e linguagem clara; sem tutorial obrigatório ou nova documentação por ajuste local.
