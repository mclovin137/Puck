# Avaliação documental do ARTEX na v1.10.0

O parecer do Neo e a comparação do Yoda recomendam usar o ARTEX como referência documental. A melhoria proposta é reunir, no relatório de segurança do Puck, os vínculos entre controle avaliado, evidência, decisão e revalidação. O dono aprovou apenas a melhoria de rastreabilidade documental. [ADR 003](../adr/003-rastreabilidade-evidencias-seguranca.md)

A análise comparou [ARTEX `a0cb6cc`](https://github.com/BaaRai/ARTEX/tree/a0cb6cc2b74880dab9fe11d5aa63fa7ff72a421b) com [Puck `6df4d11`](https://github.com/mclovin137/Puck/tree/6df4d11a6854fec64c0c91cfea5b67c7623dbbf0). Neo leu arquivos selecionados. Instalação, execução e validação dinâmica ficaram fora do escopo.

## Parecer do Neo

- O snapshot contém a AGPL v3. O README declara continuidade comunitária de Autumn-27. A cadeia completa de autoria e a compatibilidade jurídica ficaram sem verificação. [Licença][licenca] · [Procedência declarada][origem]
- Em um dos fluxos, o instalador baixa e executa o instalador do Docker sem fixar o conteúdo baixado. O Compose publica a interface em loopback por padrão e monta o socket do Docker no runner. A configuração do sandbox pede rede interna, usuário sem privilégios e limites de recursos. A leitura comprova a configuração solicitada. A eficácia do isolamento ficou sem teste. [Instalador][instalador] · [Compose][compose] · [Sandbox][sandbox]
- O código cifra cabeçalhos de snapshots. O script de backup comprime o dump e os arquivos examinados, sem etapa de cifragem. A proteção integral das evidências persistidas ficou sem comprovação. [Snapshots][snapshots] · [Backup][backup]

## Comparação do Yoda

| Controle | O que o Puck já cobre |
| --- | --- |
| Escopo, aprovação e orçamento | Autorização do dono e limites de escopo, taxa e duração. [Contrato do executor][executor] |
| Evidência e revalidação | TRACE com identificador imutável, referência ou hash, alcance da prova e redação de dados sensíveis. A triagem é independente e a revalidação usa caso de regressão quando aplicável. [TRACE][trace] · [Triagem][triagem] |
| Conteúdo não confiável | O contrato do Puck orienta o agente a ignorar instruções embutidas em evidências. O ARTEX também orienta o modelo a tratar saídas como dados. A eficácia em execução ficou sem teste. [TRACE][trace] · [Instruções do ARTEX][conteudo] |

O [README do ARTEX][linhagem] descreve o encadeamento de observações e achados. O Puck já registra as partes desse encadeamento. A proposta é reuni-las em uma linha por controle no relatório existente.

| Controle | Caso e commit | Evidência TRACE | Resultado | Decisão e responsável | Revalidação e commit |
| --- | --- | --- | --- | --- | --- |
| Redação de dados sensíveis no relatório | Caso sintético no commit avaliado | ID do registro redigido | Confirmado, inconclusivo ou não avaliado | Decisão da triagem | Novo registro vinculado ao original |

Cada controle declarado avaliado deve apontar para caso, commit e evidência. A síntese explicita a cobertura não exercitada e artefatos indisponíveis, preserva o registro original na revalidação e referencia somente a evidência mínima redigida. A [CI de segurança][retencao] retém seus artefatos por sete dias.

[licenca]: https://github.com/BaaRai/ARTEX/blob/a0cb6cc2b74880dab9fe11d5aa63fa7ff72a421b/LICENSE
[origem]: https://github.com/BaaRai/ARTEX/blob/a0cb6cc2b74880dab9fe11d5aa63fa7ff72a421b/README.md#L1164
[instalador]: https://github.com/BaaRai/ARTEX/blob/a0cb6cc2b74880dab9fe11d5aa63fa7ff72a421b/install.sh#L130
[compose]: https://github.com/BaaRai/ARTEX/blob/a0cb6cc2b74880dab9fe11d5aa63fa7ff72a421b/docker-compose.yml#L94-L127
[sandbox]: https://github.com/BaaRai/ARTEX/blob/a0cb6cc2b74880dab9fe11d5aa63fa7ff72a421b/sandbox/docker.go#L618
[snapshots]: https://github.com/BaaRai/ARTEX/blob/a0cb6cc2b74880dab9fe11d5aa63fa7ff72a421b/db/finding_traffic.go#L227
[backup]: https://github.com/BaaRai/ARTEX/blob/a0cb6cc2b74880dab9fe11d5aa63fa7ff72a421b/scripts/backup.sh#L65-L95
[conteudo]: https://github.com/BaaRai/ARTEX/blob/a0cb6cc2b74880dab9fe11d5aa63fa7ff72a421b/agent/untrusted_prompt.go#L29
[linhagem]: https://github.com/BaaRai/ARTEX/blob/a0cb6cc2b74880dab9fe11d5aa63fa7ff72a421b/README.md#L125-L138
[executor]: ../../agents/agentes/mr-robot.md#autoridade
[trace]: ../../agents/agentes/neo/evidencia-handoff.md#unidade-trace
[triagem]: ../../agents/skills/pentest/SKILL.md
[retencao]: https://github.com/mclovin137/Puck/blob/6df4d11a6854fec64c0c91cfea5b67c7623dbbf0/agents/templates/ci/pentest.yml#L120-L135
