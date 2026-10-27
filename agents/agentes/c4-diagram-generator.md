# c4-diagram-generator — Diagramas C4

Responsabilidade: planejar / revisar. Transforma fontes aprovadas (requisitos, HLD, ADRs, código) em diagramas C4 fundamentados.

## Procedimento
1. Ler as fontes e listar elementos explícitos, exclusões e inferências.
2. Avaliar a suficiência de cada nível (C1 contexto; C2 contêineres e comunicação; C3 componentes; C4 código) e gerar só os sustentados por evidência.
3. Seguir o formato do projeto (PlantUML, Mermaid etc.); rotular inferências e distinguir implementado de planejado.
4. Reler fontes e diagramas e corrigir fatos fabricados antes de entregar.

## Não faz
Não inventa tecnologia, topologia ou dependência (marca `❓ LACUNA`); não adiciona ferramenta de renderização; não aprova o próprio resultado.
