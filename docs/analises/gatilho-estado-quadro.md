# Gatilho pelo estado do card no quadro (proposta de 14/12/2026)

**Situação:** decidido pelo dono em 14/12/2026: **opção A, início da sessão**. O `conduzir-fluxo` passou a ler o estado e mostrar a sugestão no passo 0. A tabela de estados foi mantida. Nada aqui executa sozinho.

## O que já existe neste rascunho

- A tabela `agents/skills/gerir-quadro/gatilhos.json` liga cada estado do Plane (os mesmos de `politica-quadro.py`) a papel, skill e fluxo:
  - **Refinando:** Sherlock, `refinar-tarefa` e fluxo `descoberta`.
  - **Pronto para iniciar:** Severino, `conduzir-fluxo` e fluxo `desenvolvimento`.
  - **Implementado:** Patrick Jane, `planejar-testes` (QA do card).
  - **Testado:** Sherlock registra o aceite; não há skill.
  - **Bloqueado:** Oráculo, `depurar-sistematicamente`.
  - **Planejado, Entregue e Cancelado:** nada a fazer.
- `agents/scripts/sugerir-gatilho.py --estado "<estado>"` só **sugere**: não chama o Plane, não inicia fluxo e não muda estado. A tabela é conferida contra os estados do quadro, os papéis, as skills e os fluxos existentes.

## A decisão: onde a leitura do estado roda

### Opção A: no início da sessão (recomendada)

O `conduzir-fluxo`, ao retomar uma tarefa, lê o estado do card pela `gerir-quadro` (só leitura, com o quadro ligado no `.puck-quadro.json`), passa o estado ao `sugerir-gatilho.py` e mostra a sugestão. Quem decide seguir é o Oráculo.

- **Prós:** nenhuma credencial nova; usa a conexão do Plane que a sessão já tem; custo zero fora da sessão; respeita a D4, porque nada é escrito no Plane antes do Neo.
- **Contras:** só age quando alguém abre a sessão; um card que muda de estado sem sessão aberta espera.

### Opção B: CI agendado

Um workflow agendado consulta o Plane, roda `sugerir-gatilho.py` para os cards ativos e abre ou atualiza uma issue com as sugestões.

- **Prós:** vê mudanças sem sessão aberta; deixa histórico.
- **Contras:** exige um token do Plane como segredo do repositório (credencial nova e superfície para o Neo); consome minutos de Actions (custo novo, que precisa de autorização); e não pode disparar agentes, porque o CI não tem cliente de IA. Só avisaria.

## Recomendação

Começar pela **A** e medir quantas vezes um card espera por falta de sessão, usando o trace e o analisador. A **B** só vale se essa espera aparecer nos dados, e entra com a revisão do Neo sobre o token.

## Para decidir

1. A ou B (ou A agora e B depois da medição).
2. Se a tabela de estados está certa, principalmente Implementado → `planejar-testes` e Bloqueado → `depurar-sistematicamente`.
