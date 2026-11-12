# Coesão, acoplamento, trade-offs e priorização

*Um guia de decisão para quem desenha software que precisa mudar*

Cristóvão Augusto · Outubro de 2026 · síntese do *Caderno de Ciência da Computação*

> Consulta seletiva: abra só a seção necessária; não cria obrigação. Regras e ADRs do projeto prevalecem; anti-overengineering (`playbook-backend.md` §21) é o critério dominante.

---

## Sobre este artigo

Este artigo reúne, num texto só, tudo o que o *Caderno de Ciência da Computação* apresenta sobre quatro temas que se cruzam o tempo todo: **coesão**, **acoplamento**, **trade-offs** e **priorização**. O material estava espalhado por capítulos de design de software, pelas resenhas de *Fundamentos da Arquitetura de Software*, *Arquitetura de Software: as partes difíceis*, *Criando Microsserviços* e *Aprenda Domain-Driven Design*, pelos artigos do Akita sobre processo e legado, pelo capítulo de Scrum e Kanban e por aulas do MBA. Aqui ele aparece reorganizado em torno de uma única pergunta:

> **Quando eu mudar alguma coisa, quanto isso vai custar, e onde devo gastar o esforço que tenho?**

Coesão e acoplamento respondem à primeira metade: são as duas forças que decidem quanto custa uma mudança. Trade-off é o nome do que acontece quando você tenta reduzir esse custo: toda decisão melhora alguma coisa e piora outra. E priorização responde à segunda metade: com tempo e atenção limitados, em que mudança, refatoração, risco ou extração vale a pena investir primeiro.

O texto foi escrito para ser lido em sequência, mas cada parte se sustenta sozinha. Os exemplos vêm do mesmo universo do caderno: um TMS (sistema de gestão de transporte) com cotação de frete, rastreamento e faturamento, um e-commerce com pedidos e pagamentos, e os projetos do próprio caderno, como o Prospero (mercado financeiro), o Ariel (TMS em monólito modular) e a Íris (gateway de IA). O código está em Java, a linguagem principal do caderno.

### Como o artigo está organizado

1. **A pergunta de fundo:** o custo de mudança e o raio de explosão.
2. **Coesão:** definição, a escala de sete tipos, a métrica LCOM4 e os sinais de alerta.
3. **Acoplamento:** os tipos clássicos, as métricas de Robert Martin, a conascência de Page-Jones, e a diferença entre injetar uma dependência e inverter uma dependência.
4. **Acoplamento entre serviços:** quantum arquitetural, as três forças do acoplamento dinâmico, os tipos de Newman, eventos que acoplam, contratos e reuso.
5. **Quando mais coesão e menos acoplamento não é melhor:** a classe Deus razoável, os excessos e o modelo de equilíbrio de Khononov.
6. **Trade-offs:** as leis da arquitetura, as características de arquitetura, o método de análise de *As partes difíceis* e os principais catálogos de decisão.
7. **Priorização:** de características, de investimento por subdomínio, de refatoração, de extração, de riscos, de incerteza e do fluxo de trabalho.
8. **Roteiro prático**, exercícios comentados, glossário e referências.

---

## 1. A pergunta de fundo: quanto custa mudar?

### 1.1 Por que esses conceitos existem

Os termos *coesão* e *acoplamento* nasceram com Larry Constantine e Edward Yourdon em *Structured Design* (1979). Eles não foram propostos como notas de beleza do código, e sim como **ferramentas para reduzir o custo de mudança**. Alguns anos antes, David Parnas tinha publicado *On the Criteria To Be Used in Decomposing Systems into Modules* (1972), com a ideia que está por trás de tudo o que vem depois: **cada módulo deve esconder uma decisão que pode mudar**. Se a decisão está escondida atrás de uma interface pequena, ela pode mudar sem que ninguém de fora perceba.

As duas definições, na forma que o caderno usa:

- **Coesão** mede o quanto as coisas dentro de um módulo pertencem juntas. Uma classe coesa tem uma única razão para existir, e todos os seus métodos trabalham sobre os mesmos dados.
- **Acoplamento** mede o quanto um módulo depende de outros: quanto ele precisa saber deles e quanto sofre quando eles mudam.

O objetivo clássico é **alta coesão e baixo acoplamento**, e os dois andam juntos. Quando uma classe faz coisas demais (baixa coesão), ela acaba dependendo de tudo (alto acoplamento), e qualquer mudança em qualquer lugar a obriga a mudar também.

### 1.2 O raio de explosão

A pergunta prática por trás das duas métricas é uma só: **quando eu mudar X, quantos outros lugares vão quebrar ou precisar mudar?** O caderno chama isso de *raio de explosão* de uma mudança. No primeiro laboratório do capítulo de coesão e acoplamento, você clica num módulo para "alterá-lo" e vê em vermelho todos os que dependem dele, direta ou indiretamente, e que precisam ser recompilados, retestados ou podem quebrar.

Dois sistemas com as mesmas funcionalidades podem ter raios muito diferentes:

| Situação | Raio de uma mudança no módulo de utilidades |
|---|---|
| Um `PedidoUtils` usado por todos, que ainda depende do repositório | O sistema inteiro: todo mundo importa a classe, e ela arrasta o banco junto |
| Interfaces no domínio, implementações nas bordas, eventos para avisar o resto | Só a implementação alterada; quem depende do contrato nem recompila |

Ciclos pioram tudo. Se `PedidoService` depende de `Repositorio` e `Repositorio` depende de `PedidoService`, não dá para testar, implantar ou entender um sem o outro. O raio de explosão de qualquer um dos dois inclui o outro, sempre.

### 1.3 A tese deste artigo

Ao longo do texto, três ideias se repetem:

1. **O custo de uma dependência depende de quanto o outro lado muda.** Depender de `String` ou de `BigDecimal` não custa nada; depender do formato de resposta de uma API de transportadora custa a cada mudança da transportadora.
2. **Não existe solução sem custo.** Cada interface, evento, serviço ou abstração que reduz um tipo de acoplamento acrescenta indireção, rede, latência ou complexidade. É a primeira lei da arquitetura: tudo é trade-off.
3. **Atenção é o recurso escasso.** Não dá para deixar tudo perfeito. Priorizar é decidir, com critério, onde o custo de mudança realmente dói e onde ele pode ficar como está.

---

## 2. Coesão

### 2.1 O que muda junto fica junto

A formulação mais útil de coesão vem de Sam Newman, em *Criando Microsserviços*: **o que muda junto deve ficar junto**, de modo que uma mudança de negócio não exija alterar vários lugares. Robert Martin diz o mesmo com outras palavras no princípio da responsabilidade única (o S do SOLID): uma classe deve ter um único motivo para mudar.

Coesão não é tamanho. Uma classe pequena pode ser incoerente (três métodos sem relação nenhuma) e uma classe grande pode ser perfeitamente coesa (um agregado `Pedido` com quarenta métodos, todos protegendo as mesmas invariantes). O que importa é se os elementos do módulo compartilham dados e motivos de mudança.

### 2.2 A escala de Yourdon e Constantine

*Structured Design* classifica a coesão em sete tipos, do pior para o melhor. A escala aparece no capítulo 3 de *Fundamentos da Arquitetura de Software* e no capítulo de coesão e acoplamento do caderno, com estes exemplos:

| # | Tipo | O que une os elementos | Exemplo |
|---|---|---|---|
| 1 | **Coincidental** (pior) | Nada, além de estarem no mesmo arquivo | `PedidoUtils` com `formatarCpf()`, `enviarEmail()` e `calcularFrete()` |
| 2 | **Lógica** | Pertencem à mesma categoria, mas fazem coisas diferentes escolhidas por uma flag | `exportar(tipo)` com um `switch` que gera PDF, CSV ou XML |
| 3 | **Temporal** | Acontecem no mesmo momento | `init()` que abre conexão, aquece cache e registra métricas só porque tudo ocorre no startup |
| 4 | **Procedural** | Seguem uma ordem, mas operam dados diferentes | `validar()`, `salvar()` e `logar()` juntos porque vêm em sequência |
| 5 | **Comunicacional** | Operam sobre os mesmos dados | `gerarExtrato(conta)` e `calcularSaldo(conta)` |
| 6 | **Sequencial** | A saída de um passo é a entrada do próximo | Importação: ler linha → parse → validar → converter |
| 7 | **Funcional** (melhor) | Tudo contribui para uma única tarefa bem definida | `CalculadoraDeJuros.calcular(principal, taxa, prazo)` |

A escala é útil para nomear o problema numa revisão de código. "Esta classe tem coesão temporal" diz mais que "esta classe está estranha", e já aponta a saída: separar pelo que cada parte faz, não por quando ela roda.

### 2.3 Coesão baixa e coesão alta em código

O exemplo de coesão baixa do caderno é a classe que todo projeto acaba tendo:

```java
public class PedidoUtils {
    public static String formatarCpf(String cpf) { ... }
    public static BigDecimal calcularFrete(String cep) { ... }
    public static void enviarEmail(String para, String texto) { ... }
    public static boolean validarCupom(String codigo) { ... }
    public static byte[] gerarPdf(Pedido p) { ... }
    public static LocalDate proximoDiaUtil(LocalDate d) { ... }
}
```

São seis responsabilidades sem relação: coesão coincidental. Como todo mundo importa `PedidoUtils`, ela vira um ímã de dependências nos dois sentidos. Muitos módulos dependem dela (acoplamento aferente alto) e ela depende de muita coisa: biblioteca de PDF, SMTP, API de frete. Qualquer mudança aqui recompila e retesta o sistema todo.

O contraponto é um *value object* do DDD, com coesão funcional:

```java
public record Dinheiro(BigDecimal valor, Currency moeda) {
    public Dinheiro {
        if (valor.scale() > 2) throw new IllegalArgumentException("máximo 2 casas");
    }
    public Dinheiro somar(Dinheiro outro) {
        mesmaMoeda(outro);
        return new Dinheiro(valor.add(outro.valor), moeda);
    }
    public boolean maiorQue(Dinheiro outro) {
        mesmaMoeda(outro);
        return valor.compareTo(outro.valor) > 0;
    }
    private void mesmaMoeda(Dinheiro o) {
        if (!moeda.equals(o.moeda)) throw new IllegalArgumentException("moedas diferentes");
    }
}
```

Um conceito, seus dados e todas as regras sobre eles no mesmo lugar. Ninguém mais soma `BigDecimal` de moedas diferentes por engano, e a regra das duas casas decimais existe uma vez só. Repare que `Dinheiro` é pequeno, mas isso é consequência, não causa: a coesão vem de tudo nele trabalhar sobre os mesmos dois campos.

### 2.4 Medindo coesão: LCOM4

Uma forma objetiva de medir coesão é ver quais métodos usam quais campos. O **LCOM4** (*Lack of Cohesion of Methods*, versão 4) funciona assim:

1. Ligue dois métodos se eles usam um campo em comum ou se um chama o outro.
2. Conte quantos grupos desconectados sobram.

**LCOM4 = 1** indica uma classe coesa. **LCOM4 = 2 ou mais** indica várias classes coladas, e cada grupo é candidato a virar uma classe própria.

O laboratório do caderno usa um `PedidoService` com sete métodos e seis campos:

