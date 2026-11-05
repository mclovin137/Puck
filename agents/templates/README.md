# Templates

Modelos copiáveis para projetos consumidores. São ponto de partida: adapte à stack e ao risco do projeto antes de adotar; nada aqui cria obrigação por existir. Instalados em `~/.agents/templates/`.

| Pasta | Conteúdo | Como usar |
|---|---|---|
| `ci/` | `ci.yml` (code/security/test/architecture review com gate fail-closed) e `pentest.yml` com scripts de escopo e plano ZAP | Ler `ci/README.md`; copiar e adaptar |
| `docs/` | Modelos curtos de `docs/rules.md`, `docs/lib.md` e `docs/verificacao.md` | Copiar para o projeto, substituir os campos entre `<...>` e remover o que não se aplica |

Material de consulta (playbooks e snapshots de projetos doadores) fica em `../referencias/`.
