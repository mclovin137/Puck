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

## Consulta sob demanda (`~/.agents/playbooks/` e `references/`)
| Assunto | Onde |
|---|---|
| Camadas, pastas, nomes, fábrica, DDD tático, checklist de revisão | `~/.agents/playbooks/playbook-backend.md` §A |
| DTO, erros tipados, tabela de códigos HTTP | §B |
| Object Calisthenics proporcional | §C |
| OpenAPI e anti-drift | §D |
| Checklist de arquitetura de 8 perguntas e anti-overengineering | §20–21 |
| Idempotência, outbox/saga, consistência, backpressure, cache, rate limit, evolução de esquema, backfill | §1–19 |
| Banco: modelagem, índices, concorrência | `~/.agents/playbooks/playbook-database.md` (migrações: skill `criar-migration`) |
| Segurança de área sensível | `~/.agents/playbooks/playbook-security.md` |
| Fronteira de módulo, acoplamento, extração, priorização de refatoração | `~/.agents/playbooks/playbook-coesao-acoplamento.md` |
| Contrato de API (paginação, filtros, versionamento) | `references/api-design.md` |
| Casos públicos de contrato (status, envelope de erro, UTF-8) executáveis por quem implementa | modelo `~/.agents/templates/contrato/` (`verificar-contrato.py`) |
| Erros, timeouts, retries, fallback, compensação | `references/error-handling.md` |