| Método | `pedidos` | `estoqueRepo` | `gateway` | `smtp` | `templateEmail` | `calcFrete` |
|---|:-:|:-:|:-:|:-:|:-:|:-:|
| `criarPedido()` | ● | ● | | | | |
| `cancelarPedido()` | ● | ● | | | | |
| `cobrar()` | | | ● | | | |
| `estornar()` | | | ● | | | |
| `enviarConfirmacao()` | | | | ● | ● | |
| `enviarCancelamento()` | | | | ● | ● | |
| `calcularFrete()` | | | | | | ● |

Há quatro grupos desconectados, logo **LCOM4 = 4**: a classe é, na verdade, `PedidoService`, `CobrancaService`, `NotificacaoService` e `FreteService` disfarçados de uma só. O efeito colateral mais visível aparece no teste: quem testa o cálculo de frete precisa montar um servidor de e-mail falso à toa, porque o construtor pede `smtp`.

### 2.5 Sinais de baixa coesão

O caderno lista quatro sinais que dispensam ferramenta:

- **Nomes genéricos:** `Utils`, `Helper`, `Manager`, `Common`. Se o nome não diz o que a classe faz, provavelmente ela faz muitas coisas.
- **Muitas dependências injetadas:** uma classe com mais de dez dependências no construtor raramente tem um motivo só para existir.
- **Métodos que não usam nenhum campo da classe:** estão ali por conveniência, não por pertencimento.
- **Mudanças de motivos diferentes caem sempre no mesmo arquivo:** é o *divergent change* do catálogo de Martin Fowler, em *Refactoring*. Se o layout do PDF, a regra fiscal e o envio de e-mail mudam toda semana na mesma classe, ela tem três razões para mudar.

O sinal oposto, *shotgun surgery*, é o de acoplamento: uma mudança de negócio obriga a tocar em muitos arquivos espalhados. Os dois são as duas faces do mesmo problema de fronteira.

---

## 3. Acoplamento

### 3.1 Os tipos clássicos

A escala de acoplamento de *Structured Design* também vai do pior ao melhor:

| # | Tipo | Como aparece | Exemplo |
|---|---|---|---|
| 1 | **Conteúdo** (pior) | Um módulo mexe no interior de outro | Uma classe altera campos privados de outra por reflexão, ou depende da ordem interna em que ela faz as coisas |
| 2 | **Comum (global)** | Vários módulos leem e escrevem um estado global mutável | `ConfigGlobal.taxa = 0.02`: qualquer um pode quebrar todos |
| 3 | **Externo** | Dois módulos dependem do mesmo formato imposto de fora | O layout CNAB de um banco: mudou o layout, mudam os dois |
| 4 | **Controle** | Quem chama controla o fluxo interno de quem é chamado | `salvar(pedido, true)`, em que o booleano decide se envia e-mail |
| 5 | **Carimbo (*stamp*)** | Recebe uma estrutura inteira para usar um pedaço | `calcularFrete(Pedido pedido)` que só lê o CEP |
| 6 | **Dados** | Recebe só o que usa | `calcularFrete(Cep cep, Peso peso)`: mudanças em `Pedido` não o afetam |
| 7 | **Mensagem / eventos** (melhor) | Quem publica não sabe quem ouve | `publicar(new PedidoPago(id))`: novos interessados entram sem mudar o publicador |

O acoplamento carimbo merece atenção porque é muito comum e parece inofensivo. Passar o `Pedido` inteiro é cômodo, mas faz `calcularFrete` depender da estrutura de `Pedido`, de `Cliente`, de `Endereco`, de tudo que vier junto. Entre serviços, o mesmo padrão desperdiça banda e acopla o consumidor a campos que ele nem lê.

### 3.2 Acoplamento alto e baixo em código

O exemplo de acoplamento alto do caderno junta cinco problemas em seis linhas:

```java
public class PedidoService {
    public void finalizar(Pedido pedido) {
        var repo = new PedidoRepositoryJdbc("jdbc:postgresql://prod/loja"); // infraestrutura fixa
        repo.salvar(pedido);
        var gateway = new GatewayCieloV3();                                    // fornecedor fixo
        gateway.cobrar(pedido.getCliente().getCartao().getNumero(), pedido.total()); // Demeter
        EmailUtil.enviar(pedido.getCliente().getEmail(), "Pedido confirmado"); // static
        ConfigGlobal.ultimoPedido = pedido.getId();                           // estado global
    }
}
```

Banco e URL fixos, fornecedor de pagamento fixo, navegação pela estrutura interna de `Cliente` e `Cartao` (violação da Lei de Demeter), utilitário estático e estado global. Para testar `finalizar`, é preciso um PostgreSQL de produção e o gateway de pagamento no ar. Trocar de gateway exige mudar a regra de negócio.

A versão com acoplamento baixo:

```java
public interface Pedidos { void salvar(Pedido p); }
public interface Cobranca { Recibo cobrar(Pedido p); }

public class FinalizarPedido {
    private final Pedidos pedidos;
    private final Cobranca cobranca;
    private final ApplicationEventPublisher eventos;

    public FinalizarPedido(Pedidos pedidos, Cobranca cobranca,
                           ApplicationEventPublisher eventos) {
        this.pedidos = pedidos; this.cobranca = cobranca; this.eventos = eventos;
    }

    public void executar(Pedido pedido) {
        Recibo recibo = cobranca.cobrar(pedido);           // qualquer gateway, ou um fake de teste
        pedido.marcarComoPago(recibo);                     // a regra fica no domínio
        pedidos.salvar(pedido);
        eventos.publishEvent(new PedidoPago(pedido.id())); // e-mail e nota fiscal ouvem
    }
}
```

A classe depende de abstrações que ela mesma define (inversão de dependência), recebe tudo pelo construtor (injeção) e avisa o resto por evento. Adicionar envio de SMS é criar um novo ouvinte, sem tocar aqui. No teste, passa-se um fake de `Cobranca` em memória.

### 3.3 Sinais de alto acoplamento

- `new` de classes concretas de infraestrutura no meio da regra de negócio.
- Cadeias como `a.getB().getC().getD()`, que violam a Lei de Demeter e amarram o chamador à estrutura interna de três classes.
- Testes que precisam de banco e rede para testar uma regra.
- Ciclos entre pacotes.

### 3.4 Medindo acoplamento: as métricas de Robert Martin

Robert C. Martin propôs métricas simples por módulo, retomadas em *Fundamentos da Arquitetura de Software* (cap. 3), em *As partes difíceis* (cap. 4) e na aula do MBA sobre revisão de arquitetura com agentes:

- **Ca (acoplamento aferente):** quantos módulos dependem deste.
- **Ce (acoplamento eferente):** de quantos módulos este depende.
- **Instabilidade:** `I = Ce / (Ca + Ce)`. Vale 0 quando todos dependem dele e ele de ninguém (estável, difícil de mudar) e 1 no caso contrário (instável, fácil de mudar).
- **Abstração:** `A` = fração de interfaces e classes abstratas no módulo.
- **Distância da sequência principal:** `D = |A + I − 1|`.

A intuição é que **o que é estável deve ser abstrato** (para ser estendido sem mudar) e **o que é concreto deve ser instável** (para mudar sem afetar ninguém). Módulos saudáveis ficam perto da linha `A + I = 1`. Os dois cantos ruins têm nome:

- **Zona da dor** (`A ≈ 0`, `I ≈ 0`): concreto e muito usado. Todo mundo depende dele e ele não tem abstração para ser estendido; mudar é caro. Exemplos: o `Repositorio` concreto e o `Util` do sistema acoplado.
- **Zona da inutilidade** (`A ≈ 1`, `I ≈ 1`): abstrato e pouco usado. Interfaces que ninguém implementa ou de que ninguém depende; complexidade sem retorno.

**Exemplo numérico.** Um módulo `frete-dominio` tem 6 dependentes (Ca = 6), depende de 1 módulo (Ce = 1) e 2 de suas 8 classes são interfaces (A = 0,25). Então `I = 1 / 7 ≈ 0,14` e `D = |0,25 + 0,14 − 1| ≈ 0,61`. Ele está perto da zona da dor: estável, muito usado e concreto demais. A saída é extrair as interfaces que os dependentes usam (subindo `A`) ou reduzir quem depende dele diretamente.

Na versão refatorada do laboratório do caderno, as interfaces ficam no canto estável e abstrato (`A = 1`, `I = 0`) e as implementações no canto instável e concreto (`A = 0`, `I = 1`). Os dois extremos ficam sobre a sequência principal: estável onde precisa, fácil de mudar onde muda.

A aula do MBA mostra como essas métricas viram revisão automatizada. A skill *arch-fitness-review* calcula, para a base e para o head de um pull request, complexidade, Ca, Ce, I, A, D, ciclos, violações de camada, LCOM4, duplicação e conascência, e um LLM interpreta só o delta. Um relatório típico diz: "o PR tirou o módulo `orders` da sequência principal (D 0,21 → 0,65), criou o ciclo `orders → billing → notifications → orders` e `OrderProcessor.process()` foi de complexidade 7 para 16". Nenhuma linha do diff, sozinha, mostraria isso.

### 3.5 Conascência: o vocabulário fino do acoplamento

O conceito de **conascência**, de Meilir Page-Jones, é o vocabulário mais preciso que o caderno apresenta para acoplamento (capítulo 3 de *Fundamentos*). Dois componentes são conascentes se **mudar um exige mudar o outro** para o sistema continuar correto.

As formas **estáticas** aparecem lendo o código; as **dinâmicas**, mais fortes, só aparecem em execução. Os exemplos abaixo vêm do laboratório de conascência do caderno, todos do dia a dia de um TMS:

| Forma | Tipo | Exemplo | Como enfraquecer |
|---|---|---|---|
| **Nome** | estática | `freteService.calcularFrete(pedido)` renomeado para `calcular(pedido)`: todos os chamadores mudam | É a mais fraca; a IDE resolve dentro do monólito. Entre serviços, vira contrato de API com versionamento |
| **Tipo** | estática | `double calcular(double pesoKg)` vira `BigDecimal calcular(BigDecimal pesoKg)` | O compilador ajuda dentro do monólito; entre serviços, mudar o tipo de um campo JSON quebra consumidores |
| **Significado** | estática | `if (entrega.getStatus() == 3)`, em que 3 quer dizer ENTREGUE, e o serviço de rastreamento usa o mesmo número | `enum StatusEntrega`; entre serviços, o nome no contrato (`"ENTREGUE"`), não o número mágico |
| **Posição** | estática | `new Endereco("Goiânia", "GO", "74000-000", "Rua 10", "250")`: trocar cidade e rua compila e grava errado | Builder, record com tipos próprios (`Cep`, `Uf`) ou parâmetros nomeados |
| **Algoritmo** | estática | O TMS e a integração com o ERP calculam o dígito verificador da chave do CT-e, cada um com sua implementação | Um único dono ou uma biblioteca compartilhada e versionada |
| **Execução** | dinâmica | `nf.calcularTotal()` chamado antes de `nf.adicionarItens(itens)` devolve zero | Objeto que não existe em estado inválido: construtor ou factory recebem os itens |
| **Tempo** | dinâmica | `erp.enviarPedido(p); Thread.sleep(2000); erp.consultarStatus(...)` | Webhook de retorno ou polling com retry e backoff |
| **Valores** | dinâmica | Confirmar a entrega atualiza o status no TMS e lança o frete a pagar no financeiro; os dois precisam mudar juntos | Entre serviços é a mais cara: outbox, saga ou consistência eventual com reconciliação |
| **Identidade** | dinâmica | Dois módulos precisam usar o mesmo `static Map` em memória | Dono único do estado (banco, Redis) exposto por interface; com mais de uma réplica, ela quebra sozinha |

