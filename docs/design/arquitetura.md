# Arquitetura do Puck: contêineres do fluxo

Fonte desta visão: este documento. O FigJam é projeção (vínculo em [figma.json](figma.json), `fonte: repositorio`). Prova real da fatia 3 da v1.13.0, gerada pelo MCP do Figma em 14/12/2026 com autorização do dono.

Os clientes de IA chamam ferramentas; os hooks PreToolUse do Puck interceptam essas chamadas, inclusive as de MCP. O `fluxo.py` confere etapa e gates e grava estado e trace em `.puck/`; o `registrar-gate.py` roda os gates e consulta CI e PR no GitHub. Os servidores MCP ligam a sessão ao ai-memory, ao Plane e ao Figma.

```mermaid
flowchart LR
    subgraph clientes ["Clientes de IA"]
        claudeCode["Claude Code"]
        codexCli["Codex"]
    end
    subgraph hooksPuck ["Hooks do Puck"]
        hooks["Hooks PreToolUse (guarda-gate, guarda-escrita-papel)"]
    end
    subgraph servicos ["Scripts e servidores"]
        fluxo["fluxo.py"]
        registrarGate["registrar-gate.py"]
        mcpServers["Servidores MCP"]
    end
    subgraph estado ["Estado local"]
        estadoPuck[".puck (estado e traces)"]
        aiMemory["ai-memory (SQLite)"]
    end
    subgraph externos ["Externos"]
        github["GitHub"]
        plane["Plane"]
        figma["Figma"]
    end
    claudeCode -->|"Chama ferramentas"| hooks
    codexCli -->|"Chama ferramentas"| hooks
    hooks -->|"Confere etapa e gates"| fluxo
    hooks -->|"Chamadas MCP"| mcpServers
    fluxo -->|"Roda gates"| registrarGate
    fluxo -->|"Grava estado e trace"| estadoPuck
    registrarGate -->|"Grava resultado"| estadoPuck
    mcpServers -->|"Lê e grava memória"| aiMemory
    registrarGate -.->|"GitHub: CI e PR"| github
    mcpServers -.->|"Plane: cards"| plane
    mcpServers -.->|"Figma: telas e diagramas"| figma
```

O Figma não aceita o tipo C4 do Mermaid; a visão de contêineres usa o layout de arquitetura do FigJam.

**Vínculo pendente:** o registro em `docs/design/figma.json` precisa do `file_key` real, que o gitleaks acusa como chave genérica. A exceção na configuração do gitleaks depende de decisão do dono e da revisão do Neo.
