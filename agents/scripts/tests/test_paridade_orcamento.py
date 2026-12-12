"""M2 da v1.16.0: a regra canônica de sessão longa cita o hook instalado e os mesmos limites dele."""

import importlib.util
from pathlib import Path
import re
import unittest

RAIZ = Path(__file__).resolve().parents[3]
RULES = RAIZ / "agents/rules.md"
HOOK = RAIZ / "agents/hooks/guarda-orcamento-sessao.py"


def carregar_hook():
    spec = importlib.util.spec_from_file_location("guarda_orcamento_sessao_paridade", HOOK)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def secao_economia():
    texto = RULES.read_text(encoding="utf-8")
    inicio = texto.index("## Economia de contexto")
    fim = texto.index("\n## ", inicio + 1)
    return texto[inicio:fim]


def em_mil(valor):
    return f"{valor // 1000}k"


class ParidadeOrcamentoTest(unittest.TestCase):
    def test_regra_cita_o_hook_instalado_e_nao_o_antigo(self):
        secao = secao_economia()
        self.assertIn("guarda-orcamento-sessao.py", secao)
        self.assertNotIn("alerta-sessao-longa", secao)

    def test_limites_da_regra_batem_com_o_hook(self):
        hook = carregar_hook()
        linha = next(l for l in secao_economia().splitlines() if l.startswith("- **Sessão longa:**"))
        citados = set(re.findall(r"≥ ?(\d+)k|> ?(\d+)k|acima de (\d+)k|a partir de (\d+)k", linha, re.I))
        numeros = {int(n) for grupo in citados for n in grupo if n}
        self.assertEqual(numeros, {hook.AVISO // 1000, hook.TETO // 1000},
                         f"limites citados {sorted(numeros)} != hook {em_mil(hook.AVISO)}/{em_mil(hook.TETO)}")


    def test_oraculo_nao_cita_faixa_antiga(self):
        texto = (RAIZ / "agents/agentes/oraculo.md").read_text(encoding="utf-8")
        self.assertNotIn("150k", texto)
        self.assertNotIn("alerta-sessao-longa", texto)


if __name__ == "__main__":
    unittest.main()