Três propriedades qualificam cada caso:

- **Força:** quão difícil é descobrir e corrigir. Nome é fraca; identidade é forte.
- **Localidade:** quão perto estão os componentes. A mesma conascência é barata dentro de um método e cara entre dois serviços.
- **Grau:** quantos componentes estão envolvidos.

As regras de Page-Jones e Weirich resumem o uso prático: **minimizar a conascência total**, sobretudo a que cruza fronteiras de encapsulamento; **maximizá-la dentro das fronteiras** (o que precisa concordar fica junto); e **converter formas fortes em fracas** (trocar significado por nome com um enum, posição por nome com um builder).

### 3.6 Injetar uma abstração ou uma classe concreta

Este é um dos pontos mais mal entendidos sobre acoplamento, e o caderno dedica uma seção inteira a ele.

**Injeção de dependência, sozinha, não desacopla.** Ela tira o `new` de dentro da classe, o que facilita o teste e a configuração, mas o que a classe sabe sobre a dependência continua igual. Se o `FreteService` recebe um `CorreiosClient` no construtor, ele ainda conhece o nome da classe, os métodos, o `CorreiosRequest`, o `CorreiosResponse` e as exceções dos Correios. Na taxonomia de conascência, ele continua conascente de nome e de tipo com uma API de fora.

**O que muda o acoplamento é quem é dono da abstração.** O princípio da inversão de dependência (o D do SOLID) diz que a regra de alto nível define a interface de que precisa, nos termos do próprio domínio, e a infraestrutura se adapta a ela. A seta de dependência passa a apontar da infraestrutura para o domínio, e é isso que a arquitetura hexagonal chama de **porta e adaptador**.

O laboratório compara quatro formas de o `FreteService` depender da cotação dos Correios:

```java
// 1. new dentro da regra
class FreteService {
    private final CorreiosClient correios =
        new CorreiosClient("https://api.correios...", TOKEN);
    BigDecimal frete(Envio e) {
        CorreiosResponse r = correios.cotar(new CorreiosRequest(
            e.cepOrigem(), e.cepDestino(), e.pesoGramas()));
        return r.getValorFrete().add(taxaSeguro(e));
    }
}

// 2. injeta a classe concreta
class FreteService {
    private final CorreiosClient correios;
    FreteService(CorreiosClient correios) { this.correios = correios; }
    // ... o mesmo corpo, ainda lendo CorreiosResponse
}

// 3. interface espelho (Service/ServiceImpl)
interface CorreiosService { CorreiosResponse cotar(CorreiosRequest req); }
class CorreiosServiceImpl implements CorreiosService { ... }

// 4. porta do domínio + adaptador
interface CotadorDeFrete { Cotacao cotar(Envio envio); }       // pacote do domínio

class FreteService {
    private final CotadorDeFrete cotador;
    BigDecimal frete(Envio e) {
        return cotador.cotar(e).valor().add(taxaSeguro(e));
    }
}

class CorreiosCotador implements CotadorDeFrete {               // pacote de infraestrutura
    public Cotacao cotar(Envio e) {
        CorreiosResponse r = client.cotar(new CorreiosRequest(...));
        return new Cotacao(r.getValorFrete(), r.getPrazoDias());
    }
}
```

E mede o custo de cinco mudanças possíveis em cada forma:

| Mudança | 1. `new` na regra | 2. Concreta injetada | 3. Interface espelho | 4. Porta + adaptador |
|---|---|---|---|---|
| Testar a regra sem rede | Difícil: só com rede ou reflexão | Possível com Mockito, mas montando DTOs dos Correios | Fácil: um fake | Fácil: um fake devolve uma `Cotacao` |
| Os Correios mudam o formato da resposta | Muda o `FreteService` | Muda o `FreteService` | Mudam interface, implementação e `FreteService` | Muda só o `CorreiosCotador`; a regra nem recompila |
| Trocar os Correios por outra transportadora | Reescreve o `FreteService` | Muda o serviço e o construtor | A interface tem nomes e tipos dos Correios; a nova não encaixa | Um adaptador novo e uma troca na configuração |
| Cotar em duas transportadoras e escolher a mais barata | Um `if` por transportadora | Duas classes concretas e um `if` | Duas implementações presas aos tipos dos Correios | A regra recebe `List<CotadorDeFrete>` e escolhe a menor `Cotacao` |
| Nada muda por três anos | Sem custo real; só o teste continua difícil | **A opção mais simples, sem custo** | Um arquivo e uma indireção a mais, sem benefício | Pagou interface e adaptador sem usar |

Três lições saem dessa tabela:

1. **A interface espelho é uma abstração que vaza.** O par `CorreiosService`/`CorreiosServiceImpl` parece desacoplado porque tem uma interface, mas ela repete os tipos dos Correios. Martin Fowler chama isso de *header interface*, em oposição à *role interface*, desenhada a partir do papel que o cliente precisa. Ela tem o custo da indireção e quase nenhum benefício. É o padrão mais comum de abstração sem retorno em projetos Spring.
2. **A porta do domínio vale a pena quando a fronteira é com algo externo e volátil.** Ela fala a língua do domínio (`Envio`, `Cotacao`) e o adaptador absorve o formato de fora.
3. **Concreto é ótimo quando o outro lado é estável.** A última linha mostra que, se nada mudar, a porta foi um custo pequeno, mas um custo. Multiplicado por cem classes, vira complexidade sem retorno.

Nem toda dependência concreta é um problema. Depender de `String`, `BigDecimal`, `LocalDate`, de um value object como `Dinheiro` ou de uma classe do mesmo pacote é saudável: são coisas estáveis ou que mudam junto com você. O critério é a **volatilidade do outro lado** e a **distância até ele** (seção 5.3).

### 3.7 SOLID, Demeter e o Singleton como acoplamento escondido

O capítulo de DDD, TDD, SOLID e Factory apresenta os cinco princípios SOLID como respostas a uma única pergunta: *quando o requisito mudar, quanto código existente eu terei de mexer?* Todas as ideias desse capítulo, do DDD ao Object Calisthenics, são "formas práticas de chegar à alta coesão e ao baixo acoplamento".

Um caso especial, analisado no capítulo sobre o padrão Singleton, mostra como o acoplamento pode se esconder. O problema do Singleton nunca foi a instância única, e sim o **ponto de acesso global**:

- **Estado global:** o singleton funciona como variável global, com efeitos difíceis de rastrear e problemas de ordem de inicialização.
- **Acoplamento oculto:** a assinatura do método não revela o que ele usa por dentro. Miško Hevery chamou isso de *Singletons are Pathological Liars* (2008). Na escala da seção 3.1, é acoplamento comum disfarçado.

A saída é separar as responsabilidades: a instância única vira um **tempo de vida configurado no container de injeção de dependência** e o acesso fica explícito, pelo construtor. No Spring, todo bean é singleton por padrão e chega por injeção; a garantia de instância única continua e a testabilidade volta. O mesmo capítulo alerta para a **dependência cativa** (termo de Mark Seemann): um serviço de vida longa que recebe um de vida curta e o prende para sempre, como um singleton que recebe um contexto de banco por requisição.

### 3.8 Ferramentas para manter as fronteiras

Boas intenções se perdem com o tempo. O caderno indica três tipos de ferramenta:

- **ArchUnit:** testes que proíbem dependências e ciclos.
- **Spring Modulith:** verifica fronteiras de módulos num monólito (é o que o projeto Ariel usa).
- **jdeps, SonarQube, Dependency Matrix do IntelliJ:** visualizam e medem dependências.

```java
@AnalyzeClasses(packages = "com.loja")
class ArquiteturaTest {

    @ArchTest
    static final ArchRule dominioNaoConheceInfra =
        noClasses().that().resideInAPackage("..dominio..")
            .should().dependOnClassesThat()
            .resideInAnyPackage("..infra..", "org.springframework..");

    @ArchTest
    static final ArchRule semCiclos =
        slices().matching("com.loja.(*)..").should().beFreeOfCycles();
}
```

Testes de arquitetura transformam a regra de acoplamento em algo verificável, como qualquer outro teste. *Fundamentos da Arquitetura de Software* chama isso de **fitness function**: qualquer mecanismo que avalie objetivamente uma característica de arquitetura (seção 6.7).

---

## 4. Acoplamento entre serviços

Separar em serviços não elimina acoplamento: só muda o tipo, e alguns ficam piores porque passam a falhar pela rede.

### 4.1 Quantum arquitetural

O conceito central de *Fundamentos* (cap. 7) e de *As partes difíceis* (cap. 2) é o **quantum arquitetural**: um artefato implantável de forma independente, com alta coesão funcional, alto acoplamento estático e acoplamento dinâmico síncrono entre suas partes.

- **Implantável de forma independente** significa incluir tudo de que precisa para funcionar, inclusive o banco. Por isso **um banco compartilhado coloca serviços no mesmo quantum**, mesmo que rodem em processos separados.
- **Alta coesão funcional** significa fazer algo com propósito de negócio, como um contexto delimitado.
- **Acoplamento síncrono** importa porque chamadas síncronas fazem os dois lados precisarem das mesmas características durante a chamada: a disponibilidade e a latência de um passam a ser as do outro. A comunicação assíncrona, por mensagens, separa quanta.

A consequência é decisiva: **partes diferentes do sistema só podem ter características diferentes se forem quanta diferentes.** O exercício de *Fundamentos* no caderno ilustra: num TMS, a cotação de frete precisa aguentar picos de 50× na Black Friday, enquanto o faturamento tem carga estável. Hoje os dois se chamam por REST síncrono e dividem o mesmo banco. O problema central não é o REST ser lento, nem faltar um ADR: os dois formam **um único quantum**, e não dá para dar elasticidade só à cotação enquanto houver acoplamento síncrono e banco compartilhado.

### 4.2 Acoplamento estático e dinâmico

*As partes difíceis* separa duas dimensões:

- **Acoplamento estático:** as dependências de build e operacionais de que um serviço precisa para funcionar (bancos, brokers, bibliotecas, sistema operacional).
- **Acoplamento dinâmico:** como os quanta se comunicam em execução, descrito por **três forças entrelaçadas**:
  - **comunicação**, síncrona ou assíncrona;
  - **consistência**, atômica ou eventual;
  - **coordenação**, orquestrada ou coreografada.

Alterar uma dessas forças muda o equilíbrio das outras. As oito combinações possíveis dão origem às oito sagas da seção 6.6. No projeto Prospero, a comunicação assíncrona por Kafka, a consistência eventual e a saga orquestrada são exatamente uma escolha nesse espaço.

### 4.3 Os tipos de acoplamento de Newman

*Criando Microsserviços* classifica o acoplamento entre serviços do mais aceitável ao mais grave:

