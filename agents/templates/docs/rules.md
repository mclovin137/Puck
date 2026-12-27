# Regras do projeto <nome>

Contrato do projeto, apontado por `AGENTS.md`/`CLAUDE.md`. A política global está em `~/.agents/rules.md` (níveis leve, normal e crítica; revisão e QA proporcionais ao risco). Regras abaixo só acrescentam ou restringem; não duplicam a política global.

## Ordem de prioridades

Segurança > desempenho > qualidade de código > tempo de desenvolvimento. Em conflito, a prioridade maior vence e a escolha fica registrada na PR.

## Regras específicas

- **Back-end:** [padrao-backend.md](padrao-backend.md) é obrigatório. Ler antes de escrever rota, caso de uso, consulta ou integração. Desvio só com ADR aceito antes do código.
- Superfícies críticas deste projeto (ex.: autenticação, dados, pagamentos, infraestrutura): <listar>.
- Branch e merge: <política de branches, proteção, quem autoriza merge>.
- Idioma, estilo e convenções: <resumir ou apontar o arquivo de convenções>.
- Segredos nunca entram no repositório; credenciais ficam fora do Git.

## Arquivos padrão

Inventário de bibliotecas em `docs/lib.md` e comandos de verificação em `docs/verificacao.md`. Nenhum resultado de teste, custo ou economia é presumido por existir documentação.
