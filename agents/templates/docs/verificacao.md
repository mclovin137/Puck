# Comandos de verificação

Este arquivo guarda comandos e alcance, não histórico de resultados. Evidências executadas pertencem à PR, com SHA e limitações. Pré-requisitos: <ferramentas e versões mínimas>.

| Comando, na raiz | O que comprova | Limite |
| --- | --- | --- |
| `<comando de testes>` | <o que cobre> | <o que não cobre> |
| `<comando de lint/build>` | <o que cobre> | <o que não cobre> |
| `gitleaks dir --redact .` | Scanner de segredos no diretório | Não substitui a guarda de commits antes do push |

Descrever aqui como o CI separa os checks (code, security, test, architecture) e qual job é o gate. Scripts de CI falham quando a verificação não puder rodar; ausência de ferramenta não é sucesso.