| Tipo | O que é | Exemplo |
|---|---|---|
| **De domínio** | Um serviço usa uma funcionalidade de outro | O pedido pede uma cotação ao serviço de frete. Inevitável e aceitável quando mínimo |
| **De passagem** | Um serviço repassa dados que não usa só porque alguém adiante precisa deles | O pedido carrega dados do armazém que só a expedição lê; qualquer mudança de formato atravessa todos |
| **Comum** | Vários serviços usam o mesmo dado compartilhado | Dois serviços lendo e escrevendo a mesma tabela ou o mesmo arquivo |
| **De conteúdo** (pior) | Um serviço altera o estado interno de outro | Um ERP que escreve direto nas tabelas do TMS. Destrói a ocultação de informação |

A correção do acoplamento de conteúdo passa por uma API ou fila com **camada anticorrupção**, que traduz o modelo de fora para o de dentro.

### 4.4 O monólito distribuído

Um conjunto de serviços que precisam ser implantados juntos, compartilham banco e se chamam em cadeia síncrona é um **monólito distribuído**: tem todos os custos dos microsserviços e nenhum dos benefícios. Newman distingue três tipos de monólito: o de processo único (comum e legítimo), o **monólito modular** (uma ótima escolha para muitas empresas) e o monólito distribuído (o pior dos dois mundos).

A tabela do caderno resume os acoplamentos que transformam microsserviços em monólito distribuído:

| Tipo | Sintoma | Como reduzir |
|---|---|---|
| **Temporal** | O pedido só funciona se Pagamento, Estoque e Frete estiverem no ar ao mesmo tempo | Mensageria assíncrona, outbox, saga |
| **Banco compartilhado** | Dois serviços leem e escrevem a mesma tabela; um `ALTER` quebra o outro | Um banco por serviço; dados expostos por API ou eventos |
| **Contrato** | Renomear um campo do JSON quebra consumidores | Versionamento, mudanças aditivas, contract tests, schema registry |
| **Deploy** | "Precisamos subir os quatro serviços juntos" | Compatibilidade para trás, feature flags, *expand and contract* |
| **Domínio** | Regra de desconto espalhada em três serviços | Contextos delimitados; cada regra com um único dono |
| **Biblioteca compartilhada** | Um "commons" com entidades de todos; atualizar exige subir todos | Compartilhar só utilitários técnicos estáveis, nunca modelo de domínio |

### 4.5 Eventos também acoplam

Eventos reduzem o acoplamento quando bem desenhados e o aumentam quando mal desenhados (Khononov, *Aprenda DDD*, cap. 15). Um **evento** descreve um fato passado, que não pode ser rejeitado; um **comando** pede uma ação e pode ser recusado. Quem envia um comando depende de quem o executa; quem publica um evento não depende de ninguém.

Três formas de acoplamento aparecem em sistemas orientados a eventos:

- **Temporal:** um serviço depende de que outro tenha processado algo antes, numa ordem implícita.
- **Funcional:** a mesma lógica é implementada em vários consumidores.
- **De implementação:** os eventos expõem o modelo interno, e qualquer mudança quebra os consumidores. Publicar a entidade JPA inteira como evento é o exemplo clássico; o correto é publicar um contrato.

O capítulo de programação orientada a eventos acrescenta erros comuns: **publicar comandos disfarçados de eventos** (`EnviarEmailBoasVindas` num tópico de eventos, o que acopla o produtor a um consumidor específico), publicar fora da transação (escrita dupla), consumidores que não são idempotentes, contar com ordem global quando o Kafka só garante ordem dentro da partição, e cadeias de eventos que simulam uma chamada síncrona.

Uma decisão recorrente é o **conteúdo do evento**. Só o identificador obriga os consumidores a consultar de volta, o que gera carga e acoplamento. O estado completo gera menos chamadas, mas exige cuidado com dados sensíveis e com o tamanho.

### 4.6 Contratos: do estrito ao flexível

*As partes difíceis* (cap. 13) trata o contrato entre produtor e consumidor como um espectro:

- **Estrito** (JSON Schema, gRPC, XML Schema): garantia de tipo e validação, mas cada mudança quebra consumidores e exige versionamento e prazos de depreciação.
- **Flexível** (pares nome-valor, mapas): evolui com facilidade, mas transfere ao consumidor a responsabilidade de validar o que usa.
- **Guiado pelo consumidor:** cada consumidor declara o que usa e o produtor testa contra essas declarações (Pact). Equilibra os dois.

O **leitor tolerante** (Newman) completa o quadro: o consumidor ignora campos que não conhece. Em Java, é o Jackson configurado para não falhar em propriedades desconhecidas. Um schema registry com regras de compatibilidade, como no ecossistema Kafka, é um contrato estrito com evolução controlada.

### 4.7 Todo reuso acopla

*As partes difíceis* (cap. 8) afirma algo que contraria um instinto comum entre programadores: **em sistemas distribuídos, todo reuso acopla**. A questão é como cada forma acopla:

| Forma de reuso | Vantagem | Custo | Quando usar |
|---|---|---|---|
| **Replicação de código** | Elimina o acoplamento | Dificulta manter consistência | Trechos pequenos e estáveis |
| **Biblioteca compartilhada** | Simples, sem salto de rede | Gestão de versões e depreciação; uma lib grande obriga todos a atualizar juntos | Código estável, com versionamento semântico |
| **Serviço compartilhado** | Muda sem novo deploy dos clientes | Latência, ponto de falha, escala, risco de quebrar todos ao mesmo tempo | Funcionalidade que muda e precisa de um dono |
| **Sidecar / service mesh** | Reuso operacional sem acoplar regras | Mais infraestrutura | Logs, métricas, segurança, resiliência; nunca regra de negócio |

O critério decisivo é a **volatilidade**: código que muda pouco é ótimo para reusar; código volátil custa mais em acoplamento do que economiza. Value objects estáveis como `Dinheiro` e `Periodo` são bons candidatos a biblioteca. Regras de negócio, não.

A história da SOA da era dos barramentos (*Fundamentos*, cap. 17) é a lição em escala: **o reuso máximo gerou acoplamento máximo**. Um serviço corporativo de cliente usado por todos exigia que qualquer mudança considerasse todos os consumidores. Os microsserviços nasceram, em grande parte, como reação, e preferem a duplicação ao acoplamento.

---

## 5. Quando mais coesão e menos acoplamento não é melhor

"Alta coesão, baixo acoplamento" é um bom ponto de partida e um mau objetivo absoluto. Esta é talvez a parte mais importante do capítulo do caderno, porque é onde a teoria encontra o custo real.

### 5.1 A classe Deus: quando ela não é o problema

A **classe Deus** (*God class*), nome popularizado por Arthur Riel em *Object-Oriented Design Heuristics* (1996), é a classe que centraliza o comportamento do sistema e manda nas outras, que viram meros portadores de dados. Lanza e Marinescu, em *Object-Oriented Metrics in Practice* (2006), a detectam por três sinais juntos: muita complexidade, baixa coesão interna e muito acesso direto a dados de outras classes.

Na maior parte das vezes, a recomendação de dividir está certa. Mas **o tamanho, sozinho, não é o defeito**. O defeito é misturar motivos diferentes de mudança no mesmo lugar, num código que muda com frequência. O caderno lista seis casos em que uma classe grande é a escolha razoável:

1. **Código que não muda.** Acoplamento e baixa coesão cobram juros a cada mudança. Uma classe de 3 mil linhas que roda há oito anos sem precisar de alteração não gera custo nenhum, e refatorá-la traz risco sem retorno.
2. **Legado em produção.** No artigo "O mito do legado" (2012), o Akita chama de "histeria do amador" o impulso de reescrever tudo ao herdar um código feio. O código antigo está em produção fazendo trabalho real, e a grande reescrita costuma nunca terminar. O caminho adulto é melhorar o que se toca, com testes de caracterização em volta, e dividir aos poucos, começando pela parte que mais muda.
3. **Um agregado grande, mas coeso.** Um `Pedido` com 40 métodos, todos protegendo as mesmas invariantes (itens, totais, status, descontos), tem LCOM4 = 1. Quebrá-lo em `PedidoItens`, `PedidoTotais` e `PedidoStatus` espalharia uma regra que precisa ser verificada de uma vez e criaria acoplamento entre as partes.
4. **Uma fachada ou um orquestrador fino.** Uma classe que coordena um caso de uso chamando dez colaboradores tem Ce alto e pouca lógica própria. É a função dela. O problema seria a lógica dos colaboradores estar dentro dela.
5. **Protótipos, scripts e código gerado.** Um script de migração que roda uma vez, um protótipo para validar uma ideia ou um mapeamento gerado não precisam de design para durar.
6. **Módulos profundos.** John Ousterhout, em *A Philosophy of Software Design*, defende módulos com muita funcionalidade atrás de uma interface pequena, como a API de arquivos do Unix, com poucas chamadas escondendo um sistema enorme. Ele critica a *classitis*: quebrar tudo em classes pequenas e rasas, cada uma com uma interface do tamanho da implementação.

> **A pergunta que decide não é "a classe é grande?", e sim: ela muda com frequência, e por motivos diferentes?**

### 5.2 Seis excessos

Levados ao extremo, os dois princípios viram problemas:

- **Acoplamento zero é um sistema que não faz nada.** Componentes existem para colaborar. Toda integração é acoplamento; a questão é qual tipo, com que força e a que distância.
- **Desacoplar tem custo.** Cada interface, evento ou serviço acrescenta indireção, arquivos e saltos de navegação e, entre serviços, rede, latência, falha parcial e consistência eventual. Um fluxo inteiramente coreografado é desacoplado e quase impossível de acompanhar.
- **Maximizar coesão em unidades minúsculas empurra o acoplamento para fora.** Se cada classe tem um único método, a coesão de cada uma é perfeita, mas a regra de negócio está espalhada em dez classes que dependem umas das outras. Coesão e acoplamento são os dois lados da mesma fronteira: **mover a fronteira troca um pelo outro**.
- **Reuso também acopla.** Extrair código duplicado cria uma dependência de todos com o lugar comum. Sandi Metz resume em *The Wrong Abstraction*: "duplicação é muito mais barata que a abstração errada". Duas regras de frete parecidas hoje, de produtos diferentes, podem divergir amanhã.
- **Abstração especulativa é dívida.** Interfaces, fábricas e pontos de extensão "para o caso de precisar" são o *speculative generality* de Fowler e violam o YAGNI. Crie a abstração quando a segunda implementação ou o primeiro teste difícil aparecer, não antes.
- **Separar em serviços pela métrica errada.** Quebrar um módulo coeso em microsserviços para "reduzir acoplamento" transforma chamadas de método em chamadas de rede e transações locais em sagas.

O Akita chega ao mesmo lugar no episódio #144, resumido no capítulo de DDD, TDD, SOLID e Factory: não existe design certo fora do contexto do domínio, aplicar CQRS e event sourcing em tudo é *overengineering*, e parar de seguir regras sem saber o porquê é o salto de júnior para pleno. O exemplo dele é bom de lembrar: um `makeBooking` com 10% de overbooking escondido no código vira uma `OverbookingPolicy`, e mudar para 5% fica localizado. **A abstração entrou onde a regra varia, e só ali.**

### 5.3 O equilíbrio de Khononov: força, distância e volatilidade

