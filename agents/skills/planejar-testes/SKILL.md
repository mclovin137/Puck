---
name: planejar-testes
description: Use quando precisar definir cenários, roteiro, categorias, massa de dados e quantidade justificável de testes por contrato e risco; não substitui execução, TDD ou investigação de bug.
---

# Planejar testes

Patrick Jane organiza a estratégia; Sherlock esclarece requisito ausente e Severino implementa as provas. Aplicar a política do projeto e as prioridades segurança, desempenho, qualidade do código e velocidade de entrega. Reaproveitar proteção existente: ajuste leve já coberto não exige plano separado ou testes novos por rotina. Em repositório ativado, o briefing leva a [ficha](../../templates/docs/ficha-delegacao.md) no formato exato.

## Do contrato ao roteiro

Localizar requisito/aceite e fronteira afetada. O comportamento atual não define sozinho o correto. Identificar falhas plausíveis e impacto; resolver lacuna que muda o esperado antes de automatizá-lo. Sem inventar probabilidade numérica ou regra do negócio.

Para cada cenário útil, registrar no artefato existente:

`ID | contrato/risco | pré-condição e dados | ação/roteiro | esperado e efeitos proibidos | nível/etiquetas | isolamento/limpeza | evidência ou pendência`.

Escolher técnicas conforme a pergunta: partições de entrada, valores de fronteira, tabela de decisão, transições/sequências, falha de dependência e interleavings concorrentes. Usar casos de sucesso, erro, validação, autorização e recuperação quando forem pertinentes. Identificar o oráculo independente: contrato, resultado revisado, invariante ou relação entre execuções; não calcular o esperado chamando a própria função sob teste.

## Categorias e quantidade

Escolher o nível que exercita a fronteira necessária: unidade, integração, contrato ou ponta a ponta. Etiquetas como segurança, negativo, regressão e concorrência podem se sobrepor. Desempenho exige workload, ambiente, distribuição, recurso e limite justificáveis; tempos de outro projeto não viram SLO. Pentest exige escopo e autorização próprios.

Quantidade é consequência dos cenários e riscos, sem cota por classe/endpoint, percentual universal ou obrigação de testar todas as combinações. Explicar o que cada caso acrescenta e quais combinações relevantes ficaram pendentes.

Relatar separadamente **casos lógicos únicos**, itens parametrizados/coletados e execuções/tentativas. Um caso com várias etiquetas conta uma vez; repetir para diagnóstico ou idempotência não cria nova regra. Conferir a descoberta real do runner quando houver renomeação ou mudança de parametrização.

**Exemplo ilustrativo:** dois cenários em três configurações podem gerar seis execuções, mas continuam dois cenários lógicos se o esperado e a condição protegida forem os mesmos. Outra configuração pode revelar condição nova e justificar outro caso.

## Massa, repetibilidade e limites

Preferir dados sintéticos mínimos, com propósito, origem, estado inicial e esperado revisável. Definir identidades/recursos distintos quando houver autorização e valores que distingam as partições aplicáveis. Não copiar dados pessoais, segredos ou produção para “dar realismo”.

Controlar relógio, seed, diretório, processo, portas e estado compartilhado quando influenciarem o cenário. Planejar limpeza inclusive após falha parcial; não compartilhar parâmetros mutáveis entre execuções inadvertidamente. Para disputa concorrente, usar eventos/barreiras e espera por condição com prazo, em vez de depender de um sleep favorável.

Dizer quais dependências são simuladas e qual fronteira real ainda precisa de prova. Status interno, cobertura, snapshot, mutação ou resultado verde após retry não comprovam sozinhos suficiência. Separar bug do produto, falha do teste e indisponibilidade do ambiente; preservar a primeira falha para diagnóstico.

## Entrega

Entregar roteiro priorizado, massa e preparação/limpeza, quantidade com unidade explícita, critérios de entrada/saída e riscos residuais. Distinguir planejado, implementado, executado, aprovado e bloqueado. A estratégia não autoriza executar contra produção ou terceiros nem adicionar ferramenta paga. Usar `tdd-workflow`, `e2e-testing`, `security-audit` ou `performance-audit` quando o trabalho correspondente começar; não carregar todas por rotina.
