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
| `testar-resumido.py` | Roda testes com log completo em arquivo e imprime só o resumo e as falhas |
| `testar-afetados.py` | Escolhe testes pelo diff (`--rodar` chama o resumido) |
| `fluxo.py` | Estado das etapas de um fluxo (`agents/fluxos/*.json`) e registro de decisão |
| `registrar-gate.py` | Roda o gate da etapa e registra o resultado pelo código de saída |
| `validar-plano.py` | Confere o plano da sessão (`.contexto/<T>-plano.json`) |