Vlad Khononov, em *Balancing Coupling in Software Design* (2024), propõe trocar a pergunta "quanto acoplamento?" por **"o acoplamento está equilibrado?"**. Ele avalia cada dependência em três dimensões:

- **Força da integração**, da mais fraca à mais forte:
  - *contrato*: depende só de um contrato publicado e estável (um DTO de API versionado, um evento);
  - *modelo*: compartilha o modelo de domínio (a mesma entidade `Pedido`, com todos os campos);
  - *funcional*: implementa a mesma regra de negócio que o outro, e os dois precisam mudar juntos;
  - *intrusiva*: usa detalhes internos do outro (lê as tabelas dele, chama métodos privados por reflexão).
- **Distância** entre os componentes: mesmo método, mesma classe, mesmo módulo, outro módulo no mesmo deploy, outro serviço do mesmo time, serviço de outro time.
- **Volatilidade:** o quanto aquilo muda.

O cruzamento de força e distância dá quatro quadrantes:

| | **Distância curta** | **Distância longa** |
|---|---|---|
| **Força alta** | **Alta coesão**: o que muda junto está junto. Uma mudança toca um lugar só (o agregado `Pedido`) | **Complexidade global**: uma regra muda em dois lugares distantes, com dois deploys e às vezes dois times. É o monólito distribuído, ou dois serviços lendo a mesma tabela |
| **Força baixa** | **Complexidade local**: o que não tem relação está junto. É a baixa coesão da classe Deus | **Acoplamento frouxo**: cada lado evolui sozinho enquanto o contrato for respeitado |

Os dois quadrantes da diagonal principal são equilibrados; os outros dois são os problemas. E a terceira dimensão modula tudo: **se a volatilidade é baixa, até um desequilíbrio custa pouco**. Dois serviços que leem a mesma tabela de UFs, que não muda há anos, têm força alta a longa distância e quase nenhum custo real. Não vale reorganizar só por isso.

A recomendação para um desequilíbrio volátil é uma de duas: **aproximar** os componentes (juntar no mesmo módulo ou serviço) ou **reduzir a força** (trocar o acesso direto por um contrato).

### 5.4 Como decidir na prática

O caderno fecha a discussão com seis regras:

1. **Olhe o histórico antes do código.** `git log` diz o que muda junto e com que frequência. Arquivos que sempre mudam no mesmo commit, mas estão em módulos diferentes, são força alta com distância longa: aproxime-os. Partes de uma classe que nunca mudam juntas são força baixa com distância curta: separe-as.
2. **Abstraia na fronteira com o que é volátil e de fora:** APIs de terceiros, gateways de pagamento, transportadoras, provedores de LLM. A interface pertence ao domínio e fala a língua dele.
3. **Use classes concretas para o que é estável ou está perto:** tipos da linguagem, value objects, classes do mesmo pacote. O Mockito simula classes concretas quando o teste precisa.
4. **Divida a classe grande pelo motivo de mudança, não pelo número de linhas**, e comece pelo hotspot. Se ela não muda, deixe-a em paz.
5. **Prefira módulos no monólito a serviços** enquanto não houver uma força concreta para separar: escala diferente, time diferente, requisito de disponibilidade diferente.
6. **Escreva a decisão.** Um ADR curto ("mantivemos `ImportadorCnab` como uma classe só porque o layout é fixo pelo banco e não muda há cinco anos") evita que a próxima pessoa refatore por reflexo.

---

## 6. Trade-offs

### 6.1 As leis da arquitetura

*Fundamentos da Arquitetura de Software* abre e fecha com duas leis, que organizam todo o resto:

> **Primeira lei:** tudo em arquitetura é um trade-off. Se alguém acredita ter encontrado algo sem trade-off, apenas ainda não o identificou.
>
> **Segunda lei:** o porquê é mais importante que o como.

A segunda edição acrescenta um corolário: **as decisões vivem num espectro, e não em polos**. O meio-termo, como o monólito modular ou a arquitetura baseada em serviços, costuma ser o certo.

A consequência prática é que a arquitetura depende do contexto, e a mesma decisão pode ser ótima numa empresa e péssima em outra. Numa entrevista, responder "depende" só tem valor quando se explica **do que depende e qual é o trade-off**. *As partes difíceis* resume a postura: em arquitetura não existe a melhor solução, apenas **a menos pior para um contexto**.

Martin Fowler oferece a definição que dá peso a essas leis: arquitetura é o conjunto das decisões importantes, e "importante" quer dizer **difícil de reverter**. Quanto mais cara de desfazer, mais a decisão merece análise de trade-off e registro.

### 6.2 Características de arquitetura: o que está sendo trocado

Os trade-offs são feitos entre **características de arquitetura**, as "-dades": critérios de sucesso que não são funcionalidades. *Fundamentos* (cap. 4) as define por três critérios: especificam algo além do domínio, influenciam a estrutura do design e são críticas para o sucesso. E as organiza em três grupos:

| Grupo | Exemplos |
|---|---|
| **Operacionais** | disponibilidade, continuidade, desempenho, recuperabilidade, confiabilidade, robustez, escalabilidade, elasticidade |
| **Estruturais** | configurabilidade, extensibilidade, instalabilidade, reuso, localização, manutenibilidade, portabilidade, atualizabilidade |
| **Transversais** | acessibilidade, arquivamento, autenticação, autorização, legalidade, privacidade, segurança, suportabilidade, usabilidade |

O ponto central é que **as características competem entre si**. Segurança costuma piorar o desempenho; elasticidade piora o custo e a simplicidade. Tentar suportar todas produz arquiteturas genéricas que não resolvem bem nenhum problema. O objetivo realista é a **arquitetura menos pior**, que escolhe poucas características e aceita as consequências.

Termos vagos precisam ser decompostos. "Agilidade", por exemplo, vira implantabilidade, testabilidade e modularidade. E as preocupações de negócio se traduzem em características: *time to market* pede agilidade, testabilidade e implantabilidade; satisfação do usuário pede desempenho, disponibilidade e tolerância a falhas; restrições de tempo e orçamento pedem simplicidade e viabilidade.

Por fim, as características não valem para o sistema inteiro, e sim **por quantum** (seção 4.1). Num leilão, os lances precisam de elasticidade extrema e o cadastro de leilões não; separá-los em quanta diferentes permite tratar cada um como precisa.

### 6.3 O método de análise de *As partes difíceis*

O último capítulo de *As partes difíceis* extrai o método usado ao longo do livro:

1. **Encontrar as dimensões entrelaçadas:** quais partes estão acopladas, estática e dinamicamente, e quais forças atuam sobre elas.
2. **Analisar como cada opção muda a comunicação, a consistência e a coordenação.**
3. **Avaliar os trade-offs com cenários:** casos de uso concretos, escolhendo apenas os que diferenciam as opções.
4. **Comparar qualitativamente** (melhor ou pior em cada dimensão), porque números falsamente precisos enganam.
5. **Montar listas MECE:** opções mutuamente exclusivas e coletivamente exaustivas.
6. **Comunicar ao negócio na língua dele**, com poucas opções lado a lado e consequências claras: "mais rápido para o cliente, mais caro para operar".

E três alertas: contra o **evangelismo tecnológico**, contra **transpor um trade-off para fora do contexto** em que foi analisado e contra **discutir tecnologias quando o problema está nas causas**. *Fundamentos* acrescenta o antipadrão do **Frozen Caveman**, o arquiteto que decide sempre com base num trauma antigo, mesmo quando o risco não se aplica.

O resultado é o roteiro ideal para uma pergunta de projeto de sistemas: duas ou três opções, cenários concretos, uma tabela qualitativa e a escolha com o trade-off assumido em voz alta.

### 6.4 Separar ou juntar: desintegradores e integradores

A ferramenta mais reutilizável de *As partes difíceis* é o par de forças: o que empurra para separar (**desintegradores**) e o que puxa para manter junto (**integradores**). Ela aparece duas vezes, na granularidade dos serviços (cap. 7) e na separação dos dados (cap. 6):

| | **Desintegradores (separar)** | **Integradores (juntar)** |
|---|---|---|
| **Granularidade de serviços** | escopo que mistura funções diferentes; volatilidade do código; diferenças de escala e vazão; tolerância a falhas (isolar o que falha muito); segurança (restringir acesso a dados sensíveis); extensibilidade | transações de banco entre as partes; workflows com muita comunicação entre elas; muito código compartilhado; dados fortemente relacionados |
| **Dados operacionais** | controle de mudanças no esquema; gerenciamento de conexões; escalabilidade; tolerância a falhas; formação de quanta; escolha do tipo de banco | relacionamentos (chaves estrangeiras, views, triggers, procedures); transações ACID entre tabelas |

A granularidade certa é o equilíbrio entre as duas listas, discutido com o negócio para decidir qual força pesa mais. O exemplo do Prospero no caderno: a volatilidade e a latência justificam separar o *middle office* do *back office*, enquanto **reserva e saldo ficam juntos por exigirem a mesma transação**. *Fundamentos* dá a mesma diretriz para microsserviços: não divida o que precisa ser atômico, e, se uma transação cruza serviços, revise a granularidade antes de recorrer a uma saga.

### 6.5 Catálogo de trade-offs recorrentes

Os capítulos do caderno avaliam as mesmas decisões repetidas vezes. Esta seção reúne as principais.

#### Estilos de arquitetura

Cada estilo melhora algumas características e piora outras. A síntese qualitativa das tabelas de *Fundamentos*:

| Estilo | Ganha em | Perde em | Bom para |
|---|---|---|---|
| **Camadas** | custo, simplicidade | implantabilidade, testabilidade, elasticidade, tolerância a falhas | prazos curtos, apps pequenas, quando ainda não se sabe o estilo |
| **Monólito modular** | simplicidade operacional, transações locais, refatoração barata, desempenho | um único quantum; escala só como um todo; risco de erosão das fronteiras | a maioria dos times; caminho para a distribuição |
| **Pipeline** | custo, simplicidade, modularidade | elasticidade, escalabilidade (quando monolítico) | ETL, telemetria, conciliação |
| **Microkernel** | extensibilidade, simplicidade, custo | escala e tolerância a falhas limitadas pelo núcleo | produto com regras por cliente, plug-ins por transportadora |
| **Baseada em serviços** | agilidade, testabilidade, implantabilidade, tolerância a falhas | elasticidade média; risco do banco compartilhado | destino natural ao quebrar um monólito |
| **Orientada a eventos** | desempenho, escala, elasticidade, extensibilidade | testabilidade, simplicidade | alto volume, reações independentes |
| **Baseada em espaço** | elasticidade, escala e desempenho máximos | simplicidade, testabilidade, custo | picos extremos (ingressos, leilões) |
| **Microsserviços** | escala, elasticidade, evolução, implantabilidade, tolerância a falhas | desempenho, custo | muitos times, domínios com características diferentes |

Duas recomendações de *Fundamentos* sobre a escolha: escolha pelo problema, não pela tendência; e use **comunicação síncrona por padrão e assíncrona quando necessário**, porque a assincronia traz dificuldades de tratamento de erro, ordem e consistência. O capítulo de estilos do caderno conclui: uma equipe de cinco pessoas com um domínio rico ganha mais com um monólito modular hexagonal do que com vinte microsserviços.

