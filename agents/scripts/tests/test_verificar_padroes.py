"""Verificador do contrato de back-end: cada regra mecânica passa no exemplo certo e pega a violação plantada."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "agents/templates/ci/padroes/verificar-padroes.py"
CONTRATO = ROOT / "agents/templates/docs/padrao-backend.md"
J = "src/main/java/app/pedido"
REST = """package app.pedido.rest;
import app.pedido.dominio.Situacao;
@RestController
@RequestMapping("/api/v1/pedidos")
class PedidoREST {
    @GetMapping
    PaginaDTO<PedidoDTO> listar() { return null; }
    @GetMapping("/{id}")
    PedidoDTO consultar(@PathVariable long id) { return null; }
}
"""
BASE = {
    f"{J}/rest/PedidoREST.java": REST,
    f"{J}/dao/IPedidoDAO.java": "package app;\npublic interface IPedidoDAO {}\n",
    f"{J}/dao/PedidoDAO.java": "package app;\nclass PedidoDAO implements IPedidoDAO {}\n",
    f"{J}/dominio/Situacao.java": "package app;\npublic enum Situacao { NOVO }\n",
    f"{J}/dominio/Pedido.java": "package app;\npublic record Pedido(long id) {}\n",
    "db/V1__a.sql": "create table cliente (\n id bigint primary key\n);\n"
                    "create table pedido (\n id bigint primary key,\n cliente_id bigint not null references cliente(id)\n);\n"
                    "create index on pedido (cliente_id);\n",
    "docs/api/openapi.json": json.dumps({"paths": {"/api/v1/pedidos": {"get": {}}, "/api/v1/pedidos/{pedido}": {"get": {}}}}),
}
CONFIG = {"versao": 1, "java": ["src/main/java"], "migracoes": ["db"], "openapi": ["docs/api/openapi.json"]}


class VerificarPadroesTest(unittest.TestCase):
    def rodar(self, mudancas=None, config=None, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            arquivos = {**BASE, **(mudancas or {})}
            if config is not False:
                arquivos["docs/arquitetura/padroes.json"] = json.dumps({**CONFIG, **(config or {})})
            for rel, texto in arquivos.items():
                alvo = Path(tmp) / rel
                alvo.parent.mkdir(parents=True, exist_ok=True)
                alvo.write_text(texto, encoding="utf-8")
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--raiz", tmp, *extra], capture_output=True, text=True, timeout=30)
            return r.returncode, r.stdout + r.stderr

    def test_exemplo_certo_passa(self):
        self.assertEqual(self.rodar(), (0, "contrato de back-end respeitado\n"))

    def test_cada_violacao_plantada_e_pega(self):
        casos = {
            "BE-01": {"src/main/java/app/Solta.java": "package app;\nclass Solta {}\n"},
            "BE-02": {f"{J}/actor/CriarPedido.java": "package app;\nclass CriarPedido {}\n"},
            "BE-03 .*sem prefixo": {f"{J}/integracao/Correio.java": "package app;\npublic interface Correio {}\n"},
            "BE-03 .*sem interface": {f"{J}/dao/ItemDAO.java": "package app;\nclass ItemDAO {}\n"},
            "BE-05": {f"{J}/rest/PedidoREST.java": REST.replace("dominio.Situacao", "dominio.Pedido")},
            "BE-06": {f"{J}/rest/PedidoREST.java": REST.replace("/api/v1", "/api")},
            "BE-07": {f"{J}/rest/PedidoREST.java": REST.replace("/{id}", "/{id}/itens")},
            "BE-08": {f"{J}/rest/PedidoREST.java": REST.replace("PaginaDTO<", "List<")},
            "BE-09": {"db/V1__a.sql": BASE["db/V1__a.sql"].replace("create index on pedido (cliente_id);", "")},
        }
        for regra, mudanca in casos.items():
            with self.subTest(regra=regra):
                codigo, saida = self.rodar(mudanca)
                self.assertEqual(codigo, 1, saida)
                self.assertRegex(saida, regra)
                self.assertTrue(all(re.match(regra, linha) for linha in saida.splitlines()), saida)

    def test_jax_rs_com_prefixo_por_configuracao(self):
        rest = ('package app;\n@Path("/pedidos")\npublic class PedidoResource {\n  @GET\n  @Path("/{id}")\n'
                '  public PedidoDTO consultar() { return null; }\n}\n')
        mudanca = {f"{J}/rest/PedidoREST.java": "", f"{J}/rest/PedidoResource.java": rest,
                   "app.properties": "quarkus.rest.path=/api/v1\n"}
        self.assertEqual(self.rodar(mudanca)[0], 1)
        self.assertEqual(self.rodar(mudanca, {"prefixo": {"valor": "/api/v1", "arquivo": "app.properties"}})[0], 0)
        self.assertEqual(self.rodar(mudanca, {"prefixo": {"valor": "/api/v2", "arquivo": "app.properties"}})[0], 2)

    def test_go_confere_versao_e_openapi(self):
        def go(rota):
            return self.rodar({"internal/api/api.go": f'package api\nfunc f() {{ m.HandleFunc("{rota}", h) }}\n'},
                              {"go": ["internal"], "java": [], "rotas_livres": ["/saude"]})
        self.assertEqual(go("GET /api/v1/pedidos")[0], 0)
        self.assertIn("BE-06", go("GET /pedidos")[1])
        self.assertIn("BE-07", go("POST /api/v1/pedidos")[1])
        self.assertEqual(go("GET /saude")[0], 0)

    def test_indice_criado_em_migracao_posterior_e_tabela_removida(self):
        sem = BASE["db/V1__a.sql"].replace("create index on pedido (cliente_id);", "")
        self.assertEqual(self.rodar({"db/V1__a.sql": sem, "db/V10__b.sql": "create index x on pedido (cliente_id);"})[0], 0)
        self.assertEqual(self.rodar({"db/V1__a.sql": sem, "db/V2__b.sql": "drop table pedido;"})[0], 0)

    def test_excecao_exige_motivo_e_nao_pode_sobrar(self):
        lista = {f"{J}/rest/PedidoREST.java": REST.replace("PaginaDTO<", "List<")}
        excecao = {"regra": "BE-08", "alvo": "PedidoREST.listar", "motivo": "lista fixa"}
        self.assertEqual(self.rodar(lista, {"excecoes": [excecao]})[0], 0)
        self.assertIn("exceção obsoleta", self.rodar(None, {"excecoes": [excecao]})[1])
        self.assertEqual(self.rodar(lista, {"excecoes": [{**excecao, "motivo": " "}]})[0], 2)

    def test_configuracao_ausente_ou_invalida_nao_vira_verde(self):
        self.assertEqual(self.rodar(None, False)[0], 2)
        self.assertEqual(self.rodar(None, False, "--se-existir")[0], 1)
        self.assertEqual(self.rodar(None, {"java": ["nao/existe"]})[0], 2)
        self.assertEqual(self.rodar(None, {"desconhecida": 1})[0], 2)
        self.assertEqual(self.rodar({"docs/api/openapi.json": "{}"})[0], 2)

    def test_backend_sem_configuracao_reprova_mesmo_com_se_existir(self):
        with tempfile.TemporaryDirectory() as tmp:
            def rodar():
                return subprocess.run([sys.executable, "-I", str(SCRIPT), "--raiz", tmp, "--se-existir"],
                                      capture_output=True, text=True, timeout=30).returncode
            self.assertEqual(rodar(), 0)
            alvo = Path(tmp) / "src/main/java/app/A.java"
            alvo.parent.mkdir(parents=True)
            alvo.write_text(REST, encoding="utf-8")
            self.assertEqual(rodar(), 1)

    def test_comentario_nao_conta_como_codigo(self):
        extra = "// @GetMapping(\"/x\") List<A> x()\n/* public interface Falsa {} */\n"
        self.assertEqual(self.rodar({f"{J}/rest/PedidoREST.java": extra + REST})[0], 0)

    def test_contrato_tem_todas_as_regras_uma_vez(self):
        ids = re.findall(r"^\| (BE-\d{2}) \|", CONTRATO.read_text(encoding="utf-8"), re.M)
        self.assertEqual(ids, [f"BE-{n:02d}" for n in range(1, 17)])


if __name__ == "__main__":
    unittest.main()
