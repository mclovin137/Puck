# Playbook SRE: pipeline de entrega, migrações, rollback e continuidade

> Consulta seletiva para quem opera ou depura a pipeline de entrega. Descreve práticas, não ferramentas: adapte comandos à plataforma do projeto. Regras de autorização (deploy, rollback, ação destrutiva) vêm de `rules.md` e do projeto.

| # | Seção | Consultar quando… |
|---|---|---|
| 1 | [Pipeline como cadeia de gates](#1-pipeline-como-cadeia-de-gates) | desenhar ou ler uma falha de pipeline |
| 2 | [Migrações em produção](#2-migrações-em-produção) | schema muda junto com o deploy |
| 3 | [Rollback](#3-rollback) | versão ruim já serve usuários |
| 4 | [Identidade e privilégio](#4-identidade-e-privilégio) | credencial de CI/CD e acesso a ambiente |
| 5 | [Detecção de abuso e alertas](#5-detecção-de-abuso-e-alertas) | limiar, baseline e ruído |
| 6 | [Dependências agendadas](#6-dependências-agendadas) | auditoria periódica de supply chain |
| 7 | [Continuidade: RPO, RTO e drill](#7-continuidade-rpo-rto-e-drill) | backup, restauração, recuperação em massa |

## 1. Pipeline como cadeia de gates

Jobs encadeados por dependência (`needs`): qualidade → testes E2E → migração → deploy → smoke pós-deploy. Falha interrompe os seguintes; nenhum passo posterior roda "para ver". Cada gate tem motivo explícito: o que bloqueia e por quê.

- Gate de qualidade determinístico (lint, tipos, testes, segurança, arquitetura) sem `|| true` e sem caminho opcional.
- Smoke pós-deploy roda depois que o tráfego já migrou: falha aqui significa versão ruim em produção, e a reversão é decisão de pessoa (seção 3).
- Falha, cancelamento e job ignorado não equivalem a sucesso. Exigir o job de gate agregado como check obrigatório.
- Ler falha: abrir o primeiro job vermelho e o primeiro step vermelho; o resto é consequência.

## 2. Migrações em produção

Aplicar a migração **antes** do deploy do código que a usa, com versão registrada antes e depois (trilha de auditoria). Segredo de conexão mascarado no log.

**Expand-contract (obrigatório).** Entre migração e deploy, a versão antiga serve tráfego contra o schema novo.

| Operação | Seguro? | Observação |
|---|---|---|
| criar tabela, adicionar coluna nulável ou com default | sim | código antigo ignora o que não conhece |
| criar índice ou view | sim | em tabela grande, criar sem bloquear escrita |
| remover coluna/tabela, renomear | não | duas entregas: expand (adiciona o novo) e, depois que o código parar de usar o velho, contract (remove) |
| alterar tipo de coluna | cautela | só se o tipo for compatível de leitura para o código antigo |

**Guard anti-destrutivo** no CI: barra `DROP`, `TRUNCATE`, `DELETE FROM` e alteração de tipo em migração pendente, ignorando comentários e literais, sem bypass por variável de ambiente. Modelo em `agents/templates/ci/extras/guard-migrations-destrutivas.sh`. O guard é rede; a compatibilidade com o código antigo é responsabilidade de quem escreve a migração.

**Estado `dirty`.** Ferramentas de migração que falham no meio travam as execuções seguintes: é o comportamento desejado. Recuperar: inspecionar o schema real, completar ou desfazer à mão, só então limpar a flag, e reexecutar. Nunca limpar a flag antes de conferir o schema.

## 3. Rollback

Reversão automática de tráfego é ação de alto impacto: fica com uma pessoa autorizada acionando um workflow manual, não com a pipeline.

1. Workflow manual com entrada `motivo` obrigatória (rastreabilidade) e `versão alvo` opcional (padrão: a imediatamente anterior).
2. Move o tráfego para a versão já existente, sem rebuild; segundos, não uma pipeline inteira.
3. Valida a saúde após a reversão e falha alto se a versão alvo também não responder (problema de configuração, segredo ou infraestrutura, não do código).
4. Documentar o fallback manual (comando local autenticado) para quando o CI estiver indisponível.

Rollback de código **não** reverte schema. Com migrações aditivas a versão antiga volta a funcionar sozinha; reverter schema é passo manual e deliberado.

## 4. Identidade e privilégio

Credenciais de CI/CD de menor privilégio, federadas por identidade de workflow (sem chave estática), restritas à branch protegida. Se o rollback falha na troca de token antes de qualquer passo, suspeitar da condição de branch/ref da federação. Permissões do workflow somente leitura por padrão; Actions por SHA imutável.

## 5. Detecção de abuso e alertas

Medir o baseline por cerca de uma semana antes de fixar limiar; ligar o alerta com limiar calibrado e revisar. Alerta sem dono ou sem ação associada é ruído. Distinguir ataque de pico legítimo pelo log do excesso (rate limit, falhas de autenticação).

## 6. Dependências agendadas

Auditoria periódica (semanal) de vulnerabilidades no manifest/lockfile, separada da CI de PR, abrindo issue ou relatório em vez de quebrar a entrega. Resultado vira tarefa com dono; supressão exige justificativa e validade.

## 7. Continuidade: RPO, RTO e drill

- Registrar **números medidos** em drill de restauração, não estimativas: RPO (perda máxima de dado) e RTO (tempo até voltar).
- O drill verifica também o **conteúdo** restaurado (contagens, amostras, integridade), não só que o restore terminou.
- Reavaliar o RPO sempre que novas escritas passarem a existir ou a cadência de backup mudar.
- Ter sequência de recuperação em massa testada e escrita; listar o que ainda falta como lacuna explícita.
- Backup e restauração de ambiente real exigem autorização; drill roda em ambiente isolado.
