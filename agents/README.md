# agents

Fonte canônica da configuração global de agentes. `manutencao/instalar.sh` copia esta pasta para `~/.agents/`; os adaptadores de cada cliente ficam em [`../clientes/`](../clientes/README.md).

| Item | Conteúdo |
|---|---|
| `AGENTS.md`, `rules.md` | Entrada e política global (níveis leve/normal/crítica) |
| [`agentes/`](agentes/README.md) | Definições dos agentes e subagentes consultivos (Oráculo, Severino, Yoda, Neo, McQueen, Atlas, Hórus...) |
| [`skills/`](skills/README.md) | Skills globais, carregadas sob demanda |
| [`plugins/`](plugins/README.md) | Plugin `fluxo` (skills de método) |
| [`playbooks/`](playbooks/README.md) | Playbooks de consulta: backend, banco, segurança, SRE, documentação |
| [`hooks/`](hooks/README.md) | Guardas e hooks de sessão |
| [`scripts/`](scripts/README.md) | Classificador, coletores de tokens e aplicador de template |
| [`templates/`](templates/README.md) | Modelos copiáveis para projetos novos (CI, docs, arquivos base) |
