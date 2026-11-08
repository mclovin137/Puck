# scripts

Utilitários instalados em `~/.agents/scripts/`. Testes em [`tests/`](tests/README.md).

| Arquivo | Função |
|---|---|
| `classificar-mudanca.py` | Pisos determinísticos de nível (leve/normal/crítica) por caminhos |
| `aplicar-template-projeto.py` | Aplica o template de projeto sem sobrescrever arquivos |
| `contexto-tarefa.py` | Monta contexto enxuto de uma tarefa |
| `monitor-tokens.py` | Coletor local de metadados de uso de tokens |
| `gateway-config.py` | Gateway de IA: valida `infra/gateway/gateway.toml`, gera a config do motor, cria a chave local e faz o smoke |
| `auditar-tokens-semanal.py` | Rotina semanal de análise e PR de achados |
