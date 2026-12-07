// Ensaio local do design instalado pelo Puck. Requer Playwright e Chromium.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { mkdirSync, mkdtempSync, rmSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join, resolve } = require('node:path');
const { pathToFileURL } = require('node:url');

const agentes = resolve(__dirname, '../../../..');
const larguras = [360, 1280];
const modos = ['claro', 'escuro'];

function prepararConsumidor(raiz) {
  const aplicador = join(agentes, 'scripts', 'aplicar-template-projeto.py');
  const verificador = join(raiz, 'design', 'verificar-visual.py');
  execFileSync('python3', ['-IB', aplicador, raiz, '--com-design'], { stdio: 'inherit' });
  execFileSync('python3', ['-IB', verificador, '--raiz', raiz], { stdio: 'inherit' });
  return pathToFileURL(join(raiz, 'design', 'exemplo', 'index.html'));
}

async function conferirPagina(page, largura, tema, modo, url, pasta) {
  const cenario = `${largura}px-tema-${tema}-${modo}`;
  url.search = new URLSearchParams({ tema, modo }).toString();
  const erros = [];
  const registrarErro = (erro) => erros.push(erro.message);
  page.on('pageerror', registrarErro);
  try {
    await page.goto(url.href);
    await page.keyboard.press('Tab');

    const medidas = await page.evaluate(() => {
      const html = document.documentElement;
      const link = document.querySelector('.pular-link');
      const contorno = getComputedStyle(link);
      const botao = document.querySelector('#inicio button.btn');
      const alvo = botao.getBoundingClientRect();
      return {
        tema: html.dataset.tema,
        modo: html.dataset.modo,
        esquema: getComputedStyle(html).colorScheme,
        largura: html.clientWidth,
        larguraTotal: html.scrollWidth,
        foco: document.activeElement === link && link.matches(':focus-visible'),
        contorno: contorno.outlineStyle === 'solid' && parseFloat(contorno.outlineWidth) > 0,
        alvo: Math.min(alvo.width, alvo.height),
        duracoes: [
          getComputedStyle(document.querySelector('h1')).animationDuration,
          getComputedStyle(botao).transitionDuration,
        ].flatMap((lista) => lista.split(',').map((duracao) => parseFloat(duracao))),
        rolagem: getComputedStyle(html).scrollBehavior,
      };
    });

    assert.deepEqual([medidas.tema, medidas.modo], [String(tema), modo], cenario);
    assert.equal(medidas.esquema, modo === 'claro' ? 'light' : 'dark', cenario);
    assert.equal(medidas.largura, largura, cenario);
    assert.equal(medidas.larguraTotal, largura, `${cenario}: rolagem horizontal`);
    assert.ok(medidas.foco && medidas.contorno, `${cenario}: foco do link de pular`);
    assert.ok(medidas.alvo >= 44, `${cenario}: alvo primário menor que 44 px`);
    assert.ok(medidas.duracoes.every((duracao) => duracao <= 0.001), `${cenario}: movimento reduzido`);
    assert.equal(medidas.rolagem, 'auto', `${cenario}: rolagem com movimento reduzido`);
    assert.deepEqual(erros, [], `${cenario}: erro de JavaScript`);

    // A preferência encurta a animação, mas ainda há atrasos na entrada do herói.
    await page.waitForFunction(() => {
      const entradas = document.querySelectorAll('#inicio .anim-entrar');
      return [...entradas].every((entrada) => getComputedStyle(entrada).opacity === '1');
    }, undefined, { timeout: 10000 });
    await page.screenshot({ path: join(pasta, `${cenario}.png`), fullPage: true });
    console.log(`Passou: ${cenario}`);
  } finally {
    page.off('pageerror', registrarErro);
  }
}

async function executar(pasta) {
  const consumidor = mkdtempSync(join(tmpdir(), 'puck-rnf11-'));
  try {
    const { chromium } = require('playwright');
    const url = prepararConsumidor(consumidor);
    const navegador = await chromium.launch();
    try {
      console.log(`Chromium ${navegador.version()}`);
      for (const largura of larguras) {
        const page = await navegador.newPage({
          viewport: { width: largura, height: 800 },
          reducedMotion: 'reduce',
          offline: true,
        });
        page.setDefaultTimeout(10000);
        for (let tema = 1; tema <= 5; tema += 1) {
          for (const modo of modos) {
            await conferirPagina(page, largura, tema, modo, url, pasta);
          }
        }
        await page.close();
      }
    } finally {
      await navegador.close();
    }
  } finally {
    rmSync(consumidor, { recursive: true, force: true });
  }
}

function main(argumentos) {
  if (argumentos.length !== 1 || !argumentos[0].trim()) {
    console.error('Uso: node ensaiar.cjs DIRETORIO_NOVO');
    process.exitCode = 2;
    return;
  }
  const pasta = resolve(argumentos[0]);
  try {
    mkdirSync(pasta);
  } catch (erro) {
    console.error(erro.code === 'EEXIST' ? 'A pasta de capturas já existe.' : erro.message);
    process.exitCode = 2;
    return;
  }
  executar(pasta).catch((erro) => {
    console.error(erro);
    process.exitCode = 1;
  });
}

main(process.argv.slice(2));
