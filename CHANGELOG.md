# Changelog

Uma entrada por versão, escrita no PR que vai à `main` e copiada para a mensagem da tag (o workflow `tag-versao.yml` lê a primeira entrada `## vX.Y.Z`). Curto: o que mudou para quem usa, riscos e limites reais, migrações e recuperação, pendências.

## v1.4.0 — 2026-11-19 · skills, medição e endurecimento

- **Mudou:** `planejar-implementacao` incorporada à `refinar-tarefa`; `grilling` virou o modo "estressar decisão" da `explorar-ideia`; `pr-audit` aponta para o checklist do `security-audit`; skills novas `consultar-base`, `curar-fonte` e `rodar-evals`; `humanizer` com limiar de ~300 palavras (#56). Versão sem teto fixo de 10 tasks: agrupar por tema e risco, PRs de até 30 arquivos (#57, decisão do dono de 19/11). `contexto-tarefa novo` aceita `--task-id`/`--fase` e `encerrar` exige `--resultado`; telemetria com nome único por skill e papel, sessão principal atribuída ao Oráculo e metas por grupo (executa: turnos por arquivo; revisa e decide: contexto e respostas); `skillOverrides` documentado para desligar skills por projeto no Claude Code (#58). Hook de escrita nega `.contexto/.docflow` e segredo em `.contexto/` para papéis restritos; vetos explícitos do Jarvis em redes; o instalador mescla hooks em vez de sobrescrever o `settings.json`, preserva hooks de terceiros e chaves locais, remove `disableAllHooks`/`allowManagedHooksOnly` e aborta com `bypassPermissions`; checagem de que adaptadores Atlas e Hórus não sobram (#55).
- **Riscos e limites:** a checagem de segredo do hook olha só o texto novo de cada chamada (edição fracionada, `github_pat_` e base64 passam); o gitleaks no push é a barreira final. Chaves só locais executáveis (`statusLine`, `apiKeyHelper`) são preservadas e listadas no fim da instalação para conferência. Abortar por `bypassPermissions` deixa `~/.agents` atualizado e o settings antigo, com backup. No Codex não há desligamento de skill por projeto.
- **Migrações e recuperação:** reinstalar com `manutencao/instalar.sh` (agora sem apagar hooks de outros projetos). Para voltar, reinstalar a partir da tag v1.3.0. Quadros abertos antes da versão sem `--task-id` seguem válidos, com aviso.
- **Pendências:** remover `atlas`/`horus` do hook quando ele negar papel desconhecido; KB-v1 do Puck IA (camadas, frontmatter, notas por papel e cartões) para as skills `consultar-base` e `curar-fonte` terem base; rodar os 22 casos com `rodar-evals`.

## v1.3.0 — 2026-11-19 · fronteiras e equipe

- **Mudou:** hook `guarda-escrita-papel.py` (PreToolUse, matcher em todas as ferramentas) impõe no Claude a fronteira por papel de subagente: allowlist de ferramentas; Yoda escreve só em `docs/adr`, `docs/arquitetura` e `.contexto`; Neo só em `.contexto`; Sherlock em `docs/prd` e `.contexto`; McQueen e Spock sem escrita; Monitor, PowerShell, MCP, Agent e Skill negados a papéis restritos (#48). Yoda ganha Write/Edit e perde Bash; Spock e Sherlock com `tools:` explícito. Atlas incorporado ao McQueen (desempenho de sistema e de dados); Hórus vira a skill `observabilidade`; diagnóstico de redes passa do Neo ao Jarvis (#49). Equipe em coordena/decide/revisa/executa, "quem executa não aprova", seção "Base do domínio" nos 12 papéis, critério para papel novo e Macintyre cancelado (#50). `docflow.py` e `contexto-tarefa.py` chamam git com ambiente limpo; no `docflow.py` (hook de Stop), só após o opt-in e conferindo a raiz; `exportar.sh` preserva `effortLevel` (#51). Nomes residuais de Ultron trocados por Spock.
- **Riscos e limites:** o fail-closed do hook vale só para erro dentro do Python (timeout ou `python3` ausente deixam passar); instalação parcial com o settings sem o script bloqueia todas as ferramentas. Bash de Neo e Spock não é confinado. Tyrion continua sem Bash (o Claude não restringe comando por agente). O A0/A1 do diagnóstico de redes do Jarvis e "quem executa não aprova" valem por instrução/processo. Fronteira só no Claude; no Codex vale o sandbox.
- **Migrações e recuperação:** reinstalar com `manutencao/instalar.sh` (remove adaptadores `atlas`/`horus` e os arquivos de redes antigos do Neo). `atlas` e `horus` continuam restritos no hook por compatibilidade. Para voltar, reinstalar a partir da tag v1.2.0.
- **Pendências:** remover `atlas`/`horus` do hook com condição (v1.4.0); fusões de skills, `consultar-base`, `curar-fonte`, `rodar-evals`, limiar do `humanizer` e telemetria (v1.4.0); notas `Engenharia/Papeis/` e cartões do acervo (KB-v1 do Puck IA).

## v1.2.0 — 2026-11-18 · equipe por domínio, especialistas e síntese documental

- **Mudou:** a equipe passa a separar agentes de domínio (Oráculo, Yoda, Neo, Sherlock, Patrick Jane, Zima Blue e Tyrion) de subagentes de execução; Tyrion substitui Leonardo da Vinci em comunicação, documentação, artefatos e C4 (#41). Ultron vira Spock na análise de tokens, com aliases históricos preservados (#42, #43). Entram McQueen (desempenho), Atlas (dados) e Hórus (observabilidade) como consultivos somente leitura (#44). Novas skills `documentar-projeto` e `planejar-testes`, com Stop documental opcional por projeto e recibo por sessão (#45). Playbook de coesão, acoplamento e trade-offs (#39) e sincronização da configuração de IA da máquina (#38).
- **Riscos e limites:** muda configuração de agentes e hooks (`clientes/claude/settings.json`, `clientes/codex/hooks.json`); o Stop documental só age em projeto com opt-in e quadro vinculado à sessão. Yoda e Neo continuam com Bash no Claude e "somente leitura" só por instrução: a imposição por hook está planejada para a v1.3.0. McQueen, Atlas e Hórus serão consolidados na v1.3.0 (decisão D4 do dono, 18 nov).
- **Migrações e recuperação:** reinstalar com `manutencao/instalar.sh`; para voltar, reinstalar a partir da tag v1.1.1. O nome `ultron` continua aceito como alias.
- **Pendências:** fronteiras de escrita por papel, remoção de `ultron/`, seção "Base do domínio" nos papéis e consolidação para 12 papéis (v1.3.0); fusões de skills e telemetria (v1.4.0).

## v1.1.0 — 2026-11-08 · tag automática

- **Mudou:** toda integração na `main` com a CI completa verde recebe tag `vX.Y.Z` pelo workflow `tag-versao.yml`, sem pedir autorização; entram também a seção de interação, artefato e revisão (estilo EGM) e o compacto no lugar de parar na sessão longa.
- **Riscos e limites:** o workflow usa `contents: write` só nesse job; cria apenas a tag, sem release, publicação nem deploy; a tag do `GITHUB_TOKEN` não dispara outros workflows.
- **Migrações e recuperação:** nenhuma; tag errada se corrige apagando-a com autorização explícita e recriando.
- **Pendências:** modelo do workflow para projetos consumidores.

## v1.0.0 — 2026-11-08 · fluxo por versão e revisão estilo EGM

- **Mudou:** fluxo por versão (`dev` → `main`), agentes, skills, CI rápida e completa, Ultron, e a seção "Interação, artefato e revisão" em `agents/rules.md`.
- **Riscos e limites:** `main` sem proteção de branch no plano atual; revisão da promoção feita pelo dono.
- **Migrações e recuperação:** nenhuma.
- **Pendências:** CHANGELOG e roadmap criados depois da tag.
