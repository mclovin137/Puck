# manutencao

Scripts de manutenção deste repositório (não são instalados).

| Arquivo | Função |
|---|---|
| `instalar.sh` | Repositório → máquina, com backup |
| `exportar.sh` | Máquina → repositório, sem credenciais nem dados locais |
| `filtrar-hooks.py` | Usado pelo exportador: só hooks do Puck entram no template |
| `sincronizar-diario.sh` | Rotina diária dos timers (fetch e aviso, sem push em `main`) |
| `verificar-config.py` | Valida arquivos, modelos, links e workflows |
| `verificar-instalacao.py` | Compara `agents/` com `~/.agents` (só leitura; skills do ai-memory são externas) |
| `listar-branches-orfas.py` | Lista branches já mescladas em `dev` ou `main` (inclusive por squash), sem PR aberto, sem tag e com o último commit a 30+ dias (`--dias`). Só lê pelo `gh api`; não apaga nada (INC-02) |
| `revisar-arquitetura.py`, `arch-fitness.config.json` | Adaptador de arquitetura da CI |
| `politica-classificacao.json` | Pisos de nível por caminho (usado pelo classificador) |
| `gerar-governanca-svg.py`, `gerar-diagramas.py` | Geram os diagramas de `docs/assets/` |
