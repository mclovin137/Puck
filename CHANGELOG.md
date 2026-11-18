# Changelog

Uma entrada por versão, escrita no PR que vai à `main` e copiada para a mensagem da tag (o workflow `tag-versao.yml` lê a primeira entrada `## vX.Y.Z`). Curto: o que mudou para quem usa, riscos e limites reais, migrações e recuperação, pendências.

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
