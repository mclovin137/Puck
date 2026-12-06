# Ensaio RF14 no consumidor de exemplo

Na raiz do Puck, em Linux com Git, Python 3 e Bash:

```sh
python3 -IB agents/templates/ci/exemplos/rf14/ensaiar.py > rf14.json
```

O roteiro cria um consumidor Git temporário, instala `--com-evals` e prepara uma versão anterior em `main` e um candidato em `dev`. Um executável local simula o Claude. O executor do Puck lê a skill do commit e produz evidência com duas rodadas por caso. Cada cenário cria um commit exclusivo de evidência sobre o mesmo candidato e roda o passo Bash instalado por `evals.yml` com o SHA de `main`.

O relatório registra os SHAs e as saídas do gate. O cenário aprovado precisa comparar duas rodadas aprovadas nos dois candidatos. Falha crítica precisa sair com 1. Execução incompleta e evidência de outro commit precisam sair com 2, cada uma com diagnóstico próprio. O roteiro sai com 0 se observar todos esses resultados e remove o consumidor temporário ao encerrar.

A fixture usa uma pergunta e uma rubrica sintéticas. O ensaio roda localmente, sem remotos, chamadas de modelo ou credenciais. A prova de promoção da versão precisa do dataset sanitizado, das execuções de modelo autorizadas e do check `evidencia-evals` no consumidor escolhido.
