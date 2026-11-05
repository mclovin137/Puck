# Playbook Security — riscos, identificação e correção

> **Como usar**: referência de consulta seletiva do agente `security` (e do `backend-dev` ao
> implementar área sensível). NÃO ler inteiro — o índice mapeia superfície → seção. Cada seção
> traz: onde o risco costuma existir, **como identificar** (sinais em revisão, padrões de grep),
> **como resolver** e **severidade típica** (calibrar com contexto — roles.md §6.6; risco teórico
> sem vetor real é informativo, não bloqueante).
>
> **Este é o playbook-base do template.** Na descoberta, contextualize ao domínio (quais dados
> são PII, qual gateway/webhook, se há uploads, se a LGPD/GDPR se aplica) e à stack (os exemplos
> citam Go/Echo como ilustração — traduza os greps para a stack escolhida).
> Skills relacionadas: `security-review` (checklist geral), `security-scan` (config `.claude/`).

| # | Superfície | Consultar quando… |
|---|-----------|-------------------|
| 1 | [SQL injection](#1-sql-injection) | qualquer SQL dinâmico/concatenado |
| 2 | [XSS](#2-xss) | HTML/template renderizando dado do usuário |
| 3 | [CSRF](#3-csrf) | rota de escrita autenticada por cookie |
| 4 | [Armazenamento de senha](#4-armazenamento-de-senha) | login/cadastro |
| 5 | [Brute force e enumeração](#5-brute-force-e-enumeração) | login, reset de senha, erros de auth |
| 6 | [Sessão e cookies](#6-sessão-e-cookies) | emissão/validação de sessão, atributos de cookie |
| 7 | [Autorização e IDOR](#7-autorização-e-idor) | rota com ID de recurso; rotas administrativas |
| 8 | [Secrets](#8-secrets) | config, env, docker-compose, CI, logs |
| 9 | [Webhooks de terceiros](#9-webhooks-de-terceiros) | endpoint de webhook, verificação de assinatura |
| 10 | [Integridade de valores](#10-integridade-de-valores) | preço/valor/status vindo do cliente |
| 11 | [Tokens de acesso a recurso](#11-tokens-de-acesso-a-recurso) | vouchers, QR, links de download, convites |
| 12 | [Validação de entrada / mass assignment](#12-validação-de-entrada--mass-assignment) | bind de request em struct/modelo |
| 13 | [Exposição de dados e erros](#13-exposição-de-dados-e-erros) | structs de resposta, handler de erro |
| 14 | [Headers e transporte](#14-headers-e-transporte) | middleware HTTP, TLS, CORS |
| 15 | [SSRF](#15-ssrf) | servidor buscando URL fornecida por alguém |
| 16 | [Upload de arquivos](#16-upload-de-arquivos) | qualquer upload |
| 17 | [DoS e exaustão de recursos](#17-dos-e-exaustão-de-recursos) | limites de body, timeouts, rate limit |
| 18 | [Dependências e supply chain](#18-dependências-e-supply-chain) | dependência nova/atualizada, CI |
| 19 | [Logs, PII e LGPD](#19-logs-pii-e-lgpd) | qualquer log/trace com dado de usuário |
| 20 | [Timing e comparação de segredos](#20-timing-e-comparação-de-segredos) | comparação de token/assinatura/hash |
| 21 | [Checklist de auditoria](#21-checklist-de-auditoria) | passe de julgamento pré-push (roles.md §6.4) |
| 22 | [Autenticação: Argon2id + pepper](#22-autenticação-futuraopcional--argon2id--pepper) | login/cadastro (auth futura/opcional) |

---

## 1. SQL injection

**Como identificar**: grep por `fmt.Sprintf`/concatenação/f-string/template-string perto de `SELECT|INSERT|UPDATE|DELETE|ORDER BY|WHERE`; chamadas de query onde o SQL não é constante; qualquer identificador (coluna de sort, direção) vindo do request. Stacks com queries geradas/parametrizadas eliminam quase tudo por construção — o risco mora nas exceções manuais.

**Como resolver**: valores → sempre placeholder/parâmetro; identificadores dinâmicos → **allowlist fechada no código** (`map` de nomes permitidos), nunca o valor do request na string; filtros opcionais → `($1 IS NULL OR col = $1)` ou queries separadas (playbook-database §17.5).

**Severidade**: crítica se explorável; SQL concatenado com input é no mínimo alta mesmo sem PoC.

## 2. XSS

**Como identificar**: bypasses explícitos de escaping — `template.HTML(` (Go), `dangerouslySetInnerHTML` (React), `v-html` (Vue), `innerHTML` — sobre dado externo; e-mails HTML montados por concatenação; endpoint devolvendo `text/html` com dado não escapado. O XSS **armazenado** via conteúdo cadastrado em área administrativa dispara no browser dos usuários finais.

**Como resolver**: nunca desativar escaping sobre dado externo (templates modernos escapam por default); `Content-Type` correto em APIs JSON; CSP como segunda camada (§14); sanitização de HTML rico só se o campo rico for inevitável — preferir não ter o campo.

**Severidade**: alta (armazenado) / média (refletido).

## 3. CSRF

**Como identificar**: rotas mutantes (POST/PUT/DELETE) autenticadas via **cookie** sem token CSRF nem `SameSite` restritivo; `GET` que muda estado (duplamente errado). Se a autenticação for por header (`Authorization`), CSRF não se aplica.

**Como resolver**: `SameSite=Lax` (ou `Strict`) no cookie de sessão como base obrigatória (§6); middleware CSRF com token por sessão nas áreas administrativas se houver qualquer dúvida (subdomínios, iframes); nenhuma mutação via GET, nunca.

**Severidade**: alta em área administrativa sem SameSite.

## 4. Armazenamento de senha

**Como identificar**: grep `md5|sha1|sha256` perto de `password|senha`; comparação direta de senha em SELECT; coluna de senha sem sufixo `_hash`; senha em log ou resposta de API.

**Como resolver**: **argon2id** (parâmetros OWASP como piso) ou bcrypt (custo ≥ 12) — registrar em `lib.md`; formato de hash versionado (`$argon2id$...`) para rehash futuro; validação pela própria lib (constant-time embutido — §20); política: mínimo 8+, sem regras de composição bizantinas.

**Severidade**: crítica (hash fraco/ausente = comprometimento total na primeira exfiltração).

## 5. Brute force e enumeração

**Como identificar**: login sem rate limit por conta+IP; mensagens distintas ("usuário não existe" vs "senha incorreta") — enumeração de contas; idem no reset ("enviado" vs "não cadastrado"); timing revelador (hash só roda se o usuário existe).

**Como resolver**: rate limit duro no login (ex.: 5/min por conta+IP, 429 — playbook-backend §17); mensagem única "credenciais inválidas"; reset sempre "se existir, enviamos"; hash dummy no caminho "usuário não existe" para igualar tempo; lockout progressivo/backoff (bloqueio permanente vira DoS contra o dono da conta); log + métrica de tentativas falhas (roles.md §6.8).

**Severidade**: alta (login administrativo sem rate limit).

## 6. Sessão e cookies

**Como identificar**: grep `SetCookie|Set-Cookie|http.Cookie` e conferir atributos; token previsível ou curto; sessão sem expiração; ID de sessão que não muda após login; `math/rand` (ou equivalente não-criptográfico) em código de auth = achado imediato.

**Como resolver**
1. Cookie de sessão: `HttpOnly`, `Secure`, `SameSite=Lax` mínimo (§3), `Path` restrito.
2. Token: 128+ bits de gerador **criptográfico**, armazenado server-side com expiração absoluta + deslizante.
3. **Rotacionar o ID de sessão no login** (session fixation) e invalidar server-side no logout.
4. JWT: só com necessidade real (múltiplos serviços); algoritmo fixo (nunca aceitar `alg` do token, rejeitar `none`), expiração curta; revogação exige lista server-side — por isso sessão server-side é o default mais simples.

**Severidade**: alta (cookie sem HttpOnly/Secure em produção); token previsível = crítica.

## 7. Autorização e IDOR

**Como identificar**: toda rota com ID de recurso — a query filtra por dono (`WHERE id = $1 AND usuario_id = $2`) ou só por ID? Rotas administrativas: middleware de papel no **grupo** de rotas (não handler a handler, onde um esquecimento passa)? IDs sequenciais expostos amplificam (enumeráveis).

**Como resolver**
1. **Posse na query, não no código**: buscar-por-id-e-dono numa query só; "não achou" = 404 (não 403, que confirma existência).
2. Autorização por **grupo de rotas**, deny-by-default — rota nova nasce protegida.
3. UUIDs em URLs públicas (defesa em profundidade, não substituto do check de posse).
4. Teste do QA obrigatório em todo PRD com recurso possuído: usuário A tenta recurso de B → 404; anônimo tenta admin → 401/302.

**Severidade**: crítica (IDOR em dado pessoal/financeiro; admin aberto = comprometimento total).

## 8. Secrets

**Como identificar**: grep no diff e na árvore por `sk_live|whsec_|api_key|password=|secret|BEGIN.*PRIVATE KEY|AKIA[0-9A-Z]{16}` e strings de alta entropia; compose com senha real em vez de env; `.env` fora do `.gitignore`; secret em log (§19), URL (vai para access log) ou mensagem de erro. **Histórico conta**: secret removido em commit posterior continua exposto — exige rotação.

**Como resolver**: env vars carregadas na borda (config no boot, falha rápida se ausente); `.env` ignorado + `.env.example` sem valores; secrets de CI no cofre da plataforma; **vazou → rotacionar imediatamente** (a chave, não só o commit); secret scanning + push protection no repositório. Chave de sandbox/teste vaza também: normaliza o hábito e o mesmo caminho carrega a chave real depois.

**Severidade**: crítica, sempre (regra dura da auditoria: REPROVADO sem exceção).

## 9. Webhooks de terceiros

**Como identificar**: handler de webhook sem verificação de **assinatura** (ex.: `Stripe-Signature` via `webhook.ConstructEvent` da lib oficial); segredo do webhook hardcoded (§8); corpo lido **depois** de middleware que o consome/transforma (a verificação exige o corpo bruto); lógica confiando em campos do evento sem revalidar contra o dado local (§10).

**Como resolver**
1. Verificação de assinatura **pela lib oficial do provedor** (HMAC constant-time + janela anti-replay) — nunca implementar na mão.
2. Rota fora de middlewares de parse de body; ler o corpo bruto com limite (§17) antes de tudo.
3. Idempotência por `event.ID` (playbook-backend §1) — replay legítimo é esperado.
4. Processar só os tipos de evento esperados; responder 2xx rápido e mover efeitos pesados para a outbox (timeout do provedor gera retry).

**Severidade**: crítica (webhook de pagamento sem assinatura = confirmação forjada).

## 10. Integridade de valores

**Regra**: o cliente escolhe **o quê**; o servidor decide **quanto**.

**Como identificar**: campo `valor|preco|total|amount` no payload de request que o servidor **usa** em vez de recalcular; cobrança criada com amount vindo do request; webhook confirmando sem conferir valor/moeda contra o registro local; transição de status sem máquina de estados (webhook atrasado revivendo pedido expirado — race legítima que precisa de resposta definida).

**Como resolver**: preço sempre do banco no momento da operação, congelado no registro (snapshot); cobrança criada server-side com o valor do registro + referência nos metadata; confirmação valida evento↔registro (id, valor, moeda) antes de transicionar; transições válidas explícitas com update condicional (`WHERE status = 'aguardando'` — playbook-database §7.3); divergência → não confirmar, logar como incidente.

**Severidade**: crítica.

## 11. Tokens de acesso a recurso

Vale para QR de ingresso, voucher, link de download, convite, link de reset — qualquer artefato que **é** a credencial de acesso a um recurso.

**Como identificar**: conteúdo do token é ID sequencial/adivinhável? A validação consulta o servidor ou "confia" no conteúdo? Existe marcação de uso para o que é single-use? O endpoint de validação é um oráculo aberto (sem auth/rate limit)?

**Como resolver**
1. **Referência opaca** — UUID aleatório ou token de 128+ bits criptográfico. Token assinado (HMAC) validável offline só se a validação precisar funcionar sem rede; senão, referência opaca + consulta é mais simples e revogável.
2. Single-use marcado **atomicamente**: `UPDATE ... SET usado_em = now() WHERE id = $1 AND usado_em IS NULL`, RowsAffected = 1 (dois validadores simultâneos = um passa).
3. Endpoint de validação autenticado e com rate limit.
4. Expiração adequada ao artefato (link de reset: minutos/horas, não dias).

**Severidade**: alta (token adivinhável/reusável); com IDOR (§7) vira crítica.

## 12. Validação de entrada / mass assignment

**Como identificar**: bind automático do request (`c.Bind`, `@RequestBody`, `Model.create(req.body)`) preenchendo **modelo de domínio/banco** — o cliente escreve `status`, `role`, `saldo`; campos sem validação de faixa/formato/tamanho após o bind.

**Como resolver**: **structs/DTOs de request dedicados por endpoint** contendo só os campos que o cliente pode enviar — mass assignment morre por construção; validação declarativa ou explícita logo após o bind (presença, faixa, comprimento, formato); rejeitar cedo com 400 por campo; limite de tamanho de body antes do parse (§17).

**Severidade**: alta quando o bind alcança campo sensível; média como higiene.

## 13. Exposição de dados e erros

**Como identificar**: modelo de domínio serializado direto na resposta (vaza hash de senha, campos internos, dados de outros usuários); `err.Error()`/stack trace dentro de resposta HTTP (revela schema, confirma e-mails cadastrados); modo debug ligado fora de dev; endpoints de diagnóstico (`/metrics`, profiler) expostos sem auth.

**Como resolver**: DTOs de resposta explícitos (espelho do §12 — nada sai sem struct de saída dedicado); handler de erro central: erro de domínio → status + mensagem controlada; erro inesperado → 500 genérico + log completo server-side com correlation id (o id vai na resposta, o detalhe não); diagnóstico em porta/grupo interno.

**Severidade**: média a alta conforme o que vaza; hash de senha em resposta = crítica.

## 14. Headers e transporte

**Como identificar**: ausência de middleware de secure headers; CORS `*` com credenciais; cookie sem `Secure`; app aceitando HTTP puro em produção; rate limit por IP confiando em `X-Forwarded-For` de qualquer origem (contornável por header forjado).

**Como resolver**: middleware de secure headers como base — `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`/CSP `frame-ancestors`, `Referrer-Policy`; CSP `default-src 'self'` + exceções mínimas documentadas nas páginas sensíveis (camada 2 contra XSS §2); CORS com origem exata, nunca `*` com `AllowCredentials`; confiar no `X-Forwarded-For` **só** do proxy da plataforma (configurar o IP extractor).

**Severidade**: média (defesa em profundidade); CORS aberto com credenciais = alta.

## 15. SSRF

**Como identificar**: grep por client HTTP com URL derivada de input; qualquer feature "buscar de URL" (importar imagem por link, callback configurável). Alvos do atacante: metadata da cloud (`169.254.169.254`), serviços internos (`redis:6379`).

**Como resolver**: preferir **upload** (§16) a fetch-por-URL — elimina a classe; se inevitável: allowlist de esquema (https) e host, resolver DNS e bloquear IPs privados/link-local **na conexão** (protege contra DNS rebinding), não seguir redirects cegamente, timeout curto e limite de tamanho.

**Severidade**: alta se o vetor existir; informativo enquanto não houver fetch de URL.

## 16. Upload de arquivos

**Como identificar**: handler confiando em `Content-Type` do request ou na extensão; arquivo salvo com nome vindo do cliente (path traversal `../../`); sem limite de tamanho; servido do mesmo host com Content-Type permissivo (SVG com script = XSS §2).

**Como resolver**: validar **magic bytes** contra allowlist curta (jpeg, png, webp — **não** SVG de usuário); nome novo gerado (UUID + extensão do tipo real), nunca o original; limite de tamanho antes de ler; armazenar fora da árvore servida ou com `Content-Type` explícito + `nosniff`; dimensões máximas se houver processamento de imagem (decompression bomb).

**Severidade**: alta (upload sem validação); path traversal = crítica.

## 17. DoS e exaustão de recursos

**Como identificar**: servidor HTTP sem `ReadTimeout`/`WriteTimeout`/`IdleTimeout` (Go não tem default!); sem limite global de body; rota cara sem rate limit; **recurso reservável sem TTL** (bot reserva tudo para sempre — a variante de domínio mais comum).

**Como resolver**: limite de body global com exceção dimensionada só onde precisa; timeouts do servidor configurados; rate limiting nos públicos (playbook-backend §17); **TTL curto com liberação automática em toda reserva/trava de recurso**; back pressure interno (playbook-backend §7). DDoS volumétrico é camada de plataforma/CDN — registrar como limitação aceita, não prometer.

**Severidade**: média (hardening); reserva sem TTL = alta (nega o negócio).

## 18. Dependências e supply chain

**Como identificar**: scanner de vulnerabilidades da stack (ex.: `govulncheck` em Go — acusa só função alcançável; `npm audit`/`pip-audit`) na revisão e no CI; sanidade da lib nova: manutenção ativa, autor identificável, typosquatting no nome; lockfile sempre commitado; diff do manifesto sem entrada correspondente no `lib.md` = achado imediato (roles.md §6.9).

**Como resolver**: vulnerabilidade alcançável → atualizar; sem correção → substituir ou mitigar documentado com prazo; menor conjunto de dependências (stdlib primeiro); atualizar em cadência; CVEs por fontes atuais (Context7/advisories), nunca memória de treinamento.

**Severidade**: conforme CVE e alcançabilidade; processo violado (dep sem registro/CVE check) = REPROVADO por regra.

## 19. Logs, PII e LGPD

**Como identificar**: grep nos logs estruturados por `email|nome|cpf|telefone|senha|token|cookie|authorization|card`; middleware de dump de request body; DSN com senha em log de boot; token em query string (vai para access log de qualquer proxy). Dados de cartão: **não podem existir** em log nem banco próprio — com gateway embedado (Elements/Checkout) o número nunca toca o servidor; campo de cartão em request próprio = achado crítico + escopo PCI.

**Como resolver**: allowlist mental — IDs opacos sim, conteúdo não (`pedido_id` em vez de e-mail); **redação central por tipo** (ex.: `slog.LogValuer` em Go, serializer custom — o tipo com PII se auto-redige em qualquer log); tokens jamais em URL; retenção curta documentada; PII é dado de negócio (banco, protegido por §7), não dado de log.

**Severidade**: alta (PII em log de terceiro = incidente LGPD/GDPR); credencial/token em log = crítica (REPROVADO).

### 19.1 Minimização de dados — motor de busca clínica (Freya)

> Regra viva registrada em 2026-07-15 (auditoria de arquitetura/segurança da funcionalidade de busca
> sinais→doenças). Não é ADR — promover a ADR se/quando E08 (contas) introduzir a primeira tabela de
> identificação de pessoa. Base normativa: skill `lgpd`.

O schema clínico (`backend/migrations/000002_schema_clinico.up.sql`) não tem nenhuma coluna de pessoa —
é 100% catálogo. A única superfície de dado pessoal potencial da funcionalidade são os **logs
operacionais** (IP de origem, URL completa em request logs de plataforma), não o banco. Exigências para
a implementação da rota de busca (task 0007, `POST /diagnosticos/busca`):

1. **POST, não GET, para qualquer input clínico** (sinais/espécie no body, nunca em query string) — a
   query string cai em `httpRequest.requestUrl` dos request logs automáticos do Cloud Run por padrão; o
   body não.
2. **Allowlist de log**: logar só `correlation_id`, status, latência, contagem de resultados. Nunca
   sinais, espécie, body ou headers de request.
3. **Correlation ID** gerado por fonte criptográfica (`crypto/rand`/UUIDv4) — nunca derivado de IP ou
   `math/rand`.
4. **Retenção curta** para o bucket/sink de request logs (7–14 dias), documentada em `doc.md §13`,
   separado de logs de auditoria de mais longo prazo.
5. Não confiar em `X-Forwarded-For` fora do proxy da plataforma se um rate limit por IP for adicionado
   (§14).

Candidato a script de gate (`scripts/audit-pii.sh`, ainda não criado): grep por
`log\.(Info|Warn|Error|Debug).*(sinais|especie|body|App-Key|Forwarded)` (esperado vazio) e por
`math/rand` em caminho de geração de correlation ID.

### 19.1.1 A auditoria de conteúdo NÃO se destina a dado pessoal (E07, task 0083)

`auditoria_conteudo` guarda o valor **completo** de campos de texto livre editáveis por humano — e
campo de texto livre é o vetor clássico de entrada de dado pessoal não previsto: *"caso da paciente
do Dr. X, tutora Fulana, telefone…"*. Se isso acontecer, o **regime LGPD da tabela inteira muda**:
uma trilha append-only, sem previsão de expurgo, passa a conter dado pessoal que alguém pode pedir
para eliminar — e a tabela foi construída justamente para não permitir DELETE.

Três medidas, todas de custo praticamente zero:

1. **Aviso na UI de edição** (task 0088): o campo diz, ao lado, que não se escreve identificação de
   paciente, tutor ou colega ali.
2. **Comentário na tabela** (migration `000013`), para quem for mexer nela daqui a seis meses sem
   ler este playbook.
3. **Nada de IP, device id de hardware ou campo de "autor"** na tabela — decisão D7 do PRD do E07.
   O `editor_rotulo` é auto-declarado e tem comentário de coluna dizendo que **não é autenticação**.

Se dado pessoal entrar mesmo assim, o caminho é: identificar pelo `correlation_id`, **reverter a
alteração** (task 0086) e tratar o evento remanescente como incidente de privacidade — não existe
`UPDATE` que o apague, e essa é a razão de o aviso vir antes.

## 20. Timing e comparação de segredos

**Como identificar**: grep por `==`/`equals`/`bytes.Equal` comparando token, assinatura, hash ou chave; branch de login que retorna antes de custo constante (§5).

**Como resolver**: comparação constant-time (`crypto/subtle.ConstantTimeCompare` ou equivalente da stack); melhor: armazenar e comparar **hash** do token (SHA-256) — lookup por hash é seguro e o banco nunca guarda o token vivo; libs oficiais (webhook §9, argon2/bcrypt §4) já fazem certo — não reimplementar.

**Severidade**: média isolada (higiene barata); token vivo armazenado sem hash sobe para alta.

## 20.1. Rotação de segredos e evidência de infraestrutura (task 0066 — F-01, F-09, F-12)

### Por que esta seção existe

Em 2026-07-30 a rotação da senha do Neon foi registrada como **concluída** no `roadmap.md` e no
`state.md`. Ela **não tinha sido executada**: o secret `freya-database-url` seguia com uma única
versão, de 2026-07-20. Quando a senha foi de fato rotacionada, em 2026-07-31, a produção caiu —
`HTTP 500` em todos os endpoints de banco, porque o Secret Manager continuava com a senha antiga.

O problema não foi a rotação faltante. Foi o mecanismo de rastreamento ter aceitado um fechamento
**sem verificação**. Dívida fechada no papel e aberta na realidade é pior que dívida assumida.

### Regra: item de infraestrutura só fecha com evidência de comando

Nada de "foi feito". O fechamento precisa colar, no PR ou no relatório de auditoria:

```
CLAIM   : o que se afirma estar verdadeiro
COMANDO : o comando que verifica, reproduzível por outra pessoa
ESPERADO: qual saída confirmaria o claim
REAL    : a saída de verdade, colada
VEREDITO: pass / fail
```

**A saída negativa vale mais que a positiva.** Conectar com sucesso não prova que o TLS valida
certificado; só uma conexão que **falha contra um certificado inválido** prova. Quando existir um
caminho negativo, ele é obrigatório.

### Política de rotação

| Segredo | Prazo | Gatilhos de rotação imediata |
|---|---|---|
| `freya-app-key` | **90 dias** (última rotação: **2026-10-06** → próxima até **2027-01-04**), e ~~backstop de 60 dias enquanto o E05 não entregar autenticação por usuário~~ *(o backstop venceu em 2026-09-30 e a rotação foi feita; o E05 existir **não** fecha o F-01 — decisão do PO pendente sobre manter ou dispensar o backstop daqui para frente)* | APK redistribuído; aparelho da usuária perdido/trocado; qualquer suspeita de exposição |
| `freya-database-url` | **180 dias** | suspeita de exposição; saída de pessoa com acesso |
| `freya-editor-key` (E07, task 0074) | **90 dias** | editora informa que digitou a chave em aparelho de terceiro; qualquer aparelho com o Modo Editor perdido; volume anômalo no evento `escrita_conteudo_clinico`; `auth_falhou{motivo=editor_key_invalida}` em série; saída de pessoa com acesso de edição |

**A chave de editor rotaciona sem o ritual da `APP_KEY`** — e a diferença importa. A `APP_KEY` vive
dentro do APK, então trocá-la sem redistribuir o aplicativo derruba a usuária (F-09). A chave de
editor **não é distribuída**: é digitada ao ativar o Modo Editor e vive só em memória (task 0088).
Rotacionar é adicionar a versão nova, apontar o serviço e avisar a editora — quem estiver com o Modo
Editor ligado toma um 401 e digita de novo. O custo de errar é uma redigitação, não um app morto.

**Sequência obrigatória da `APP_KEY`** (o cliente é sideload, sem atualização automática):

0. **Fixar o serviço na versão atual do secret** (`--update-secrets=APP_KEY=freya-app-key:<n>`).
1. Gerar a chave nova e adicionar como **nova versão** do secret.
2. Build do APK com a chave nova.
3. **Instalar e confirmar** no aparelho da usuária.
4. **Corte:** apontar o serviço para a versão nova (`…=freya-app-key:<n+1>`).
5. **Só então** desabilitar a versão anterior.

Inverter os passos 3 e 4 derruba o app dela — é a mesma classe de falha do F-09.

> **O passo 0 foi acrescentado em 2026-08-01, e não é burocracia.** A referência nascera como
> `secretKeyRef.key = latest`, e com `latest` o **passo 1 já é o corte**: o Cloud Run resolve o
> segredo no início de cada instância, e com scale-to-zero a próxima instância fria — a qualquer
> hora, sem ninguém olhando — passaria a exigir a chave nova enquanto a usuária ainda tem o APK
> antigo. A sequência documentada, seguida ao pé da letra, quebrava o app dela entre os passos 1 e 3.
> Com a versão fixa, publicar a chave nova é inerte e o corte é um comando explícito, feito na hora
> que se escolhe. Custo: toda rotação futura exige um deploy — que é exatamente o ponto.

**Estado da rotação em curso (2026-08-01):** produção fixada na **v1**, **v2 publicada** e idêntica à
chave embutida no APK entregue. Falta o passo 4 (corte), que aguarda a instalação no aparelho da
veterinária, e o passo 5. *(Superado — ver a rotação de 2026-10-06 abaixo.)*

### Rotação v2 → v3 (2026-10-06) — executada, com a sequência provada

**Por que agora:** o backstop de 60 dias venceu em 2026-09-30 e o PO decidiu rotacionar. **Estado de
partida (descoberto, não presumido):** o serviço referenciava `APP_KEY` como `latest` — o **passo 0 do
runbook tinha se perdido**, porque o CD faz `--set-secrets=APP_KEY=freya-app-key:latest` a **cada
deploy**. Pinar o serviço e publicar a versão nova só é inerte se **nenhum deploy rodar no meio**: a
rotação começou depois dos deploys do dia e **nenhum merge que dispare o CD** ocorreu até o corte.

| Passo | Comando (resumo) | Esperado | Real |
|---|---|---|---|
| baseline | `curl` com v1, v2 e sem chave | v1 401 · v2 200 · sem chave 401 | **401 · 200 · 401** |
| 0 · fixar | `gcloud run services update --update-secrets=APP_KEY=freya-app-key:2` | revisão nova, 100% do tráfego | `00032`, `secretKeyRef.key: '2'` |
| 1 · publicar | `openssl rand -hex 32 \| gcloud secrets versions add … --data-file=-` (sem imprimir) | v3 criada, serviço inalterado | v3 criada; v2 **200**, v3 **401** no serviço fixado |
| validar | revisão marcada **sem tráfego** (`--no-traffic --tag=rot`, `APP_KEY=…:3`) | v3 200 · v2 401 na tag; produção ainda v2 | **200 · 401**; produção **200** (v2) |
| 2 · APK | `flutter build apk --release --dart-define=APP_API_KEY=<v3>` | `INTERNET`, assinatura `CN=Freya`, só a v3 no `libapp.so` | ✅; SHA-256 do certificado `08c2dca3…cb045`; v3 em 3 libs, **0** da v2 |
| 4 · corte | `update-traffic --to-latest` + `--remove-tags=rot` | 100% na revisão validada, `latestRevision: true` | `00033`, **v3** |
| verificação | matriz de chaves nas **duas** URLs do serviço | v3 200 · v2/v1/sem chave 401 · `/health` 200 | **idêntico** nas duas |
| 5 · desabilitar | `gcloud secrets versions disable 2` e `1` (**reversível**) | v3 única ativa; serviço intacto | ✅; `/health` 200 e v3 200 depois |

**O que isto ensina além do runbook:**
1. **`--no-traffic` fixa o tráfego numa revisão** e o serviço deixa de seguir `latestRevision`. Sem
   `update-traffic --to-latest` no corte, todo deploy seguinte **cria revisão e não recebe tráfego**.
2. **A rotação com CD em `latest` não é reversível por `rollback.yml` sem cuidado:** revisões antigas
   apontam para uma versão agora **desabilitada** (a `00032` usa a v2) e não sobem. *(Inferência pela lógica do
   `rollback.yml` — alvo = revisão anterior **por data de criação** —, **não observada**: entre 13:36 e 14:21
   o alvo era a `00032`/`00033`; a criação da `00034` (14:21) o deslocou e o deploy `00035` o manteve em uma
   revisão com a v3. **Depois de qualquer rotação, conferir o alvo antes de um incidente.)*
3. **Não havia nenhum tráfego real** (nenhuma requisição à API **nos logs retidos** — 30 dias, o mais antigo é de 2026-10-06; a janela de ~15/08 a ~06/09 **já saiu da retenção e não é observável** — não há ausência de log, há falta de dado), então o
   corte não derrubou ninguém — mas **todo APK anterior a este** passa a receber 401. O APK novo foi
   gerado e conferido; **instalá-lo** nos aparelhos é o passo humano que o runbook sempre teve.
4. Não existe suporte a **duas chaves simultâneas** no middleware (`appkey`): a rotação é um corte seco.
   Aceito enquanto o F-01 não fecha de verdade.

> **A rotação da `APP_KEY` não fecha o F-01.** A chave nova volta ao mesmo APK, extraível com
> `unzip` + `strings`. É **mitigação**: invalida a chave comprovadamente vazada e reduz a janela.
> A solução real é autenticação por usuário (E05). Severidade rebaixada de crítica para **alta**,
> não fechada.

### TLS de banco: `verify-full` é mínimo, e é imposto por código

`require` **cifra mas não valida** o certificado — aceita qualquer servidor, inclusive um no meio do
caminho. Medido em 2026-07-31: um Postgres com certificado auto-assinado aceita conexão `require`
sem reclamar e é rejeitado por `verify-full` com `x509: cannot validate certificate`.

A elevação vive em `config.EndurecerTLS`, não no valor do secret, e vale para **todos** os binários
que conectam (`api`, `migrate`, `curar`, `curar-casos`). Motivo: secret é digitado por pessoa, e a
próxima rotação poderia rebaixar o modo sem ninguém notar. Loopback fica intocado — dev e CI não têm
certificado e o tráfego não sai da máquina.

## 20.2. Riscos aceitos formalmente (task 0072)

Risco aceito **não é lacuna esquecida**: tem dono, justificativa e gatilho de reavaliação. Um item
que sai daqui sem gatilho vira dívida silenciosa, que é o que o F-09 já custou ao projeto.

### F-11 — sem branch protection (aceito em 2026-07-31)

**Situação.** O invariante "nada entra na `main` sem PR" (roles.md §6.5) depende hoje só de
disciplina — a plataforma não o aplica.

**Verificado, não presumido:** no plano Free do GitHub, repositório **privado** não tem branch
protection *nem rulesets*:

```
$ gh api repos/mclovin137/Freya/rulesets
{"message":"Upgrade to GitHub Pro or make this repository public to enable this feature.","status":"403"}
```

Não existe caminho gratuito, nem pela API moderna.

**Opções e veredito:**

| Opção | Veredito |
|---|---|
| Tornar o repositório público | **Descartado.** 78 arquivos do catálogo curado estão versionados em `curadoria/` (67 fichas + 10 casos). Publicar entrega de graça exatamente o ativo que a task 0068 tenta proteger de raspagem — trocaria um risco médio por vazamento completo e imediato |
| GitHub Pro pago | Colide com ADR-0003 (custo zero). Exigiria exceção explícita registrada |
| **Aceitar o risco** | **Escolhido pelo PO em 2026-07-31**, com controle compensatório |

**Controle compensatório (detectivo, não preventivo — e isso importa):** checagem periódica de
commit direto na `main` fora de merge de PR, acoplada à rotina semanal da task 0064. Detecta depois
do fato; não impede. Chamar isso de mitigação equivalente seria mentir para o próprio checklist.

**Gatilhos de reavaliação** — qualquer um reabre a decisão:

1. a equipe passar de uma pessoa (some a premissa que torna o risco tolerável);
2. o repositório deixar de ser privado por qualquer motivo;
3. revisão da restrição de custo zero (ADR-0003).

### F-01 — chave estática no cliente (mitigado, não fechado)

Ver §20.1. Severidade rebaixada de crítica para **alta** com a rotação; fecha de verdade só com
autenticação por usuário (**E05**). Backstop: **60 dias** sem E05 → nova rotação.

### F-05 — `run.invoker=allUsers` (residual aceito)

A API é pública porque o cliente móvel não faz IAM auth. Rate limiting (0068) encarece a raspagem,
não a impede. ~~Fecha com acesso autenticado no **E05**.~~ → **O E05 entrou em produção em 2026-08-10
e NÃO fechou este item:** o app é utilizável sem conta por decisão de produto (o titular convidado é
do desenho), então a API continua pública. **Residual segue aceito**, agora por motivo declarado.

### E13 — gabarito da trilha no export diário (aceito em 2026-08-12)

**Situação.** O `export-clinico.yml` copia conteúdo clínico para a branch `dados/export` com
**allowlist explícita de tabelas** (`--table`). O E13 acrescenta conteúdo didático com **gabarito**
(`trilha_gabarito`: resposta correta, explicação e peso). Incluí-lo no export põe o gabarito completo
no **histórico do git, de forma permanente** — histórico é imutável e passa por PR.

**Decisão do PO (2026-08-12), pergunta Q3 do refinamento do E13:** **o gabarito entra no export.**

**Justificativa.** A alternativa é um backup que não restaura a avaliação: o `restore-drill.sh`
passaria verde tendo recuperado conteúdo sem gabarito, e a evidência de DR mentiria sobre a própria
cobertura — o defeito exato que a regra *"contagem não é conteúdo"* existe para impedir. O
repositório é **privado**, e o adversário que já pode ler o repositório tem acesso ao banco de
qualquer forma.

**O que NÃO entra, em nenhuma hipótese:** `trilha_progresso` e `trilha_resposta_avaliacao`. São dados
pessoais vinculados à conta; PII em histórico de git é irreversível, e o direito de eliminação
(LGPD art. 18) deixaria de ser exequível no dia em que a primeira linha fosse exportada.

**Gatilhos de reavaliação:**

1. **o repositório deixar de ser privado** — reavaliação imediata e bloqueante;
2. a trilha passar a ter avaliação com valor externo (certificado, nota que conte para alguém);
3. qualquer colaborador novo com acesso de leitura ao repositório que não seja da curadoria.

**Dono:** `security`. **Verificação:** a task 0092 prova, com saída negativa, que o progresso **não**
aparece no dump e que o `restore-drill.sh` reprova quando o conteúdo da trilha some.

### Actions pode criar pull requests (aceito em 2026-10-06 — task 0111)

**Situação.** O `export-clinico.yml` abre, com o `GITHUB_TOKEN`, o PR que o revisor lê como controle de
calibragem do conteúdo clínico (D9 do E07). A configuração do repositório
`can_approve_pull_request_reviews` estava `false`, então o `gh pr create` do workflow falharia com
*"GitHub Actions is not permitted to create or approve pull requests"* — mais um passo que nunca tinha
rodado em produção.

**Decisão do PO (2026-10-06):** **ligar a opção.**

```
$ gh api -X PUT repos/mclovin137/Freya/actions/permissions/workflow \
    -f default_workflow_permissions=read -F can_approve_pull_request_reviews=true
$ gh api repos/mclovin137/Freya/actions/permissions/workflow
{"default_workflow_permissions":"read","can_approve_pull_request_reviews":true}
```

**O que a opção libera, e o que não.** Deixa um workflow **criar e aprovar** PRs com o token efêmero do
job. `default_workflow_permissions` segue `read`: cada job continua pedindo o que precisa. Hoje não
fura gate nenhum, porque **não existe branch protection** (F-11): nada exige aprovação para mergear, e o
passe de julgamento (§6.4) é humano. **Um PR aberto pelo `GITHUB_TOKEN` não dispara CI** — e este
registro **não concede exceção** ao invariante "nenhum merge sem CI verde" (roles.md §6.4): mergear um
PR `dados/export` hoje o violaria, e o `classificar-task.sh` ainda o marcaria ÉPICO (gatilho 6). Como
mergear esses PRs é **decisão pendente do PO** (registrada na task 0111); até lá o workflow produz o
PR para **revisão**, não para merge.

**Gatilhos de reavaliação** — qualquer um reabre a decisão e **desliga a opção**:

1. branch protection / rulesets passarem a existir (a opção deixaria de ser inofensiva: um workflow
   poderia aprovar o próprio PR e satisfazer uma regra de revisão obrigatória);
2. entrar um segundo colaborador com acesso de escrita (é o gatilho 1 do F-11);
3. qualquer workflow novo, além do `export-clinico`, passar a abrir PR.

**Dono:** `security`.

## 20.3. Residual do E07 — escrita em conteúdo clínico sem autoria · **FECHADO em 2026-08-11**

> **Este residual foi fechado pela task 0091, antes de o épico chegar a produção.** A escrita passou
> a exigir **conta com permissão** (`papel_permissao`, consultado a cada escrita, sem cache), e
> `auditoria_conteudo.usuario_id` passou a registrar **quem** alterou. A `X-Editor-Key` deixou de
> existir. O texto abaixo fica como registro do que foi aceito e por quanto tempo — não como estado
> atual.
>
> **O que mudou na prática:** liberar acesso é `UPDATE usuario SET papel='CURADOR'`; revogar é o
> inverso, e vale na requisição seguinte. Ampliar o que um papel pode é `INSERT INTO
> papel_permissao`. Nada disso exige deploy. `sinal.criar` — a escrita de maior alcance — nasce só
> com `ADMIN`.
>
> **O que NÃO mudou:** os gatilhos 2, 3 e 5 abaixo continuam válidos como sinais de incidente. O
> gatilho 1 (chave compartilhada com terceiro) perdeu o objeto.

**Histórico — aceito pelo PO em 2026-08-02, reafirmado com o risco apresentado por escrito.**

O E07 abre a primeira superfície de **escrita** em conteúdo clínico da API. A escrita é
autenticada por uma **chave compartilhada** (`X-Editor-Key`), não por conta de usuário — mesmo com
o E05 já em produção desde 2026-08-10. Consequência direta: **a auditoria registra o que mudou, não
quem mudou.** O `editor_rotulo` é auto-declarado, falsificável, e nenhuma decisão pode depender dele.

O que o pacote de controles entrega, e o que ele explicitamente **não** entrega:

| Controle | Contra quem funciona | Contra quem NÃO funciona |
|---|---|---|
| `X-Editor-Key` (task 0074) | qualquer um que só tenha o APK — converte "quem tem o APK escreve" em "quem tem o APK lê" | quem tiver a chave |
| Rate limit de escrita por IP | tráfego automatizado de um mesmo cliente (o XFF forjado deixou de contornar — task 0090) | quem troca de IP de verdade: dados móveis, VPN, proxy |
| **Quota global por janela** (task 0074) | **atacante com a chave E com controle do IP** — é o único que sobrevive a essa premissa | escrita lenta e paciente, dentro do teto |
| Auditoria append-only (task 0073) | adulteração do próprio registro | não previne nada: é detecção e reversão |
| Export diário + diff de PR (task 0082) | inflação de peso e alteração em massa — **o controle de calibragem do épico** | janela entre a edição e o export do dia seguinte |
| Kill switch `EDICAO_HABILITADA` | permite parar a hemorragia sem deploy de código | nada do que já foi escrito |

**Gatilhos de reavaliação deste residual** (qualquer um reabre a decisão):

1. A chave de editor for compartilhada com uma **terceira pessoa** — a partir daí "quem editou" deixa
   de ser respondível até por eliminação.
2. Aparecer o **primeiro incidente real** de conteúdo alterado de forma não explicada.
3. O digest diário passar a mostrar volume que **nenhuma editora reconhece** como seu.
4. O app for distribuído para **além do círculo atual** (loja pública, mais de um aparelho).
5. Qualquer edição passar a tocar **dose de medicamento** por um caminho que não seja o campo
   `conduta` já auditado.

Fechamento real = escrita **por conta**, com `auditoria_conteudo.usuario_id`. A migration 000013
deixa isso preparado como um `ADD COLUMN` nullable e diz isso em comentário — não reservou coluna
porque reservar hoje seria especulação.

**Foi exatamente esse o caminho.** A migration `000015` fez o `ADD COLUMN` previsto, e o trigger
passou a gravar a conta declarada em `SET LOCAL freya.usuario_id`. Escrita de fora da API
(`cmd/curar`, `psql`, migration) segue com `usuario_id = NULL` e `origem = 'admin'` — o que é a
resposta certa, e é como se distingue "editado por alguém" de "escrito por fora".

### `X-Forwarded-For` — achado e correção, ambos em 2026-08-10 (tasks 0074 e 0090)

**O achado (0074).** `ratelimit.ClienteIP` e o `client_ip` do `auth_falhou` liam o elemento **mais à
esquerda** do `X-Forwarded-For` — que é o que o cliente escreve. Provado contra a API local (nunca
produção): com IP fixo o limitador fechava na 4ª requisição; com o cabeçalho forjado variando,
**8 de 8 passavam**. O rate limit da 0068 e o `client_ip` da 0070 eram contornáveis com um header.

**A correção (0090).** A leitura passou a ser **da direita para a esquerda**: o cliente não consegue
escrever depois do proxy, então o que ele mandar fica sempre à esquerda do que o proxy acrescenta.
O número de proxies confiáveis é configurável (`XFF_PROXIES_CONFIAVEIS`, default **0** — correto
para o Cloud Run acessado direto; vira 1 no dia em que houver um balanceador na frente). O pacote
`appkey` tinha uma **segunda cópia** da regra e passou a delegar para a mesma função — duas cópias
de uma regra de segurança significam consertar em dois lugares e esquecer um.

**Evidência do depois** (§6.1 do PRD do E07): forjado rotativo passa a fechar; cinco clientes reais
distintos seguem independentes — o contra-teste que prova que a correção não jogou tudo num balde só.

**O que continua valendo:** o rate limit por IP volta a ser controle, com as ressalvas estruturais
de sempre — CGNAT põe milhares de assinantes no mesmo IP, o estado é por instância e em memória, e
com `maxScale=2` o pior caso é ~2× o teto. Prevenção real de escrita é a **quota global no banco**,
que não depende de IP nenhum.

## 21. Checklist de auditoria

Passe de julgamento de segurança (roles.md §6.4) — percorrer o que o diff toca:

1. **Secrets**: diff e histórico limpos? Env/config sem valor real? (§8 — REPROVADO se violado)
2. **Auth**: rota nova exige autenticação correta? Grupo protegido? (§6, §7)
3. **Posse**: recurso possuído filtrado por dono na query? (§7)
4. **Entrada**: DTO dedicado + validação + limite de body? (§12, §17)
5. **Saída**: DTO de resposta, erro genérico, nada interno vazando? (§13)
6. **SQL**: algum SQL concatenado/dinâmico fora do padrão? (§1)
7. **Valores**: preço/estado sempre server-side? Webhook verificado? (§9, §10)
8. **Logs**: PII/token em algum log novo? (§19 — REPROVADO se credencial)
9. **Dependência nova**: `lib.md` + CVE verificado? (§18 — REPROVADO se ausente)
10. **Segredos comparados**: constant-time / hash armazenado? (§20)
11. **Infraestrutura**: todo item de infra fechado traz **claim → comando → saída esperada → saída
    real → veredito**? (§20.1 — REPROVADO se fechado só com "foi feito"; a saída **negativa** é
    obrigatória quando existir caminho negativo)

Classificar cada achado (crítica/alta/média/baixa) com vetor concreto; teórico sem vetor = informativo.

---

## 22. Autenticação (futura/opcional) — Argon2id + pepper

> **Auth NÃO é obrigatória no MVP** (decisão do usuário) — a base deve ser preparada para recebê-la
> sem exigi-la hoje. Esta seção é a convenção a seguir **quando** a task de autenticação abrir; nesse
> momento ela é promovida a ADR (roles.md §6.1). Registrada aqui para não se perder e não envelhecer como ADR prematuro.

**Onde aparece**: cadastro/login, quando o épico de contas (E08) ou uma auth antecipada for implementada.

**Como fazer**
- Hash de senha com **Argon2id**: `golang.org/x/crypto/argon2` (`IDKey`). Parâmetros OWASP (piso):
  `m=19 MiB, t=2, p=1` (revisável para `m=46 MiB, t=1, p=1` se a memória da instância permitir sem
  pressão no cold start do Cloud Run). Salt aleatório por senha (16 bytes), armazenado junto ao hash.
- **Pepper**: segredo estático da aplicação (não por usuário), **fora do banco** — via env/**Secret Manager**
  (mesmo padrão do `X-App-Key`). Combinado à senha antes do Argon2id. Guardar `pepper_version` junto ao hash
  desde a primeira migration de usuário, para permitir **rotação** sem quebrar hashes existentes.
- Comparação de hash em **tempo constante** (§20). Nunca logar senha, hash, salt ou pepper (§19).
- Dimensionar a memória do Argon2id no Cloud Run **quando a auth chegar**, não antes (YAGNI de schema/infra).

**Severidade se violado**: crítica (armazenamento de senha) — mas só existe superfície quando a auth for implementada.
