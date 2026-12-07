# Resultados associados a skills

Esta é a fatia de resultados por skill do [INC-02](../roadmap.md), referente à janela configurada por `--dias` (7 por padrão).

Execute `python3 agents/scripts/monitor-tokens.py --somente-relatorio --json --dias 7` para obter o JSON agregado. O monitor associa eventos de qualidade às sessões em que cada skill foi registrada, usando o mesmo cliente e identificador de sessão. O resultado JSON inclui amostras, aceitos, retrabalho, bloqueados, sessões com resultado e sessões sem resultado. Cada evento é contado uma vez por skill, mesmo com invocações repetidas na sessão.

Exemplo: uma sessão com uma invocação de `tdd-workflow` e dois eventos de qualidade aceitos gera duas amostras aceitas para essa skill.

Os campos de resultado são `null` quando não há amostras; zero significa que houve amostras, mas nenhum resultado daquela categoria. Eventos sem sessão identificada não são associados. Skills diferentes podem compartilhar sessões e resultados; os números são contextuais, se sobrepõem e não devem ser somados nem interpretados como efeito causal da skill. O coletor antigo, sem o campo novo, aparece como `n/d` no relatório semanal.

Baseline, consolidação de skills e higiene de branches permanecem fora desta fatia.
