---
name: verificar-arquitetura
description: Use quando um HLD ou ADR declarar fronteira de import entre módulos ou camadas — transforma cada restrição RA verificável em regra de docs/arquitetura/restricoes.json, checada na CI rápida e provada por violação semeada.
---

# verificar-arquitetura

Se o projeto tiver skill com o mesmo nome em `.agents/skills/` ou `.claude/skills/`, use a do projeto. Dono: Yoda. Transforma fronteiras do HLD e dos ADRs em teste de arquitetura, para que a violação apareça no PR, e não só na promoção.

## Quando usar

HLD ou ADR com restrição `RA-NNN` do tipo "a camada X não importa a camada Y" (por exemplo REST → Actor → Service/DAO). A prosa continua no HLD/ADR; o JSON é o contrato que o script lê. Restrição sem fronteira de import (latência, segurança, dados) fica fora desta skill.

## Regra no JSON

`docs/arquitetura/restricoes.json`, esquema estrito (chave desconhecida, id fora de `RA-000`, id repetido, chave JSON duplicada ou glob com `/` inicial, `..`, `\` ou vazio dão erro):

```json
{"versao": 1,
 "raizes": {"python": ["src"], "java": ["src/main/java"]},
 "regras": [
  {"id": "RA-001", "fonte": "docs/arquitetura/hld-pedidos.md",
   "de": ["src/app/rest/**"], "nao_importa": ["src/app/dao/**"], "excecoes": []},
  {"id": "RA-002", "fonte": "docs/arquitetura/hld-pedidos.md",
   "de": ["src/app/service/**"], "nao_importa": ["src/app/rest/**"], "excecoes": []}]}
```

- Uma regra por par proibido; camadas ordenadas viram N regras explícitas.
- `fonte`: `.md` sob `docs/` que contém o texto do `id` (rastreio HLD/ADR → regra).
- `raizes` (opcional, padrão `.`): resolve import absoluto de Python e Java.
- Glob: `*` não cruza `/`; `**` cruza diretórios.

## Rodar localmente

```bash
python3 -I ~/.agents/scripts/verificar-arquitetura.py --raiz .            # 0 limpo, 1 violação, 2 erro
python3 -I ~/.agents/scripts/verificar-arquitetura.py --raiz . --semear   # 1 = toda regra pegou a violação semeada
```

`--semear` sintetiza em memória um import proibido por regra (primeiro arquivo de `de` para o primeiro de `nao_importa` na mesma linguagem) e nada grava. Regra `sem efeito` sai com 0: corrija o glob ou as raízes. Na CI do consumidor, `scripts/ci/verificar-arquitetura.py --se-existir` passa quando o JSON não existe.

## Dívida existente

`excecoes` lista caminhos exatos (sem glob) de origens que ainda violam a regra, para migração gradual. Exceção que já não viola nada vira achado `exceção obsoleta` (saída 1): remova-a.

## Limites da v1

Falsos negativos possíveis, aceitos: aliases de TS (`tsconfig paths`) e pacotes bare; Java sem import (mesmo pacote, nome qualificado); Kotlin, Go e outras stacks; regras de ciclo e camadas ordenadas; import montado dinamicamente. JS/TS e Java são lidos por regex; Python por `ast`. Não executa código do projeto nem segue symlink. Até 20 000 arquivos e 1 MiB por arquivo analisado; acima disso, erro (2). Um PR que apague `restricoes.json` desliga a verificação na CI: a defesa é revisão, CODEOWNERS em `docs/arquitetura/` e o gate `fronteiras`.

## Ligação com o fluxo

No fluxo `arquitetura`, a etapa `desenhar` (Yoda) fecha com o gate `fronteiras`: roda o verificador instalado, exige 0 no repositório, 1 com `--semear` e o passo na `ci-rapida.yml`. A etapa `aceitar` fecha com `adr-aceito`: ADR alterado com `status: aceita` e confirmação digitada pelo dono no terminal. Instalar o script e o passo de CI no consumidor é do aplicador do template (`adequar-projeto`), em PR próprio.
