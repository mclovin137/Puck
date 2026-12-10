---
name: padroes-backend
description: Use ao projetar, implementar ou revisar backend — camadas REST→Actor→{Service, Helper, Builder, DAO}, pastas por entidade/função, nomes, DTOs, erros e códigos HTTP, API, Object Calisthenics proporcional, padrões distribuídos e anti-overengineering.
---

# padroes-backend

ADRs e regras do projeto prevalecem; isto é o padrão preferido quando o projeto não decidiu outra coisa. Abra **só** a seção necessária.

## Núcleo (sempre)
- **Fluxo:** `REST → Actor → {Helper, Service, Builder, DAO}`. REST recebe/devolve DTO e mapeia HTTP; Actor orquestra **um** caso de uso; Service/domínio tem a regra, testável sem HTTP e banco; Builder monta objetos; DAO/repositório é o único que fala com o banco, com erro tipado; Helper é puro e sem estado.
- **Pastas:** por entidade, subpasta por função (`<entidade>/{rest,actor,service,builder,dao,helper,dto,dominio}`); `comum/` só para o que mais de uma entidade usa — vigie para não virar depósito.
- **Nomes:** dizem o que a classe faz (`CriarAtivoActor`, `ContaCorrenteDAO`); interface com prefixo `I` quando o projeto adotar; sem abreviações.
- **Contratos:** todo request/response por DTO com allowlist de campos; nunca expor entidade; validar tipo/tamanho/enum na borda; listagem paginada com limite; valores financeiros sem ponto flutuante.
- **Fábrica:** operações irmãs compartilham rota e uma fábrica escolhe o actor — só com 2+ implementações reais.
- **Anti-overengineering:** antes de adicionar camada, padrão, fila, cache ou abstração, responda "o que quebra se eu não criar isto agora?" e "qual dado prova a necessidade?". Sem resposta objetiva, não adicione.

## Consulta sob demanda (guias da base e `references/`)

Guias via `consultar-base` (base global); abra só a seção necessária (`ler <guia> --secao`).

| Assunto | Onde |
|---|---|
| Camadas, pastas, nomes, fábrica, DDD tático | `Engenharia/Guias/Backend e APIs.md`, seção “Camadas de referência (Java, Spring Boot)” |
| DTO, erros tipados, tabela de códigos HTTP, OpenAPI | `Engenharia/Guias/Backend e APIs.md`, seção “Padrão obrigatório de API” |
| Checklist de revisão de backend | `Engenharia/Guias/Backend e APIs.md`, seção “Lista de revisão de backend” |
| Idempotência, outbox/saga, consistência, backpressure, cache, retry, falha parcial | `Engenharia/Guias/Backend e APIs.md`, seção “Decisões de integração e falhas parciais” |
| Banco: consultas, índices, transações, pool (migrações: skill `criar-migration`) | `Engenharia/Guias/Desempenho - concorrencia dados e SQL.md`, seção “Diagnóstico de consultas, transações e pool” |
| Segurança de área sensível | `Engenharia/Guias/Seguranca - fundamentos com condições.md`, seção “Verificar fronteiras em uma alteração” |
| Fronteira de módulo, acoplamento, extração, priorização de refatoração | `Engenharia/Guias/Qualidade - coesao arquitetura e testes.md`, seção “Escolher onde reduzir o custo de mudança” |
| Contrato de API (paginação, filtros, versionamento) | `references/api-design.md` |
| Casos públicos de contrato (status, envelope de erro, UTF-8) executáveis por quem implementa | modelo `~/.agents/templates/contrato/` (`verificar-contrato.py`) |
| Erros, timeouts, retries, fallback, compensação | `references/error-handling.md` |
