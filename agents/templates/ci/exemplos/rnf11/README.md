# Ensaio visual RNF11 no consumidor de exemplo

Na raiz do Puck, em Linux com Python 3, Node.js e as bibliotecas do Chromium, prepare o Playwright em uma pasta temporária e rode o ensaio. O último argumento deve apontar para uma pasta que ainda não existe.

```sh
ferramentas_rnf11=$(mktemp -d)
npm install --prefix "$ferramentas_rnf11" playwright@1.61.1
"$ferramentas_rnf11/node_modules/.bin/playwright" install chromium
NODE_PATH="$ferramentas_rnf11/node_modules" node agents/templates/ci/exemplos/rnf11/ensaiar.cjs ./capturas-rnf11
```

O roteiro instala `--com-design` num consumidor temporário, roda o verificador de tokens e contraste instalado e abre a demonstração no Chromium, em modo offline. Gera 20 capturas de página inteira, com os cinco temas nos modos claro e escuro e nas larguras de 360 e 1280 px.

Em cada cenário, verifica o modo aplicado, a ausência de rolagem horizontal na página, o contorno do primeiro foco via Tab, os 44 px do botão primário e o efeito de movimento reduzido no título, no botão e na rolagem. A pasta de saída preserva as capturas que chegaram a ser geradas se o ensaio falhar. O consumidor temporário é removido ao sair.

As verificações usam uma única página de demonstração e um navegador. A evidência de promoção deve cobrir as páginas principais do consumidor escolhido, com inspeção das capturas daquele candidato.
