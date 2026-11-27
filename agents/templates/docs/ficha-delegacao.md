# Ficha de delegação

Colar no briefing de todo subagente com papel e preencher. Em repositório ativado (`.puck/gates.json`), o hook `guarda-ficha-delegacao.py` (Claude) nega a delegação com campo ausente, repetido ou não preenchido. Contrato em [agentes/README.md](../../agentes/README.md#ficha-de-delegação-e-verificação-de-chamada).

```text
tarefa=<id da issue, PR, branch e quadro>
agente=<slug igual ao subagent_type>
skill=<skill esperada>
nivel=<leve, normal ou critica>
aceite=<critério verificável>
escopo=<arquivos ou superfície>
orcamento=<respostas>/<tokens, aceita k>
```

Regras de forma:

- Um campo por linha, ou vários na mesma linha separados por ` · `. Sem marcador de lista, crase ou prefixo antes do nome.
- Nomes sem acento (`orcamento`); só `nivel` também aceita `nível`. O valor ocupa uma linha.
- `nivel` leva só o nível; motivo, `elevação=` e `quadro=.contexto/<id>.md` vão em outras linhas.
- `orcamento`: dois inteiros maiores que zero, por exemplo `40/120k`.
- Com tarefa ativa na branch, `tarefa` precisa ser o id dela.
- Cada campo aparece uma única vez no briefing, inclusive em trechos citados.