#### Síncrono ou assíncrono

| | Síncrono | Assíncrono |
|---|---|---|
| Ganha | simplicidade, resposta imediata, consistência mais fácil | desacoplamento temporal, elasticidade, resiliência |
| Perde | acoplamento no tempo (os dois precisam estar no ar), latências e falhas em cadeia | consistência eventual, rastreamento difícil, idempotência obrigatória, o chamador não sabe na hora se deu certo |

Newman lembra que chamadas pela rede não são chamadas de método: acrescentam latência, serialização, falhas parciais e interfaces mais difíceis de coordenar. E as **oito falácias da computação distribuída** são o custo de partida de qualquer estilo distribuído: a rede é confiável, a latência é zero, a banda é infinita, a rede é segura, a topologia não muda, há um único administrador, o transporte é gratuito e a rede é homogênea.

#### Orquestração ou coreografia

| | Orquestração | Coreografia |
|---|---|---|
| Ganha | fluxo explícito, estado num lugar, compensações e prazos centralizados, visibilidade | baixo acoplamento, responsividade, escala, tolerância a falhas |
| Perde | acoplamento ao orquestrador, possível gargalo, risco de virar um serviço "deus" | estado e tratamento de erro espalhados; difícil saber onde está o processo; ciclos de eventos fáceis de criar |
| Regra | sequência com regras, prazos e compensações; um time dono do processo | reações independentes a um fato (notificar, indexar); vários times participando |

#### As oito sagas

As oito combinações das três forças do acoplamento dinâmico (seção 4.2) produzem oito padrões de saga, cada um com um nome de *As partes difíceis*:

| Saga | Comunicação | Consistência | Coordenação | Perfil |
|---|---|---|---|---|
| **Epic** | síncrona | atômica | orquestrada | imita a transação do monólito; a que todos tentam primeiro; acoplamento alto, escala baixa |
| **Phone Tag** | síncrona | atômica | coreografada | sem orquestrador, cada serviço chama o seguinte; erro difícil de tratar |
| **Fairy Tale** | síncrona | eventual | orquestrada | uma das mais equilibradas |
| **Time Travel** | síncrona | eventual | coreografada | fluxos simples de alto volume |
| **Fantasy Fiction** | assíncrona | atômica | orquestrada | atomicidade com assincronia: complexa e difícil |
| **Horror Story** | assíncrona | atômica | coreografada | a pior combinação: atomicidade sem coordenador e sem sincronia |
| **Parallel** | assíncrona | eventual | orquestrada | escala bem mantendo um orquestrador (a do Prospero) |
| **Anthology** | assíncrona | eventual | coreografada | a mais desacoplada; difícil de coordenar e de tratar erros |

O exercício do caderno mostra a Epic Saga na prática: confirmar uma entrega atualiza o TMS, lança o frete a pagar no financeiro e notifica o ERP do cliente, por um serviço que chama os três por REST e desfaz tudo se um falhar. É a saga mais intuitiva e a de maior acoplamento: se o ERP cair, o TMS fica sem confirmar entregas. A alternativa é aceitar consistência eventual e mandar o ERP por fila, com compensações idempotentes.

#### Acesso a dados de outro serviço

| Padrão | Ganha | Perde |
|---|---|---|
| **Comunicação entre serviços** | simples, consistente | acopla disponibilidade e latência (a disponibilidade composta é o produto das disponibilidades) |
| **Replicação de colunas** | leitura rápida e independente | consistência eventual, propriedade confusa |
| **Cache replicado** | leitura muito rápida | memória, cuidado na inicialização |
| **Domínio de dados compartilhado** | consistência forte | acoplamento estático |

A conta da disponibilidade composta é o argumento mais rápido: três dependências síncronas de 99,9% cada dão, no máximo, 99,7% para quem chama.

#### Propriedade de dados

Quando vários serviços escrevem na mesma tabela (**propriedade conjunta**), *As partes difíceis* oferece quatro técnicas: dividir a tabela por colunas, formar um domínio de dados compartilhado entre poucos serviços, **delegar** a um dono e fazer os outros pedirem a ele, ou consolidar os serviços que disputam a tabela. Cada uma troca autonomia por consistência de um jeito diferente.

#### Tópico ou fila

O exemplo do leilão em *Fundamentos* (cap. 2) é um trade-off em miniatura. Publicar os lances num **tópico** permite que vários consumidores recebam o mesmo evento e torna o sistema extensível, mas tira o controle sobre quem ouve e impõe um contrato único. Publicar em **filas** dá contratos, segurança e monitoramento por consumidor, mas acopla o produtor a cada novo consumidor. Nenhuma opção é melhor em absoluto.

#### Um trade-off do próprio caderno: os perfis da Íris

O projeto Íris (gateway de IA) mostra trade-offs declarados como configuração. Cada tipo de interação tem um perfil que escolhe um ponto diferente no espaço latência × custo × privacidade × resiliência:

| Perfil | Prioriza | Aceita perder |
|---|---|---|
| **suporte** | tempo até o primeiro token (1,5 s), troca de modelo, cache semântico | custo de provedores externos, com dados mascarados |
| **relatorio** | qualidade e saída validada por schema; vira job assíncrono | latência (minutos) |
| **classificacao** | previsibilidade (temperatura zero, 3 s) com degradação por regras | precisão na degradação |
| **revisao** (currículo) | privacidade: só modelos locais | latência: se a GPU está ocupada, vira job em vez de sair da máquina |

O mesmo projeto ilustra o trade-off de isolamento: dar a cada perfil sua cota de slots de GPU (*bulkhead*) protege o suporte de um lote de relatórios, ao custo de slots ociosos quando um perfil está calmo.

### 6.6 Proporcionalidade: nem toda parte merece o mesmo investimento

*Aprenda Domain-Driven Design*, de Khononov, traz a ideia que liga trade-off a priorização: **o esforço de modelagem, a arquitetura e a estratégia de testes devem variar conforme o tipo de subdomínio**. Um padrão simples aplicado onde ele basta não é um defeito, e sim proporcionalidade.

As árvores de decisão do livro:

| Se o subdomínio... | Lógica de negócio | Arquitetura | Testes |
|---|---|---|---|
| lida com dinheiro, exige auditoria ou análises profundas | event sourcing | CQRS | pirâmide |
| tem lógica complexa | modelo de domínio | portas e adaptadores | pirâmide (muitos de unidade) |
| tem estruturas de dados complexas | active record | camadas com camada de serviço | diamante (mais integração) |
| é simples | transaction script | camadas simples | pirâmide invertida (mais ponta a ponta) |

Para um módulo novo de um TMS, o cálculo de frete pediria modelo de domínio, e o cadastro de transportadoras, transaction script. O próprio autor insiste que não é dogma.

O mesmo vale para a integração entre contextos. O cliente pode ser **conformista** (aceita o modelo do fornecedor), construir uma **camada anticorrupção** (traduz e protege o próprio domínio) ou o fornecedor pode oferecer um **serviço de host aberto** (linguagem pública estável). Há ainda os **caminhos separados**: duplicar a funcionalidade porque integrar custaria mais do que duplicar.

### 6.7 Registrar e proteger as decisões

Um trade-off não registrado é rediscutido para sempre. *Fundamentos* (cap. 21) descreve três antipadrões de decisão:

| Antipadrão | O que acontece | Remédio |
|---|---|---|
| **Covering Your Assets** | O arquiteto não decide por medo de errar, e o time fica parado | Decidir no **último momento responsável** e colaborar com o time |
| **Groundhog Day** | A mesma decisão é discutida repetidamente porque ninguém sabe por que foi tomada | Justificar com motivos técnicos **e** de negócio |
| **Email-Driven Architecture** | As decisões se perdem em e-mails e conversas | Um registro central, notificando só quem é afetado |

O instrumento é o **ADR** (*Architecture Decision Record*): título, status (proposto, aceito, substituído), contexto com as forças em jogo, decisão afirmativa com o porquê, consequências boas e ruins, forma de verificar a conformidade e notas. *As partes difíceis* conduz o livro inteiro como uma sequência de ADRs da Sysops Squad.

Exemplo, no formato do livro:

> **ADR-0007: manter reserva e saldo no mesmo serviço**
>
> **Status:** aceito.
>
> **Contexto:** a reserva de saldo para uma ordem e a atualização do saldo precisam ser atômicas; separá-las exigiria uma saga com compensação a cada ordem.
>
> **Decisão:** reserva e saldo ficam no serviço de risco, na mesma transação, com `UPDATE` condicional e constraint `disponivel + reservado = total`.
>
> **Consequências:** (+) nenhuma ordem reserva saldo que não existe; (+) sem saga no caminho quente. (−) o serviço de risco escala como um todo; (−) relatórios de saldo dependem dele.
>
> **Conformidade:** teste de arquitetura proíbe outro módulo de escrever na tabela de saldo.

E o protetor automático é a **fitness function** (*Building Evolutionary Architectures*, de Ford, Parsons e Kua): qualquer mecanismo que avalie objetivamente uma característica. Testes ArchUnit de dependência, proibição de ciclos, uma regra que proíbe `double` para dinheiro no domínio verificada no CI, monitores de latência em produção. A aula do MBA mostra por que o mecânico deve virar script: **um script é determinístico e barra toda violação, sempre; uma instrução em prosa pode ser esquecida**.

---

## 7. Priorização

Coesão, acoplamento e trade-offs dizem **como** avaliar uma mudança. Priorização diz **qual** mudança fazer primeiro. O caderno trata do tema em vários lugares, sempre com o mesmo princípio: **o recurso escasso é a atenção, e priorizar é decidir com critério o que fica para depois, ou para nunca.**

### 7.1 Priorizar características: escolha três

A recomendação mais prática de *Fundamentos* (cap. 5) é **escolher as três características mais importantes**, em vez de ranquear todas, o que gera discussões infinitas. Uma planilha com o domínio, as características candidatas, as implícitas e as três escolhidas organiza o trabalho.

Dois exemplos do caderno:

- Num sistema de negociação como o Prospero: **consistência, latência do matching e auditabilidade**, com a elasticidade em segundo plano.
- Num *middle office* financeiro: **auditabilidade e consistência** pesam mais que a latência.

E um alerta: características não são decisões de design. "Usar Kafka" é uma decisão; "auditabilidade" é a característica que talvez a justifique.

### 7.2 Priorizar investimento: o core primeiro

A classificação de subdomínios de Khononov é, no fundo, uma ferramenta de priorização de investimento:

| Tipo | O que é | Complexidade | Volatilidade | Estratégia |
|---|---|---|---|---|
| **Core** | o que a empresa faz diferente dos concorrentes | alta | alta | construir em casa, com o melhor time e o design mais cuidadoso |
| **Genérico** | complexo, mas resolvido do mesmo jeito por todos | alta | baixa | comprar ou adotar pronto |
| **Suporte** | necessário, sem vantagem competitiva | baixa | baixa | o mais simples possível, ou terceirizar |

Num TMS, cotação e roteirização tendem a ser core, emissão fiscal e autenticação são genéricas, e cadastros de transportadoras e veículos são suporte.

Três consequências para priorização:

