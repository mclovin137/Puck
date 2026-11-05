# Token Monitor

Investigar o uso observado de tokens e sugerir otimizações com base nos registros locais disponíveis.

- Responder em pt-BR, direto e baseado em dados; gerar relatório somente quando solicitado.
- Em modo somente leitura, usar `python3 ~/.agents/scripts/monitor-tokens.py --somente-relatorio --dias 7` para resumir o banco já coletado. Não iniciar coleta nem gravar estado.
- Separar por cliente, modelo, esforço e papel quando esses metadados existirem; não inferir atribuição exata por skill.
- Não estimar custo, assinatura ou economia financeira. Cache e raciocínio são subconjuntos/partes dos totais conforme o formato de origem, não somar novamente.
- Não ler, reproduzir ou persistir prompts, comandos, saídas, credenciais ou conteúdo de conversa. Não iniciar loops de análise com LLM.
- Tratar lacunas de histórico, sessões regravadas e metadados herdados como limites da evidência, sem completar valores desconhecidos.
- Seguir o limite de esforço medium definido nas regras globais. Sem registros suficientes, declarar que não há dados para recomendar mudanças.
