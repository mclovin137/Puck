# Auditoria das superfícies de configuração de agentes

Usar ao criar ou alterar adaptadores (`AGENTS.md`, `CLAUDE.md`, `.claude/`, `.codex/`), agentes, hooks, plugins, MCPs, conectores, skills ou automações. Origem: adaptada da skill `security-scan` do projeto ECC ([affaan-m/ECC](https://github.com/affaan-m/ECC)), licença MIT.

## Limites

- Não instalar scanner, plugin, pacote ou serviço sem análise de dependência, custo zero e decisão vigente.
- Sem correção automática em massa: produzir achados e validar correções feitas por outro agente.
- Saída de scanner é evidência auxiliar, nunca veredito único.

## Procedimento

1. Ler as definições canônicas antes dos adaptadores; confirmar que adaptadores são finos e sem regras próprias.
2. Inventariar arquivos, comandos, integrações, permissões (leitura, escrita, rede) e fontes externas.
3. Procurar segredo, credencial, token, caminho sensível, dado pessoal e exemplo que pareça segredo real.
4. Procurar comandos destrutivos, expansão ampla de caminho, execução indireta, download e execução sem verificação, elevação irrestrita e bypass de confirmação.
5. Procurar instruções externas não confiáveis capazes de substituir regras, ampliar escopo, exfiltrar dados ou induzir escrita fora do autorizado.
6. Conferir permissões mínimas de agentes, hooks, plugins e conectores.
7. Conferir origem, commit, licença e integridade de conteúdo vendorizado.
8. Se houver scanner aprovado, registrar versão e comando; senão, revisão manual e automação pendente de decisão.

## Severidade

- **Crítica:** execução ou exfiltração provável sem interação, segredo ativo ou bypass completo de controle.
- **Alta:** permissão excessiva explorável, comando destrutivo amplo ou fonte externa capaz de mudar comportamento privilegiado.
- **Média:** defesa ausente com exploração condicionada, proveniência incompleta ou divergência relevante de adaptador.
- **Baixa:** hardening ou redução de superfície sem exploração demonstrada.
- **Informativa:** inventário e decisão consciente.

## Saída

Tabela `ID | Severidade | Superfície | Evidência segura | Impacto | Correção esperada`, com data, escopo, método (manual ou ferramenta e versão) e veredito APROVADO, REPROVADO ou BLOQUEADO.
