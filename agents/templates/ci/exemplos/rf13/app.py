"""Aplicação sintética com SQLite para o ensaio local RF13."""
from contextlib import closing
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen
import json
import sqlite3
import sys
import time


BANCO = Path("/dados/app.sqlite")
BACKUP = BANCO.with_name("backup.sqlite")
PORTA = 8080


def migrar(banco, versao):
    with closing(sqlite3.connect(banco)) as conexao, conexao:
        conexao.execute("CREATE TABLE IF NOT EXISTS registros (id INTEGER PRIMARY KEY, valor TEXT NOT NULL)")
        colunas = {coluna[1] for coluna in conexao.execute("PRAGMA table_info(registros)")}
        if versao == 2 and "origem" not in colunas:
            conexao.execute("ALTER TABLE registros ADD COLUMN origem TEXT")


def escrever(banco, identificador, valor):
    with closing(sqlite3.connect(banco)) as conexao, conexao:
        conexao.execute("INSERT INTO registros (id, valor) VALUES (?, ?)", (identificador, valor))


def ler(banco):
    with closing(sqlite3.connect(f"file:{banco}?mode=ro", uri=True)) as conexao:
        return [list(linha) for linha in conexao.execute("SELECT id, valor FROM registros ORDER BY id")]


def copiar(origem, destino):
    with closing(sqlite3.connect(f"file:{origem}?mode=ro", uri=True)) as fonte:
        with closing(sqlite3.connect(destino)) as alvo:
            fonte.backup(alvo)


class Aplicacao(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/registros":
            self.send_error(404)
            return
        try:
            corpo = json.dumps(ler(BANCO)).encode()
        except sqlite3.Error:
            self.send_error(503)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)


def consultar():
    with urlopen(f"http://127.0.0.1:{PORTA}/registros", timeout=2) as resposta:
        return json.load(resposta)


def checksum(dados):
    return sha256(json.dumps(dados, separators=(",", ":")).encode()).hexdigest()


def observar_restauracao():
    escrever(BANCO, 1, "preservado")
    recuperavel_ms = time.monotonic_ns() // 1_000_000
    esperado = checksum(consultar())
    copiar(BANCO, BACKUP)
    escrever(BANCO, 2, "perdido")
    ultima_ms = time.monotonic_ns() // 1_000_000
    if consultar() != [[1, "preservado"], [2, "perdido"]]:
        raise RuntimeError("A aplicação não confirmou as duas escritas antes da perda.")
    perda_ms = time.monotonic_ns() // 1_000_000
    BANCO.unlink()
    try:
        consultar()
    except HTTPError as erro:
        if erro.code != 503:
            raise
    else:
        raise RuntimeError("O banco original continuou legível após a perda.")
    copiar(BACKUP, BANCO)
    observado = checksum(consultar())
    pronto_ms = time.monotonic_ns() // 1_000_000
    return recuperavel_ms, ultima_ms, perda_ms, pronto_ms, esperado, observado


def observar_rollback():
    registros = consultar()
    ausente = all(identificador != 3 for identificador, _ in registros)
    escrever(BANCO, 3, "gravado-apos-troca")
    relido = dict(consultar()).get(3)
    return {
        "saude": True,
        "leitura": {"esperado": checksum([[1, "preservado"]]), "observado": checksum(registros)},
        "escrita": {"chave_ausente_antes": ausente,
                    "esperado": checksum("gravado-apos-troca"), "relido": checksum(relido)},
    }


def main(acao):
    if acao == "migrar":
        migrar(BANCO, int(Path("/puck-estabilidade/versao").read_text()))
    elif acao == "servir":
        with HTTPServer(("127.0.0.1", PORTA), Aplicacao) as servidor:
            servidor.serve_forever()
    elif acao == "saude":
        consultar()
    elif acao == "e2e":
        escrever(BANCO, 1, "e2e")
        if consultar() != [[1, "e2e"]]:
            raise RuntimeError("A leitura HTTP divergiu da escrita da fixture.")
    elif acao == "restaurar":
        print(json.dumps(observar_restauracao()))
    elif acao == "rollback":
        print(json.dumps(observar_rollback()))
    else:
        raise ValueError("Ação desconhecida.")


if __name__ == "__main__":
    main(sys.argv[1])
