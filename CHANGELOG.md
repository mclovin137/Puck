# Changelog

Uma entrada por versão, escrita no PR que vai à `main` e copiada para a mensagem da tag (o workflow `tag-versao.yml` lê a primeira entrada `## vX.Y.Z`). Curto: o que mudou para quem usa, riscos e limites reais, migrações e recuperação, pendências.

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
