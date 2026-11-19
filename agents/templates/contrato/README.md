# Modelo `verificar-contrato`

Testes **públicos** de contrato: rodam contra a API ou CLI local, em arquivo de casos versionado no projeto, executáveis por quem implementa antes de entregar. Cobrem o que o contrato publica (status, envelope de erro, campos obrigatórios, JSON de erro em UTF-8) e pegam cedo defeitos que de outro modo só um avaliador externo encontraria. Não contêm nem substituem o avaliador privado.

## Adotar

1. Copie `verificar-contrato.py` para `scripts/` e `casos.exemplo.json` para `tests/contrato/casos.json`.
2. Reescreva os casos a partir do contrato do projeto (um caso por regra publicada: sucesso, cada erro, campo obrigatório, acentuação).
3. Suba a aplicação local e rode `python3 scripts/verificar-contrato.py tests/contrato/casos.json` (exit 0 = tudo passa). Inclua no `docs/verificacao.md` e, se barato, na CI.

## Regras

- Somente biblioteca padrão; `base_url` obrigatória e só local por padrão (host exato `localhost`, `127.0.0.1` ou `::1`, validado na URL final; `--permitir-remoto` exige autorização). `caminho` começa com `/`; redirects não são seguidos e o proxy do ambiente é ignorado.
- Corpo/saída limitados (`--limite`, 2 MiB) e prazo total por caso (`--timeout`). Lista de casos vazia ou caso sem `espera` é erro (exit 2).
- `utf8: true` falha em corpo não UTF-8, charset diferente de utf-8 declarado e dupla codificação (`Ã©`).
- Não inclua casos, dados ou critérios do avaliador privado; o arquivo é público e versionado.
- Casos CLI usam `comando` e `codigo`; evite comandos destrutivos.

O teste do runner (servidor HTTP falso local, sem rede externa) está em `agents/scripts/tests/test_verificar_contrato.py`.