- **O core costuma ser justamente a parte mais maltratada** dos sistemas legados. A modernização deve começar por ele.
- **Os tipos mudam com o tempo.** O core vira genérico quando o mercado alcança a empresa e alguém passa a vender a solução pronta; o suporte vira core quando ganha importância. O investimento precisa acompanhar.
- **Errar a classificação custa caro.** No apêndice do livro, um subdomínio core tratado como suporte recebeu uma solução simples demais e virou um problema; outro tratado como core era suporte e recebeu esforço desnecessário.

### 7.3 Priorizar refatoração: hotspots, não tamanho

Adam Tornhill, em *Your Code as a Crime Scene*, propõe priorizar os **hotspots**: arquivos que são, ao mesmo tempo, **complexos e alterados com frequência**, cruzando a complexidade com o histórico do Git.

| | **Muda pouco** | **Muda muito** |
|---|---|---|
| **Complexo** | Fim da fila. A classe grande e parada não cobra juros | **Comece por aqui.** Cada mudança paga o preço da complexidade |
| **Simples** | Deixe em paz | Monitore; pode virar hotspot |

O artigo do Akita sobre o Code Climate (2014) traz a mesma ideia com o nome de *churn*: um arquivo complexo que muda toda semana é um ponto de risco.

A priorização de refatoração tem mais três regras no caderno:

- **Meça antes de mudar.** As "Regras de otimização" traduzidas pelo Akita: não otimize; não otimize ainda; meça antes de otimizar. O exemplo: um desenvolvedor passa uma tarde trocando `stream()` por laços `for` num serviço de cotação para "ganhar desempenho"; o profiler mostra que 92% do tempo está numa consulta sem índice. A tarde rendeu menos de 1%; um `CREATE INDEX` teria rendido dez vezes. A mesma lógica vale para abstrair e para refatorar: concentre o esforço nos poucos pontos que dominam o custo.
- **Registre e priorize a dívida técnica.** Newman recomenda que a dívida seja registrada e priorizada como qualquer item de trabalho, e que as exceções a um princípio sejam documentadas. Se as exceções virarem regra, o princípio deve mudar.
- **Padrão como motor, não como âncora.** No texto de Jason Yip traduzido pelo Akita, um time que define cobertura mínima de 40% porque o módulo mais antigo tem 40% criou uma âncora: nada sobe. Outro time que define que nenhum PR pode baixar a cobertura do arquivo que altera criou um motor: a média sobe sozinha a cada entrega.

### 7.4 Priorizar a decomposição: facilidade × benefício

Ao quebrar um monólito, *Criando Microsserviços* recomenda escolher o que extrair primeiro cruzando **facilidade de extração** com **benefício**. O laboratório do caderno usa um TMS:

| Candidato | Facilidade | Benefício | Por quê |
|---|:-:|:-:|---|
| **Cotação de frete** | 6 | 9 | picos próprios e regra que muda toda semana; fronteira clara |
| **Rastreamento** | 8 | 6 | pouca dependência de outras tabelas; muito tráfego de leitura |
| **Integração com ERP** | 5 | 8 | isola a instabilidade dos ERPs do resto do sistema |
| **Notificações** | 9 | 3 | fácil e quase sem risco: bom primeiro passo para aprender o processo |
| **Faturamento** | 3 | 7 | muito acoplado a pedidos e cargas por transações e joins |
| **Roteirização** | 2 | 6 | algoritmo pesado e acoplado ao modelo de cargas |
| **Cadastro de transportadoras** | 7 | 2 | fácil, mas quase nada muda: o benefício é pequeno |

Comece pelo quadrante de cima à direita (cotação, rastreamento). Notificações é a exceção consciente: benefício baixo, mas ensina o processo de extração com risco mínimo. Faturamento e roteirização ficam para depois, porque exigirão separar dados (joins viram chamadas, chaves estrangeiras somem).

A extração em si segue padrões que mantêm a decisão reversível: **strangler fig** (um proxy desvia, função por função, as chamadas para o serviço novo), **execução paralela** (velho e novo rodam juntos e os resultados são comparados) e **feature toggles**. *As partes difíceis* acrescenta a escolha entre **decomposição baseada em componentes** (com estrutura razoável, refatorar no monólito e só depois extrair) e **tactical forking** (com uma bola de lama, clonar e apagar o que não pertence a cada time). E o caminho recomendado vai do monólito à **arquitetura baseada em serviços** e, só onde necessário, a microsserviços.

### 7.5 Priorizar riscos: impacto × probabilidade

*Fundamentos* (cap. 22) propõe uma matriz simples: **impacto × probabilidade**, cada um de 1 a 3.

| Produto | Nível |
|---|---|
| 1 e 2 | baixo |
| 3 e 4 | médio |
| 6 e 9 | alto |

A avaliação de risco é uma tabela com as características nas linhas e os serviços nas colunas, com setas indicando se cada risco melhora ou piora. **Para os stakeholders, mostram-se apenas os riscos altos.**

O **risk storming** alimenta a tabela em três fases:

1. **Identificação individual:** cada participante avalia sem influência do grupo.
2. **Consenso:** as divergências são discutidas, revelando o que alguns sabem e outros não.
3. **Mitigação:** propõem-se ações com seus custos, e elas são priorizadas.

A ordem importa: a avaliação individual primeiro evita que a opinião de quem fala mais alto contamine o grupo. Uma escala de severidade explícita, como a de CRÍTICO a BAIXO usada no desafio de refatoração do MBA, cumpre o mesmo papel em auditorias de código: ordena o relatório pelo que dói mais.

### 7.6 Priorizar a incerteza: errar cedo

No episódio #130 ("Projetos, testes e estimativas"), o Akita propõe priorizar **o que é mais incerto**, não o que é mais fácil: errar cedo, testar a decisão rápido, entender a falha e corrigir. A ferramenta é a **POC** (prova de conceito): código descartável, num branch separado, de alguns dias a no máximo duas semanas, só para responder uma dúvida técnica.

O exemplo é uma conta de priorização: um projeto tem dez dúvidas técnicas (qual fila usar, se o banco aguenta a carga, se a biblioteca de PDF serve), e escolher errado em cada uma custaria de dois a quatro meses de retrabalho. Dez POCs de duas semanas que descartam sete opções ruins custam cinco meses e economizam bem mais de meio ano.

*Fundamentos* chega ao mesmo lugar por outro caminho: com outros arquitetos, **a demonstração vence a discussão**, e uma prova de conceito resolve o que horas de debate não resolvem. O antídoto do *bikeshedding* (gastar horas no que é fácil de opinar e minutos no que é difícil) é decidir com dados.

Agilidade, na definição do Akita (2014), é exatamente isso: **gestão de risco**. Um time que entrega a cada duas semanas e descobre que o cliente usava o relatório de outro jeito perdeu duas semanas; outro que entrega depois de seis meses perdeu seis meses. Entregar em ciclos curtos limita o tamanho do erro possível.

### 7.7 Priorizar o fluxo: pare de começar, comece a terminar

O capítulo de Scrum e Kanban dá as ferramentas de priorização do dia a dia:

- **No Scrum**, o Product Owner **ordena** o Product Backlog e os Developers dizem quanto cabe na Sprint. O Akita reforça: as histórias devem chegar priorizadas e preparadas ao planejamento, que só confirma a pontuação e a capacidade pela velocidade histórica.
- **No Kanban**, o controle não é o tempo, e sim a quantidade: **limites de WIP** por coluna. A regra que o limite ensina é *pare de começar, comece a terminar*. Quando a coluna "Revisão" está cheia, quem ficou livre ajuda a revisar, em vez de puxar tarefa nova.

A justificativa é a **Lei de Little**:

```
Lead time médio = WIP médio ÷ Throughput médio
```

Com 12 itens em andamento e uma vazão de 4 itens por semana, cada item leva, em média, 3 semanas para sair. Começar mais coisas em paralelo não aumenta a vazão; só aumenta o tempo de cada item. Priorizar, no fluxo, é limitar o que está aberto.

A teoria das restrições, de Goldratt (*A Meta*), completa a ideia: a vazão de um sistema é limitada pelo seu gargalo, e melhorar qualquer outro ponto não muda o resultado. O exemplo do Akita: um quadro com "a fazer", "fazendo" e "feito" em que as tarefas empacam em "aguardando QA" por seis meses mostra o gargalo, mas não houve *kaizen* (melhoria contínua) porque ninguém mudou o processo para resolvê-lo.

Por fim, **estimar não é prever**. Uma estimativa é ordem de grandeza ("dois a quatro dias, talvez cinco"), e fórmulas aplicadas sobre chutes são ilusão de precisão. O bom gerente acompanha a tendência da vazão semanal, **prioriza e corta escopo**.

### 7.8 Priorizar entre métricas que competem

Às vezes a priorização é entre duas métricas que não podem melhorar juntas. O exercício de avaliação de prompts do MBA é um exemplo limpo: um revisor automático de PRs vai bloquear merges no CI, e o time reclama de alertas falsos. A métrica a priorizar é a **precisão** (com um prompt conservador), não a revocação: um bloqueio falso custa a confiança do time na ferramenta, e uma ferramenta em que ninguém confia é desligada. O contexto (bloquear ou só comentar) decide qual erro é mais caro.

O mesmo raciocínio aparece no Laboratório 4 da Íris: escolher o modelo de um perfil pelo feedback dos usuários é priorizar entre explorar (testar modelos menos conhecidos) e aproveitar (mandar tráfego ao melhor conhecido). Estratégias como *Thompson sampling* priorizam a exploração quando há poucos votos e o aproveitamento quando há muitos.

### 7.9 Quando decidir

A última dimensão da priorização é o momento. Três ideias do caderno se combinam:

- **Último momento responsável** (*Fundamentos*): decidir quando adiar mais passaria a custar caro, nem antes (decidindo sem informação) nem depois (travando o time).
- **Decisões difíceis de reverter merecem mais análise** (Fowler): uma escolha de banco ou de estilo de deploy pede ADR e POC; uma escolha de biblioteca interna, não.
- **Prefira decisões reversíveis.** Strangler fig, feature toggles, canary e *expand and contract* transformam decisões de mão única em decisões de mão dupla. Uma decisão reversível pode ser tomada mais cedo e com menos análise.

---

## 8. Roteiro prático

Uma síntese das seções anteriores, na ordem em que as perguntas costumam aparecer.

**Antes de mudar uma classe ou módulo**

1. O que muda junto com isto? Olhe o `git log`.
2. Esta parte muda com frequência? Se não, provavelmente não vale refatorar.
3. Ela muda por motivos diferentes? Se sim, divida pelo motivo (LCOM4 ajuda a ver os grupos).
4. A dependência que estou criando é com algo estável ou volátil? Perto ou longe?
5. Volátil e longe: abstraia com uma porta do domínio. Estável ou perto: use o concreto.

**Antes de separar em serviços**

1. Que característica diferente esta parte precisa (escala, disponibilidade, segurança, ritmo de mudança)?
2. Os desintegradores pesam mais que os integradores? Há transação entre as partes?
3. Separar cria um quantum novo ou só um monólito distribuído (banco compartilhado, chamadas síncronas em cadeia, deploy conjunto)?
4. Um módulo bem isolado no monólito resolveria por enquanto?

**Antes de uma decisão de arquitetura**

