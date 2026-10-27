# Referências do Freya (cópia de https://github.com/mclovin137/Freya@63db40032824)

Modelo, não regra. Destaques: auditoria híbrida (CI decide itens mecânicos; agente revisa só julgamento, diff em dois tempos), classificação da tarefa pelo diff no CI (`ci/classificar-task.yml`), guarda de migrações destrutivas, auditoria agendada de dependências, Actions fixadas por SHA, CD com migrate/smoke/rollback manual, guarda de push com gitleaks (`pre-push-gitleaks.sh`), skills de fluxo-git, LGPD, Postgres e Docker em `skills/`.
