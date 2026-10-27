---
name: lgpd
description: Apoio técnico-normativo em LGPD (Lei 13.709/2018) para os agentes deste projeto — arquiteto, security, backend-dev, qa. Consultar ao desenhar/revisar qualquer fluxo que toque dado de pessoa natural (usuário, tutor, veterinário, revisor), ao classificar dados de um novo schema/endpoint, e obrigatoriamente na auditoria de privacidade (docs/roles.md §6.4, item 9 — dados sensíveis em logs).
---

# LGPD — apoio técnico-normativo (não é parecer jurídico)

> Referência de consulta para os agentes do projeto. Não substitui avaliação jurídica formal se o
> projeto crescer para tratamento de dado pessoal em volume/sensibilidade relevante (ex.: contas de
> usuário, pagamento, dado de saúde humana). Cruzar sempre com `docs/playbook-security.md §19` (Logs,
> PII e LGPD) e com `docs/doc.md §7` (NFR de compliance declarado do projeto).

## Conceitos-chave (Art. 5º, LGPD)

| Termo | Definição prática | Aplicação no Freya |
|---|---|---|
| **Dado pessoal** | Informação relacionada a pessoa natural identificada ou identificável | IP, e-mail, nome de tutor/vet — **não** o nome da doença ou do sintoma do animal |
| **Dado sensível** | Origem racial/étnica, convicção religiosa, opinião política, saúde ou vida sexual, dado genético/biométrico — da **pessoa natural titular** | Sintoma do **animal** não é dado sensível do tutor; só vira relevante se o texto livre revelar dado de saúde do próprio humano |
| **Dado anonimizado** | Sem possibilidade de reversão à identificação por meios razoáveis e disponíveis (Art. 12) | Consulta sinais→doenças hoje: sem persistência de identidade — mas ver ressalva de IP/log abaixo |
| **Pseudonimização** | Identificação reversível só com informação adicional mantida separada (Art. 13, §4º) | Padrão a adotar **se** E08 (contas) nascer: referência opaca no domínio clínico, identidade em tabela/serviço apartado |
| **Controlador / Operador** | Quem decide o tratamento / quem trata em nome do controlador | Freya (o projeto) é controlador dos dados operacionais (logs); não há operador terceiro hoje |

## Bases legais aplicáveis (Art. 7º) — hoje e no crescimento do projeto

| Situação atual/futura | Base legal recomendada | Observação |
|---|---|---|
| Logs técnicos mínimos (IP, timestamp, correlation ID) para operação/segurança da API | **Legítimo interesse (Art. 7º, IX)** | Proporcional, finalidade restrita a operação/segurança; não exige consentimento, mas exige transparência (política de privacidade) e retenção curta documentada |
| Consulta sinais→doenças em si (sem conta) | **Nenhuma base necessária** | Não há dado pessoal tratado no conteúdo da consulta — é dado sobre o animal, resolvido contra um catálogo clínico público |
| Futuro: conta de usuário (E08) | **Execução de contrato (Art. 7º, V)** para dados essenciais à conta; **consentimento (Art. 7º, I)** para o que for opcional (ex.: marketing, histórico salvo) | Consentimento deve ser específico, informado, destacado — nunca pré-marcado |
| Futuro: dado de saúde humana (se o produto expandir para o tutor, não o animal) | **Tutela da saúde (Art. 7º, VIII) ou consentimento específico (Art. 11)** | Dado sensível — regime mais restrito; sinalizar como decisão de produto que exige novo ADR + parecer jurídico |

## Princípios (Art. 6º) — checklist de aplicação

- **Finalidade**: cada dado coletado tem propósito explícito e declarado (docs/doc.md/PRD) — proibido "coletar porque pode ser útil depois".
- **Adequação**: o tratamento é compatível com a finalidade informada ao titular.
- **Necessidade** (minimização): limitar ao mínimo necessário à finalidade — é o princípio central desta análise. Pergunta de bolso: *"se este dado vazar amanhã, algum humano é identificável ou prejudicado?"* Se a resposta for sim e o dado não for essencial à operação, ele não deveria existir.
- **Livre acesso**: titular pode consultar facilidade e forma do tratamento.
- **Qualidade dos dados**: exatidão, clareza, relevância, atualização.
- **Transparência**: informações claras sobre o tratamento (política de privacidade do app).
- **Segurança**: medidas técnicas contra acesso não autorizado, vazamento, destruição indevida.
- **Prevenção**: medidas para evitar dano, não só reagir.
- **Não discriminação**: proibido tratamento para fins discriminatórios/abusivos.
- **Responsabilização e prestação de contas**: demonstrar (documentar) a adoção de medidas eficazes — é o papel do plano de auditoria contínua (ver abaixo).

## Direitos do titular (Art. 18) — o que fazer quando NÃO há dado pessoal armazenado

Enquanto a consulta clínica permanecer anônima (sem conta, sem persistência de identidade), a maior parte
destes direitos é **estruturalmente satisfeita por design** — não há o que acessar, corrigir, portar ou
eliminar porque nada foi guardado. Isso deve ser **documentado explicitamente** (não presumido) como a
estratégia de conformidade: privacy by design > processo de atendimento a titular.

| Direito | Hoje (consulta anônima) | Se E08 (contas) existir |
|---|---|---|
| Confirmação de tratamento / acesso | N/A — nada tratado além de log operacional agregável | Endpoint de exportação dos dados da conta |
| Correção | N/A | Fluxo de edição de perfil |
| Anonimização/bloqueio/eliminação | N/A | Exclusão de conta = purga real (não soft-delete disfarçado) |
| Portabilidade | N/A | Export em formato estruturado |
| Eliminação de dado tratado com consentimento | N/A | Revogação de consentimento aciona purga do dado opcional |
| Informação sobre compartilhamento com terceiros | Nenhum compartilhamento hoje | Declarar todo processador terceiro (ex.: provedor de push) |

## Checklist de minimização para toda feature nova

1. Este dado é **necessário à finalidade declarada** ou é "bom ter"? Se for a segunda opção, não coletar.
2. Existe forma de resolver a necessidade **sem identificar** a pessoa (ex.: contador agregado em vez de log individual)?
3. Se o dado tiver que existir, ele pode ficar **fora do banco principal** (log de vida curta) em vez de persistido?
4. Se precisar persistir, a tabela de identificação está **segregada** da tabela de domínio/negócio (permitindo dump do domínio sem religar a pessoa)?
5. Retenção está **definida e documentada** (dias/meses), não "para sempre por padrão"?
6. Está coberto por `playbook-security.md §19` (redação de log) e pelo item 9 da auditoria (docs/roles.md §6.4)?

## Quando escalar para ADR ou parecer jurídico

- Mudança que introduz a **primeira tabela de identificação de pessoa** (conta, e-mail, telefone) — proponha ADR (criação só com autorização do usuário, CLAUDE.md invariante 3).
- Qualquer tratamento de **dado sensível de humano** (saúde, biometria) — pare e escale ao usuário antes de prosseguir; não é decisão que os agentes fecham sozinhos.
- Qualquer intenção de **compartilhar dado com terceiro** (analytics de terceiro, provedor de e-mail transacional) — mapear base legal e atualizar política de privacidade antes de integrar.
