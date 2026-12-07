---
name: validar-estabilidade
description: Use ao preparar a comprovação de estabilidade de um candidato a versão em ambiente descartável. Confere subida, migração, saúde, E2E, restauração por valor, RPO/RTO, rollback e carga sustentada.
---

# Validar estabilidade

1. Fixe o commit candidato, a versão anterior e os IDs ou digests das imagens. Use dados sintéticos, credenciais descartáveis e um runner isolado. Obtenha do PRD as metas de RPO, RTO e carga. Meta ou adaptador ausente fica pendente na evidência.
2. Execute o teste de subida limpa com migração, saúde e E2E. Para aplicação autocontida use `scripts/ci/ambiente-efemero.py` (veja o contrato no README de templates de CI do Puck). Para serviços separados, use o ambiente descartável aprovado pelo projeto e comprove a mesma ordem e a limpeza.
3. Em ambiente descartável, marque escritas sintéticas com horário e sequência, produza o backup e simule a interrupção. Inicie o cronômetro no evento de perda e termine depois de restaurar e verificar a prontidão e os valores. Registre RTO como tempo transcorrido e RPO observado como diferença entre a última escrita confirmada antes da perda e a escrita mais recente recuperável, além dos registros perdidos. Comprove os valores da fixture por igualdade ou checksum e compare as duas medidas com as metas.
4. Exercite o rollback para a versão anterior com a combinação de código e dados que o procedimento suporta. Rode saúde e casos de compatibilidade, incluindo leitura e escrita sintéticas. Releia a escrita após a confirmação. Use `scripts/ci/conferir-rollback.py` para conferir as observações coletadas pelo adaptador (contrato no README de templates de CI do Puck). Use `criar-migration` para o plano de recuperação de dados.
5. Sustente a carga representativa do PRD por 30 minutos apenas no ambiente descartável aprovado. Use `performance-audit` para fixar cenário, taxa, percentis, taxa de erro e critérios de interrupção. Para HTTP GET no loopback, use `scripts/ci/carga.py` dentro do ambiente do serviço. Registre o resultado no relatório de estabilidade com o commit, o ID da imagem e as metas do PRD. Para outros protocolos, fluxos, taxas ou medidas, use um adaptador do consumidor.
6. Registre versão do relatório, commit, IDs de imagem, cenário, resultados de cada etapa, medições e metas, SHA-256 dos artefatos e confirmação da limpeza. Registre como pendente uma etapa sem evidência e como reprovada uma meta descumprida. Preserve o relatório no local de evidências do projeto sem credenciais, payload de clientes ou dados de produção.
