"""Listagem de branches órfãs (INC-02, higiene de branches): só lista, nunca apaga."""

import datetime
import importlib.util
import json
from pathlib import Path
import unittest
from unittest import mock

RAIZ = Path(__file__).resolve().parents[3]
SCRIPT = RAIZ / "manutencao/listar-branches-orfas.py"
HOJE = datetime.datetime(2026, 12, 12, tzinfo=datetime.timezone.utc)


def carregar():
    spec = importlib.util.spec_from_file_location("listar_branches_orfas", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def branch(nome, sha, dias_atras):
    return {"nome": nome, "sha": sha, "data": (HOJE - datetime.timedelta(days=dias_atras)).isoformat()}


class ClassificarTest(unittest.TestCase):
    def setUp(self):
        self.m = carregar()

    def classificar(self, branches, abertos=(), mescladas=(), tags=(), dias=30):
        return self.m.classificar(branches, set(abertos), set(mescladas), set(tags), HOJE, dias)

    def test_orfa_e_mesclada_antiga_sem_pr_aberto(self):
        r = self.classificar([branch("feat/a", "1", 40)], mescladas={"feat/a"})
        self.assertEqual([b["nome"] for b in r["orfas"]], ["feat/a"])

    def test_preserva_protegidas_pr_aberto_tag_recente_e_nao_mesclada(self):
        branches = [branch("main", "m", 400), branch("dev", "d", 400), branch("feat/pr", "2", 90),
                    branch("feat/tag", "3", 90), branch("feat/nova", "4", 5), branch("feat/viva", "5", 90)]
        r = self.classificar(branches, abertos={"feat/pr"}, tags={"3"},
                             mescladas={"main", "dev", "feat/pr", "feat/tag", "feat/nova"})
        self.assertEqual(r["orfas"], [])
        motivos = {b["nome"]: b["motivo"] for b in r["preservadas"]}
        self.assertEqual(motivos, {"main": "protegida", "dev": "protegida", "feat/pr": "pr_aberto",
                                   "feat/tag": "aponta_para_tag", "feat/nova": "recente",
                                   "feat/viva": "nao_mesclada"})

    def test_pr_mesclado_por_squash_conta_como_mesclada(self):
        m = self.m
        respostas = {
            "branches": [{"nome": "feat/squash", "sha": "9"}],
            "abertos": [], "fechados": [{"ref": "feat/squash", "mesclado": True},
                                        {"ref": "feat/fechado", "mesclado": False}],
            "tags": [],
        }

        def falso_gh(args):
            alvo = args[0]
            if alvo.endswith("/branches"):
                return respostas["branches"]
            if "state=open" in alvo:
                return respostas["abertos"]
            if "state=closed" in alvo:
                return respostas["fechados"]
            if alvo.endswith("/tags"):
                return respostas["tags"]
            if "/compare/" in alvo:
                return [{"status": "diverged"}]
            if "/commits/" in alvo:
                return [{"data": "2026-10-01T00:00:00Z"}]
            raise AssertionError(alvo)

        with mock.patch.object(m, "gh", side_effect=falso_gh):
            branches, abertos, mescladas, tags = m.coletar("dono/repo")
        self.assertEqual(mescladas, {"feat/squash"})
        r = m.classificar(branches, abertos, mescladas, tags, HOJE, 30)
        self.assertEqual([b["nome"] for b in r["orfas"]], ["feat/squash"])

    def test_data_ausente_nao_conta_como_antiga(self):
        r = self.classificar([{"nome": "feat/x", "sha": "1", "data": None}], mescladas={"feat/x"})
        self.assertEqual(r["orfas"], [])
        self.assertEqual(r["preservadas"][0]["motivo"], "data_desconhecida")


class CliTest(unittest.TestCase):
    def setUp(self):
        self.m = carregar()

    def coletar(self):
        return ([branch("feat/a", "1", 40), branch("feat/b", "2", 40)], {"feat/b"}, {"feat/a", "feat/b"}, set())

    def test_saida_json_e_nenhum_comando_de_remocao(self):
        chamadas = []

        def falso_gh(args):
            chamadas.append(args)
            raise AssertionError("não deveria chamar gh com coleta simulada")

        with mock.patch.object(self.m, "coletar", return_value=self.coletar()), \
                mock.patch.object(self.m, "gh", side_effect=falso_gh), \
                mock.patch.object(self.m, "agora", return_value=HOJE), \
                mock.patch("sys.stdout.write") as escrever:
            codigo = self.m.main(["--repo", "dono/repo", "--json"])
        self.assertEqual(codigo, 0)
        saida = json.loads("".join(c.args[0] for c in escrever.call_args_list))
        self.assertEqual([b["nome"] for b in saida["orfas"]], ["feat/a"])
        self.assertEqual(chamadas, [])

    def test_script_nao_contem_metodo_de_remocao(self):
        texto = SCRIPT.read_text(encoding="utf-8")
        for proibido in ("DELETE", "-X", "--method", "git push", "git branch -d", "git branch -D"):
            self.assertNotIn(proibido, texto)

    def test_repo_invalido_e_erro_de_uso(self):
        with self.assertRaises(SystemExit) as erro:
            self.m.main(["--repo", "sem-barra"])
        self.assertEqual(erro.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
