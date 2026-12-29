# v1.13.0 — Refinamento: MCP do Figma para documentação do produto

Refinamento da v1.13.0 (11/12/2026), com decisões do dono registradas em 12/12/2026 na seção 2.1.

## 1. Fatos conferidos em 11/12/2026

- **O conector funciona numa sessão do Claude na nuvem.** O `whoami` do MCP oficial do Figma respondeu com o time do dono no plano **Starter**, assento **Full**, papel admin. Nenhuma outra ferramenta foi chamada e nada foi lido ou escrito em arquivo.
- **Cota do plano.** A [página de limites do MCP](https://developers.figma.com/docs/figma-mcp-server/rate-limits-access/) não lista cota para assento Full ou Dev no Starter; assentos View e Collab têm até 20 chamadas por mês em qualquer plano; no Professional, assento Full ou Dev tem até 200 por dia e 10 por minuto. Ferramentas que escrevem em arquivos (`create_new_file`, `generate_figma_design`, `add_code_connect_map`) e o `whoami` não contam. A página avisa que os limites podem mudar.
  - **Consequência:** no Starter, a leitura de design (`get_design_context`, `get_screenshot`, `get_metadata`) fica, na prática, sem cota para o uso do dia a dia. Escrever diagramas e telas novas continua possível. Mudar de plano é custo novo e só acontece com autorização do dono.
- **Quem já tem acesso hoje.** No Claude, a Zima Blue é papel livre no `guarda-escrita-papel` e não tem `tools:` no adaptador, então já pode chamar qualquer ferramenta do Figma, inclusive as de escrita, quando o conector estiver ligado. O Tyrion é restrito e só tem as leituras do ai-memory em MCP, então não alcança o Figma. No Codex não há configuração do Figma no repositório.
- **O texto do papel** (`agents/agentes/zima-blue.md`) já orienta inspecionar antes de editar, devolver links e IDs de nós e declarar quando o Figma não foi alterado.

## 2. Decisões propostas

| ID | Ponto do roadmap | Proposta | Alternativa |
| --- | --- | --- | --- |
| D1 | Quais documentos usam o Figma | Só **diagramas** (fluxos, jornadas e C4 complementar, em FigJam) e **telas de referência** para handoff. O repositório continua fonte de verdade: o diagrama em Mermaid ou C4 fica em `docs/`, e o Figma é uma projeção dele | Usar o Figma como fonte das telas e gerar a documentação a partir dele (exige leitura frequente, que o Starter não cobre) |
| D2 | Papéis e escrita | Zima Blue lê e escreve, só nos arquivos listados no vínculo (D3). Tyrion pede o diagrama à Zima Blue, sem acesso direto nesta versão | Dar ao Tyrion as ferramentas de diagrama (`generate_diagram`) por allowlist nominal no hook |
| D3 | Vínculo repositório ↔ Figma | Arquivo `docs/design/figma.json` com, por item: documento do repositório, `fileKey`, `nodeId`, finalidade e commit da última sincronização. Um validador offline confere formato, duplicidade e se o documento de origem existe | Links soltos dentro de cada documento (sem conferência) |
| D4 | Clientes | Claude primeiro (cliente principal, decisão do T12). Codex só depois de conferir se o servidor remoto do Figma funciona lá, com prova própria | Exigir paridade desde o início |
| D5 | Guarda | O `guarda-escrita-papel` passa a negar ferramentas de escrita do Figma quando o `fileKey` do pedido não estiver no vínculo, para todos os papéis; leitura segue livre para a Zima Blue | Confiar só no texto do papel (como hoje) |
| D6 | Plano | Começar no Starter, só com escrita (diagramas e telas novas). Reavaliar o upgrade quando a leitura fizer falta num projeto real | Fazer o upgrade antes de começar |

**Cuidado com repositório público:** o Puck é público. O `fileKey` não é credencial, mas identifica o arquivo; se o compartilhamento do arquivo estiver aberto por link, quem lê o repositório consegue abrir. O vínculo só deve citar arquivos com compartilhamento restrito, e o validador avisa quando o repositório for público.

## 2.1 Decisões do dono (12/12/2026)

- **D6 — plano:** fazer o upgrade para também ler designs. É custo novo autorizado pelo dono; a contratação é dele. A leitura (`get_design_context`, `get_screenshot`, `get_metadata`) entra no escopo.
- **D1 — uso:** os dois. Diagramas seguem com o repositório como fonte e o Figma como projeção; **telas passam a ter o Figma como fonte**, lidas para implementar. O vínculo ganha o campo `fonte` (`repositorio` ou `figma`) por item.
- **D2 — Tyrion:** acesso direto às ferramentas de diagrama (`generate_diagram`, `get_figjam`), por allowlist nominal no `guarda-escrita-papel`. Continua restrito para o resto. Crítico, com o Neo.
- **D4 — Codex:** entra nesta versão. A fatia 4 deixa de ser condicional e precisa provar o servidor remoto do Figma no Codex.

## 3. Fatias

| Fatia | Nível | Entrega | Depende de |
| --- | --- | --- | --- |
| 1 | normal | Contrato de `docs/design/figma.json` (com `fonte` por item), validador offline com testes e trecho no texto da Zima Blue e do Tyrion | Aceite de D3 |
| 2 | crítica | D5 e D2 no `guarda-escrita-papel`: escrita do Figma só com `fileKey` do vínculo; Tyrion liberado só nas ferramentas de diagrama; testes com payloads sintéticos; rodada do Neo | Fatia 1; confirmar no cliente real o nome das ferramentas e o campo do `fileKey` no payload |
| 3 | normal | Prova real: um diagrama C4 do próprio Puck gerado em FigJam e uma tela lida do Figma para implementar, ambos registrados no vínculo e conferidos pelo validador | Fatia 2; upgrade do plano; autorização do dono para escrever no Figma dele |
| 4 | crítica | Codex: adaptador, prova do servidor remoto do Figma e paridade na matriz | Prova da fatia 3 |

**Revisão do Neo (antes da fatia 2 valer):** a credencial fica no cliente (OAuth do conector), nunca no repositório; a escrita externa é limitada pelo vínculo; e o envio de conteúdo do projeto ao Figma (código ou telas no `generate_figma_design`) precisa de regra própria. A proposta é proibir enviar código de projeto privado e aceitar só diagramas derivados de `docs/`.

## 4. Aceite da versão (alinhado às decisões de 12/12/2026)

- Validador do vínculo com testes (formato, duplicidade, documento de origem ausente, symlink em pais, `fonte: repositorio | figma`, aviso de repositório público).
- Guarda com testes: escrita no Figma é fail-closed (nega sem `fileKey`, com `fileKey` fora do vínculo ou aliases) para qualquer papel; leitura da Zima Blue passa; Tyrion tem allowlist nominal das ferramentas de diagrama; demais papéis restritos continuam sem Figma.
- Regra explícita nos papéis (Zima Blue, Tyrion e Codex): não enviar código de projeto privado ao Figma sem autorização do dono.
- Prova real da fatia 3 com o link e o `nodeId` registrados (e pendência explícita de leitura de tela real quando pendente).
- Configuração do Codex com confirmação humana obrigatória para escrita e paridade documentada em `docs/guias/paridade-clientes.md`.
- Rodada do Neo nas fatias críticas (2, 3 e 4). CI completa no PR de promoção.

## 5. Perguntas para o dono

Respondidas em 12/12/2026 (seção 2.1).
