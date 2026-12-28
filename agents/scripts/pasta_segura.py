"""Pasta aberta por descritor, sem symlink em nenhum componente abaixo da raiz (INC-01, N5 do Neo).

Antes, `pasta_estado` e `pasta_traces` conferiam cada componente com lstat e depois abriam os arquivos
pelo caminho. Entre a conferência e o uso, `.puck` ou `estado`/`traces` podiam ser trocados por um
symlink (TOCTOU). Aqui cada componente é aberto com O_DIRECTORY | O_NOFOLLOW relativo ao anterior, e
toda operação seguinte usa o descritor (dir_fd), então a troca do caminho depois da abertura não
redireciona leitura nem escrita. A raiz (repositório principal) é aberta seguindo links, como antes.

O objeto continua utilizável como caminho (`os.fspath`, `/`, `glob`) para leitores que só exibem ou
copiam; esses usos por caminho não têm a garantia acima.
"""

import errno
import fnmatch
import os
from pathlib import Path
import secrets
import weakref

FLAGS_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


class PastaInsegura(Exception):
    """Componente da pasta não é diretório real ou nome fora do formato simples."""


def nome_simples(nome):
    if not isinstance(nome, str) or not nome or "/" in nome or "\0" in nome or nome in (".", ".."):
        raise PastaInsegura(f"nome inválido: {nome!r}")
    return nome


class PastaSegura(os.PathLike):
    def __init__(self, caminho, fd):
        self.caminho = Path(caminho)
        self.fd = fd
        self._fechar = weakref.finalize(self, os.close, fd)

    def __fspath__(self):
        return str(self.caminho)

    def __truediv__(self, nome):
        return self.caminho / nome

    def __str__(self):
        return str(self.caminho)

    def __repr__(self):
        return f"PastaSegura({str(self.caminho)!r})"

    @property
    def name(self):
        return self.caminho.name

    def fechar(self):
        self._fechar()
        self.fd = -1

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.fechar()

    def stat(self):
        """Metadados da pasta aberta (fstat no descritor, não no caminho)."""
        return os.fstat(self.fd)

    def abrir(self, nome, flags, modo=0o600):
        """os.open relativo à pasta, sem seguir link no último componente."""
        return os.open(nome_simples(nome), flags | os.O_NOFOLLOW | os.O_CLOEXEC, modo, dir_fd=self.fd)

    def existe(self, nome):
        try:
            os.stat(nome_simples(nome), dir_fd=self.fd, follow_symlinks=False)
        except FileNotFoundError:
            return False
        return True

    def nomes(self):
        return os.listdir(self.fd)

    def glob(self, padrao):
        """Compatível com Path.glob para um nível (sem recursão), listado pelo descritor."""
        return [self.caminho / n for n in self.nomes() if fnmatch.fnmatchcase(n, padrao)]

    def subpasta(self, nome, criar=False, modo=0o700, ajustar=None):
        """Subpasta por descritor; cria com `modo` e, se `ajustar` (padrão: igual a criar), aplica chmod."""
        if criar:
            try:
                os.mkdir(nome_simples(nome), modo, dir_fd=self.fd)
            except FileExistsError:
                pass
        try:
            fd = os.open(nome_simples(nome), FLAGS_DIR, dir_fd=self.fd)
        except FileNotFoundError:
            return None
        except OSError as erro:
            if erro.errno in (errno.ELOOP, errno.ENOTDIR):
                raise PastaInsegura(f"{self.caminho / nome} não é diretório real") from erro
            raise
        if criar if ajustar is None else ajustar:
            try:
                os.fchmod(fd, modo)
            except BaseException:
                os.close(fd)
                raise
        return PastaSegura(self.caminho / nome, fd)

    def gravar_atomico(self, nome, dados, modo=0o600):
        """Temporário exclusivo na mesma pasta, fsync e rename relativo ao descritor."""
        destino = nome_simples(nome)
        temporario = f".tmp-{secrets.token_hex(8)}"
        fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, modo,
                     dir_fd=self.fd)
        posse_transferida = False
        try:
            os.fchmod(fd, modo)
            arquivo = os.fdopen(fd, "wb")
            posse_transferida = True
            with arquivo:
                arquivo.write(dados)
                arquivo.flush()
                os.fsync(arquivo.fileno())
            os.replace(temporario, destino, src_dir_fd=self.fd, dst_dir_fd=self.fd)
            try:
                os.fsync(self.fd)
            except OSError:
                pass
        except BaseException:
            if not posse_transferida:
                try:
                    os.close(fd)
                except OSError:
                    pass
            try:
                os.unlink(temporario, dir_fd=self.fd)
            except FileNotFoundError:
                pass
            raise


def abrir(raiz, componentes, criar=False):
    """Abre raiz/<c1>/<c2>... por descritor. componentes: [(nome, modo_ao_criar)].

    Devolve None se algum componente não existir (e criar for falso). O último componente recebe
    chmod do seu modo quando criar for verdadeiro, como fazia a versão por caminho.
    """
    fd = os.open(raiz, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    pasta = PastaSegura(raiz, fd)
    for posicao, (nome, modo) in enumerate(componentes):
        ultimo = posicao == len(componentes) - 1
        try:
            proxima = pasta.subpasta(nome, criar=criar, modo=modo, ajustar=criar and ultimo)
        finally:
            pasta.fechar()
        if proxima is None:
            return None
        pasta = proxima
    return pasta
