"""Listagem de branches órfãs (INC-02, higiene de branches): só lista, nunca apaga."""

import datetime
import importlib.util
import json
from pathlib import Path
import subprocess
import unittest
from unittest import mock

RAIZ = Path(__file__).resolve().parents[3]
SCRIPT = RAIZ / "manutencao/listar-branches-orfas.py"
HOJE = datetime.datetime(2026, 12, 12, tzinfo=datetime.timezone.utc)
SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40
SHA_D = "d" * 40
SHA_E = "e" * 40


def carregar():
    spec = importlib.util.spec_from_file_location("listar_branches_orfas", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def branch(nome, sha, dias_atras, protegida=False):
    return {
        "nome": nome, "sha": sha, "protegida": protegida,
        "data": (HOJE - datetime.timedelta(days=dias_atras)).isoformat(),
    }


class ClassificarTest(unittest.TestCase):
    def setUp(self):
        self.m = carregar()

    def classificar(self, branches, abertos=(), mescladas=(), tags=(), dias=30):
        return self.m.classificar(branches, set(abertos), set(mescladas), set(tags), HOJE, dias)

    def test_orfa_e_mesclada_antiga_sem_pr_aberto(self):
        r = self.classificar([branch("feat/a", SHA_A, 40)], mescladas={"feat/a"})
        self.assertEqual([b["nome"] for b in r["orfas"]], ["feat/a"])

    def test_borda_exata_de_dias_e_zero(self):
        r30 = self.classificar([branch("feat/30", SHA_A, 30), branch("feat/29", SHA_B, 29)],
                               mescladas={"feat/30", "feat/29"}, dias=30)
        self.assertEqual([b["nome"] for b in r30["orfas"]], ["feat/30"])
        r0 = self.classificar([branch("feat/0", SHA_A, 0)], mescladas={"feat/0"}, dias=0)
        self.assertEqual([b["nome"] for b in r0["orfas"]], ["feat/0"])

    def test_preserva_protegidas_master_flag_pr_aberto_tag_recente_e_nao_mesclada(self):
        branches = [
            branch("main", SHA_A, 400), branch("master", SHA_A, 400), branch("dev", SHA_A, 400),
            branch("release/prod", SHA_A, 400, protegida=True),
            branch("feat/pr", SHA_B, 90), branch("feat/tag", SHA_C, 90),
            branch("feat/nova", SHA_D, 5), branch("feat/viva", SHA_E, 90),
        ]
        r = self.classificar(branches, abertos={"feat/pr"}, tags={SHA_C},
                             mescladas={"main", "master", "dev", "release/prod", "feat/pr", "feat/tag", "feat/nova"})
        self.assertEqual(r["orfas"], [])
        motivos = {b["nome"]: b["motivo"] for b in r["preservadas"]}
        self.assertEqual(motivos, {
            "main": "protegida", "master": "protegida", "dev": "protegida", "release/prod": "protegida",
            "feat/pr": "pr_aberto", "feat/tag": "aponta_para_tag",
            "feat/nova": "recente", "feat/viva": "nao_mesclada",
        })

    def test_pr_mesclado_por_squash_exige_mesmo_repo_base_protegida_e_sha(self):
        m = self.m
        respostas = {
            "branches": [
                {"nome": "dev", "sha": SHA_A, "protegida": False},
                {"nome": "feat/squash", "sha": SHA_B, "protegida": False},
                {"nome": "feat/recriada", "sha": SHA_C, "protegida": False},
                {"nome": "feat/fork", "sha": SHA_D, "protegida": False},
                {"nome": "feat/base-temp", "sha": SHA_E, "protegida": False},
            ],
            "abertos": [],
            "fechados": [
                {"ref": "feat/squash", "sha": SHA_B, "repo": "Dono/Repo", "base": "dev", "mesclado": True},
                {"ref": "feat/recriada", "sha": "9" * 40, "repo": "dono/repo", "base": "dev", "mesclado": True},
                {"ref": "feat/fork", "sha": SHA_D, "repo": "outro/repo", "base": "dev", "mesclado": True},
                {"ref": "feat/base-temp", "sha": SHA_E, "repo": "dono/repo", "base": "feat/outra", "mesclado": True},
            ],
            "tags": [],
        }

        def falso_gh(args):
            alvo = args[0]
            if "/branches?" in alvo:
                return respostas["branches"]
            if "state=open" in alvo:
                return respostas["abertos"]
            if "state=closed" in alvo:
                return respostas["fechados"]
            if "/tags?" in alvo:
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

    def test_nome_atipico_url_encoded_404_sem_ancestral_e_pula_tag_e_sha_invalido(self):
        m = self.m
        comparacoes = []

        def falso_gh(args):
            alvo = args[0]
            if "/branches?" in alvo:
                return [
                    {"nome": "main", "sha": SHA_A, "protegida": False},
                    {"nome": "feat/fix#1?x=1%20a", "sha": SHA_B, "protegida": False},
                    {"nome": "gh-pages", "sha": SHA_C, "protegida": False},
                    {"nome": "feat/tag", "sha": SHA_D, "protegida": False},
                    {"nome": "feat/sha-ruim", "sha": "../bad", "protegida": False},
                    {"nome": "feat/../escape", "sha": SHA_E, "protegida": False},
                ]
            if "state=open" in alvo or "state=closed" in alvo:
                return []
            if "/tags?" in alvo:
                return [{"sha": SHA_D}]
            if "/compare/" in alvo:
                comparacoes.append(alvo)
                if "gh-pages" in alvo:
                    raise m.FalhaGitHub("HTTP 404: Not Found", not_found=True)
                return [{"status": "behind"}]
            if "/commits/" in alvo:
                return [{"data": "2026-10-01T00:00:00Z"}]
            raise AssertionError(alvo)

        with mock.patch.object(m, "gh", side_effect=falso_gh):
            branches, abertos, mescladas, tags = m.coletar("dono/repo")
        # Apenas main existe; dev/master não geram chamada 404. Nome atípico vai codificado; tag/sha inválido/.. pulam.
        self.assertIn("repos/dono/repo/compare/main...feat/fix%231%3Fx%3D1%2520a", comparacoes)
        self.assertFalse(any("dev..." in c for c in comparacoes))
        self.assertFalse(any("feat/tag" in c for c in comparacoes))
        self.assertFalse(any("escape" in c for c in comparacoes))
        self.assertEqual(mescladas, {"feat/fix#1?x=1%20a"})

    def test_data_ausente_ou_naive_nao_conta_como_antiga(self):
        r = self.classificar([
            {"nome": "feat/x", "sha": SHA_A, "data": None},
            {"nome": "feat/naive", "sha": SHA_B, "data": "2026-01-01T00:00:00"},
        ], mescladas={"feat/x", "feat/naive"})
        self.assertEqual(r["orfas"], [])
        self.assertEqual({p["nome"]: p["motivo"] for p in r["preservadas"]},
                         {"feat/x": "data_desconhecida", "feat/naive": "data_desconhecida"})


class CliTest(unittest.TestCase):
    def setUp(self):
        self.m = carregar()

    def coletar(self):
        return ([branch("feat/a", SHA_A, 40), branch("feat/b", SHA_B, 40)], {"feat/b"}, {"feat/a", "feat/b"}, set())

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

    def test_saida_textual_sanitiza_ansi_e_controle(self):
        suja = branch("feat/\x1b[31mok\x1b[0m\u202e", SHA_A, 45)
        with mock.patch.object(self.m, "coletar", return_value=([suja], set(), {suja["nome"]}, set())), \
                mock.patch.object(self.m, "agora", return_value=HOJE), \
                mock.patch("sys.stdout.write") as escrever:
            codigo = self.m.main(["--repo", "dono/repo"])
        self.assertEqual(codigo, 0)
        texto = "".join(c.args[0] for c in escrever.call_args_list)
        self.assertIn("feat/ok", texto)
        self.assertNotIn("\x1b", texto)
        self.assertNotIn("\u202e", texto)

    def test_falha_api_ou_timeout_sai_com_codigo_1(self):
        for erro in (self.m.FalhaGitHub("erro\x1b[31m"), subprocess.TimeoutExpired(["gh"], 120)):
            with self.subTest(erro=type(erro).__name__), \
                    mock.patch.object(self.m, "coletar", side_effect=erro), \
                    mock.patch("sys.stderr.write") as err_out:
                self.assertEqual(self.m.main(["--repo", "dono/repo"]), 1)
                msg = "".join(c.args[0] for c in err_out.call_args_list)
                self.assertNotIn("\x1b", msg)

    def test_script_nao_contem_metodo_de_remocao(self):
        texto = SCRIPT.read_text(encoding="utf-8")
        for proibido in ("DELETE", "-X", "--method", "git push", "git branch -d", "git branch -D"):
            self.assertNotIn(proibido, texto)

    def test_repo_invalido_traversal_e_dias_negativo_sao_erro_de_uso(self):
        for argv in (["--repo", "sem-barra"], ["--repo", "../.."], ["--repo", "dono/.."],
                     ["--repo", "./repo"], ["--repo", "dono/repo", "--dias", "-1"]):
            with self.subTest(argv=argv), self.assertRaises(SystemExit) as erro:
                self.m.main(argv)
            self.assertEqual(erro.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
