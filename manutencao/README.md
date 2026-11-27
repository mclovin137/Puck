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
| `revisar-arquitetura.py`, `arch-fitness.config.json` | Adaptador de arquitetura da CI |
| `politica-classificacao.json` | Pisos de nível por caminho (usado pelo classificador) |
| `gerar-governanca-svg.py`, `gerar-diagramas.py` | Geram os diagramas de `docs/assets/` |
