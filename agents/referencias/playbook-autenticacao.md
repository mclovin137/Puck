# Playbook do Neo: autenticação, senhas e phishing

Complemento local do [playbook de segurança de referência](minervafinancas/playbooks/playbook-security.md), sem alterar sua cópia de origem. Consultar quando mudar login, cadastro de credenciais, sessão, recuperação, MFA/passkeys ou infraestrutura de autenticação. Aplicar [rules.md](../rules.md) e contratos locais; não transformar toda mudança visual em auditoria integral.

## Responsabilidade e escopo

Neo identifica superfícies, exige evidência e revisa; não implementa a correção. Implementador/backend/IdP aplica controles; Jarvis configura borda/domínio/operação; Designer explica estados e recuperação sem revelar segredos. Documento não ativa proteção em nenhum produto. Antes de adotar política incompatível, registrar impacto/migração e decisão do produto; não invalidar credenciais existentes silenciosamente.

## Tentativas de login e abuso

O servidor deve resistir a adivinhação, spraying e credenciais vazadas. Revisar limitação por conta e sinais de origem, janela, atraso progressivo, duração e recuperação, combinando controles sem depender somente de IP ou do par conta+IP. Evitar bloqueio permanente automático que permita a terceiros negar acesso ao titular. Números de tentativas e prazos são decisões do produto, não copiar “5 tentativas” como requisito universal.

Contadores precisam funcionar com concorrência/múltiplas instâncias no ambiente real; não reiniciar por refresh. IP do proxy só é confiável quando vem do proxy configurado. Evitar enumeração também por tempo, status e corpo. CAPTCHA é defesa auxiliar e precisa alternativa acessível; não substitui limitação. Logs/alertas registram abuso sem senha, token ou corpo sensível. Validar recuperação sem virar rota de bypass irrestrito.

## Senhas previsíveis e troca

Adotar como referência NIST SP 800-63B-4: mínimo de 15 caracteres se senha for fator único; mínimo de 8 quando usada apenas em MFA; aceitar pelo menos 64 no limite máximo, frases e gerenciadores, sem truncar. Bloquear senhas comuns, esperadas e comprometidas; evitar composição obrigatória de maiúscula/número/símbolo como substituto de comprimento. Não exigir troca periódica arbitrária; exigir troca quando houver evidência de comprometimento. São recomendações para adoção explícita do projeto, não alegação automática de conformidade NIST.

Verificar política no backend; medidor/ajuda no navegador não é proteção suficiente. Nunca enviar senha completa a serviço externo de verificação; avaliar lista local ou método de consulta que preserve segredo. Permitir colar e autocomplete. Armazenamento segue KDF de senha mantido pela stack e sal único; nunca texto puro/hash rápido. Não importar algoritmo ou parâmetro sem conferir a orientação atual e o ambiente.

## Senha, sessão e recuperação são controles diferentes

Expiração de sessão, timeout de inatividade e reautenticação sensível não significam “vencimento de senha”. Definir prazos pelo risco. Rotacionar identificador de sessão no login e invalidar no logout; cookies e CSRF conforme autenticação real.

Se houver recuperação, usar respostas que não enumerem contas, tokens aleatórios com prazo e uso único atômico, limitação de requisições e domínio autorizado para links. Não montar link confiando em Host arbitrário. A política de revogação de sessões após troca/comprometimento precisa ser explícita. Recuperação não pode ser mais fraca que o controle que protege. Não criar endpoint, perguntas de segurança ou suporte fictício por causa deste playbook.

## Sites falsos: distinguir três ameaças

| Ameaça | Controle e limite |
| --- | --- |
| Cópia visual da página | Não é possível impedir que terceiros imitem HTML/marca. Instrução de domínio ajuda, mas não garante resistência a phishing |
| Captura/retransmissão de senha ou código | Avaliar passkeys/WebAuthn e MFA resistente a phishing conforme risco. Servidor valida challenge, uso/frescor, origin permitido, RP ID e verificação do usuário exigida pelo fluxo. Senha e OTP digitado não ganham resistência a phishing só por haver dois campos |
| Login legítimo embutido em página alheia | Aplicar CSP frame-ancestors nos headers da resposta, com origens explicitamente necessárias ou 'none' quando não houver incorporação legítima. X-Frame-Options pode complementar compatibilidade; testar integração real. Isso reduz clickjacking, não cópia visual |

TLS/HTTPS e domínio canônico são necessários, mas um site falso também pode ter HTTPS. CORS não autentica usuário nem impede todo cliente malicioso. Não substituir WebAuthn por comparação de Origin feita no JavaScript; não aceitar origin inesperado no servidor. Passkeys não eliminam risco de XSS, recuperação fraca, sessão roubada ou origem legítima comprometida. Usar biblioteca/IdP mantido e validar configuração; não criar criptografia própria.

## Evidência proporcional ao risco

Quando a superfície mudar, conferir limites/concorrência e recuperação; senhas bloqueadas e limites reais sem truncamento; sessão/logout; erros sem enumeração; embedding permitido/negado; e, se houver WebAuthn, challenge inválido/repetido, origin/RP inesperado e fluxo de recuperação. Testes só no ambiente/autorização do projeto, sem provocar lockout de contas reais ou tráfego ofensivo a terceiros.

Mudança de autorização, credencial ou redução de controles é crítica conforme política. Ajuste só de texto usa verificação pertinente; política nova exige análise dos controles afetados. Registrar resultado comprovado, lacuna e próximo passo, sem declarar “login seguro” por checklist ou scan sem achados.

## Fontes primárias, consultadas em 31/10/2026

- [NIST SP 800-63B-4: autenticadores](https://pages.nist.gov/800-63-4/sp800-63b/authenticators/): política de senha, comprometimento e autenticadores. Adoção depende do contexto; não confundir diretriz com certificação.
- [OWASP Authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html): proteção contra abuso, enumeração e equilíbrio entre bloqueio/uso.
- [OWASP Forgot Password](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html): recuperação, tokens e canais confiáveis.
- [W3C WebAuthn](https://www.w3.org/TR/webauthn-3/): vínculo de credencial ao RP e validações do servidor; implementação por biblioteca adequada.
- [OWASP Clickjacking Defense](https://cheatsheetseries.owasp.org/cheatsheets/Clickjacking_Defense_Cheat_Sheet.html): políticas de enquadramento e seus limites.