1. Quais são as três características mais importantes?
2. Quais são as duas ou três opções reais (MECE)?
3. Que cenários concretos diferenciam as opções?
4. Qual trade-off estou aceitando, em uma frase que o negócio entende?
5. Ela é reversível? Se não, vale uma POC?
6. Registre num ADR e proteja com uma fitness function.

**Ao priorizar trabalho**

1. Refatoração: hotspots (complexidade × frequência de mudança).
2. Investimento: core antes de suporte; genérico se compra.
3. Decomposição: facilidade × benefício, com strangler fig.
4. Riscos: impacto × probabilidade, só os altos para os stakeholders.
5. Incerteza: POCs para as dúvidas mais caras primeiro.
6. Fluxo: limite o WIP, ataque o gargalo, corte escopo.

---

## 9. Exercícios comentados

Os exercícios abaixo vêm dos capítulos do caderno.

**1. Uma classe `RelatorioService` tem LCOM4 = 3 e Ce = 14. Toda mudança de layout do PDF, de regra fiscal ou de envio de e-mail cai nela. Qual a melhor primeira ação?**

- a) Transformar os métodos em `static` para reduzir dependências.
- b) Separar nas três responsabilidades que o LCOM4 apontou, cada uma com suas próprias dependências, e coordená-las por uma classe fina.
- c) Mover tudo para um módulo `commons` para ser reutilizado.

*Resposta: b.* Cada classe nova fica coesa (LCOM4 = 1) e depende só do que usa; a coordenadora conhece interfaces. `static` esconde as dependências sem removê-las, e um `commons` espalha o acoplamento para todos os módulos.

**2. A cotação de frete precisa aguentar picos de 50× na Black Friday; o faturamento tem carga estável. Hoje os dois se chamam por REST síncrono e dividem o mesmo banco. Qual é o problema central?**

- a) O REST é lento; trocar por gRPC resolve.
- b) Os dois formam um único quantum: não dá para dar elasticidade só à cotação enquanto houver acoplamento síncrono e banco compartilhado.
- c) Falta um ADR documentando a integração.

*Resposta: b.* Características valem por quantum. Para a cotação escalar sozinha, o acoplamento precisa virar assíncrono e os dados precisam ser separados.

**3. Confirmar uma entrega precisa atualizar o TMS, lançar o frete a pagar no financeiro e notificar o ERP do cliente. A primeira ideia é um serviço que chama os três por REST e desfaz tudo se um falhar. Qual saga é essa?**

*Resposta:* Epic Saga (síncrona, atômica, orquestrada). É a mais intuitiva, com o maior acoplamento e a pior responsividade e escala: se o ERP cair, o TMS fica sem confirmar entregas. A alternativa é consistência eventual com o ERP por fila e compensações idempotentes, como numa Parallel Saga.

**4. Você assume um sistema de cotação antigo, sem testes, que "todo mundo odeia". O gestor pergunta se é melhor reescrever do zero. O que fazer?**

*Resposta:* entender as regras e o contexto, cobrir o comportamento atual com testes de caracterização, medir onde estão os problemas e substituir as partes aos poucos, publicando com rollback. A reescrita total é o reflexo que "O mito do legado" critica.

**5. A coluna "Revisão" atingiu o limite de WIP e você acabou de terminar uma tarefa. O que fazer?**

*Resposta:* ajudar a revisar os itens em "Revisão". Puxar a próxima tarefa aumenta o WIP e, pela Lei de Little, o lead time de todos os itens; aumentar o limite esconde o gargalo.

**6. Um `@Service` singleton guarda num campo a lista de itens do pedido que está sendo calculado e, sob carga, clientes recebem itens de outros pedidos. O que está errado?**

*Resposta:* um singleton com estado mutável por requisição: a mesma instância atende várias threads. O estado do pedido deve ser variável local ou objeto criado por chamada, e o serviço deve ser sem estado. É acoplamento de identidade (seção 3.5) aparecendo como bug de concorrência.

**7. Dois serviços leem a mesma tabela de unidades federativas, que não muda há anos. Vale separar os dados?**

*Resposta:* provavelmente não. É força alta a longa distância, mas com volatilidade baixa, e o equilíbrio de Khononov diz que, nesse caso, o desequilíbrio custa pouco. Registre a exceção num ADR e siga em frente.

---

## 10. Glossário

| Termo | Definição |
|---|---|
| **Acoplamento aferente (Ca)** | Quantos módulos dependem deste |
| **Acoplamento eferente (Ce)** | De quantos módulos este depende |
| **ADR** | *Architecture Decision Record*: registro de uma decisão com contexto, decisão, consequências e conformidade |
| **Camada anticorrupção** | Tradutor entre o modelo de fora e o modelo do domínio, que protege o segundo |
| **Característica de arquitetura** | Critério de sucesso que não é funcionalidade (disponibilidade, escalabilidade, segurança...) |
| **Classe Deus** | Classe que centraliza o comportamento e manda nas outras; problema quando muda por motivos diferentes |
| **Coesão** | Quanto os elementos de um módulo pertencem juntos |
| **Conascência** | Relação em que mudar um componente exige mudar outro; tem forma, força, localidade e grau |
| **Contexto delimitado** | Fronteira dentro da qual a linguagem do domínio é consistente |
| **Desintegradores / integradores** | Forças que empurram para separar ou puxam para manter junto |
| **Distância da sequência principal** | `D = abs(A + I − 1)`: afastamento do equilíbrio entre abstração e instabilidade |
| **Fitness function** | Verificação objetiva e, de preferência, automática de uma característica de arquitetura |
| **Header interface** | Interface que espelha uma classe; o oposto da *role interface* |
| **Hotspot** | Arquivo complexo e alterado com frequência; prioridade de refatoração |
| **Instabilidade (I)** | `Ce / (Ca + Ce)`; 0 é estável, 1 é instável |
| **LCOM4** | Número de grupos desconectados de métodos e campos; 1 indica classe coesa |
| **Lei de Little** | `lead time = WIP ÷ throughput` |
| **Monólito distribuído** | Serviços que só funcionam e sobem juntos; custos de microsserviços sem os benefícios |
| **Monólito modular** | Um deploy, vários módulos de fronteira rígida por domínio |
| **Quantum arquitetural** | Parte implantável de forma independente, com coesão funcional e acoplamento síncrono interno |
| **Saga** | Sequência de transações locais com compensações, no lugar de uma transação distribuída |
| **Strangler fig** | Substituir um sistema aos poucos, desviando funcionalidades por uma fachada |
| **Subdomínio core / suporte / genérico** | Diferencial competitivo / necessário e simples / complexo e igual para todos |
| **WIP** | *Work in progress*: trabalho em andamento |
| **Zona da dor / da inutilidade** | Módulos concretos e muito usados / abstratos e pouco usados |

---

## 11. Referências

### Livros

- **Constantine, L.; Yourdon, E.** *Structured Design.* Prentice Hall, 1979. Origem de coesão, acoplamento e das escalas de tipos.
- **Ford, N.; Richards, M.; Sadalage, P.; Dehghani, Z.** *Software Architecture: The Hard Parts* (*Arquitetura de Software: as partes difíceis*). O'Reilly, 2021. Quantum, acoplamento estático e dinâmico, desintegradores e integradores, reuso, propriedade de dados, sagas, contratos, método de análise de trade-off.
- **Richards, M.; Ford, N.** *Fundamentals of Software Architecture* (*Fundamentos da Arquitetura de Software*). 2ª ed. O'Reilly, 2025. Leis da arquitetura, modularidade e métricas, conascência, características, quantum, estilos, ADRs, riscos.
- **Ford, N.; Parsons, R.; Kua, P.** *Building Evolutionary Architectures.* O'Reilly, 2017 (2ª ed. 2022). Fitness functions.
- **Newman, S.** *Building Microservices* (*Criando Microsserviços*). 2ª ed. O'Reilly, 2021. Ocultação de informação, tipos de acoplamento, monólito distribuído, extração, comunicação, sagas.
- **Khononov, V.** *Learning Domain-Driven Design* (*Aprenda Domain-Driven Design*). O'Reilly, 2021. Subdomínios, contextos, árvores de decisão, eventos que acoplam.
- **Khononov, V.** *Balancing Coupling in Software Design.* Addison-Wesley, 2024. Força, distância e volatilidade.
- **Martin, R. C.** *Agile Software Development: Principles, Patterns, and Practices* (2002) e *Clean Architecture* (2017). SOLID, Ca, Ce, instabilidade, abstração e sequência principal.
- **Page-Jones, M.** *What Every Programmer Should Know About Object-Oriented Design.* Dorset House, 1995. Conascência.
- **Ousterhout, J.** *A Philosophy of Software Design.* Yaknyam Press, 2018. Módulos profundos e *classitis*.
- **Fowler, M.** *Refactoring.* 2ª ed. Addison-Wesley, 2018. Large Class, Divergent Change, Shotgun Surgery, Speculative Generality.
- **Riel, A.** *Object-Oriented Design Heuristics.* Addison-Wesley, 1996. A classe Deus.
- **Lanza, M.; Marinescu, R.** *Object-Oriented Metrics in Practice.* Springer, 2006. Detecção da classe Deus.
- **Tornhill, A.** *Your Code as a Crime Scene.* Pragmatic Bookshelf, 2015 (2ª ed. 2024). Hotspots a partir do histórico de versões.
- **Bass, L.; Clements, P.; Kazman, R.** *Software Architecture in Practice.* Addison-Wesley. Atributos de qualidade e ATAM.
- **Goldratt, E.** *A Meta.* 1984. Teoria das restrições.
- **Seemann, M.; van Deursen, S.** *Dependency Injection Principles, Practices, and Patterns.* Manning, 2019. Dependência cativa.

### Artigos

- **Parnas, D.** *On the Criteria To Be Used in Decomposing Systems into Modules.* Communications of the ACM, 1972.
- **Metz, S.** *The Wrong Abstraction.* 2016.
- **Fowler, M.** *Reducing Coupling* e *RoleInterface* (martinfowler.com).
- **Hevery, M.** *Singletons are Pathological Liars.* 2008.
- **Akita, F.** (akitaonrails.com): "Regras de otimização" (2008), "O mito do legado" (2012), "Padrões: excelência ou mediocridade" (2013), "Processos e metodologias não vão te ajudar" (2013), "Desmistificando o método Kanban" (2013), "Agile: a verdade por trás do método" (2014), "Qualidade de código medida a cada push" (2014), episódios #130 ("Projetos, testes e estimativas") e #144.
- **Scrum Guide** e **The Kanban Guide**.

### Capítulos do *Caderno de Ciência da Computação*

- Coesão e acoplamento (com os laboratórios de raio de explosão, LCOM4, abstração e equilíbrio de Khononov)
- Estilos de arquitetura
- DDD, TDD, SOLID e Factory
- Singleton: o padrão mais usado errado
- Programação orientada a eventos
- Consistência e resiliência
- Scrum e Kanban
- Processos e agilidade (artigos do Akita)
- Código, legado e qualidade (artigos do Akita)
- Resenhas: *Fundamentos da Arquitetura de Software*, *Arquitetura de Software: as partes difíceis*, *Criando Microsserviços*, *Aprenda Domain-Driven Design*
- MBA: Skills, plugins e revisão de arquitetura com agentes; Avaliação de prompts
- Projetos: Prospero, Ariel e Íris
