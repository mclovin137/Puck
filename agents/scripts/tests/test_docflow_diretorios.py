"""Interleavings inertes: diretórios trocados não desviam I/O documental."""
import importlib.util
import json
import os
from pathlib import Path
import stat
import tempfile
import threading
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1] / 'docflow.py'
spec = importlib.util.spec_from_file_location('docflow_diretorios', SOURCE)
docflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docflow)


class DocflowDiretoriosTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'repo'
        self.external = Path(self.temp.name) / 'fora'
        self.root.mkdir()
        self.external.mkdir(mode=0o750)
        self.path = docflow.key_path(self.root, 'codex', 'sess-a', 'task-a')
        self.record = dict(version=1, task='task-a', client='codex',
                           session_hash=docflow.sha('sess-a'), status='aberto', projection='')

    def test_ciclo_legitimo_tem_permissoes_e_bytes_esperados(self):
        lock = docflow.lock_path(self.path)
        try:
            docflow.atomic_json(self.path, self.record)
        finally:
            os.close(lock)
        self.assertEqual(docflow.read_record(self.path), self.record)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.path.parent.stat().st_mode), 0o700)
        self.assertEqual(docflow.iter_state_paths(self.root, '*.json'), [self.path])
        docflow.delete_record(self.path)
        self.assertFalse(self.path.exists())

    def test_troca_de_cada_ancestral_recusa_io_sem_tocar_alvo_externo(self):
        for ancestor in ('.docflow', '.contexto'):
            with self.subTest(ancestor=ancestor):
                target = self.path.parent if ancestor == '.docflow' else self.path.parent.parent
                parked = target.with_name(target.name + '-original')
                # O alvo externo tem até uma folha com o mesmo nome; não pode ser lido/apagado.
                external_state = self.external if ancestor == '.docflow' else self.external / '.docflow'
                external_state.mkdir(mode=0o750, exist_ok=True)
                sentinel = external_state / self.path.name
                sentinel.write_text('canario externo')
                mode_before = stat.S_IMODE(external_state.stat().st_mode)
                target.rename(parked)
                target.symlink_to(self.external, target_is_directory=True)
                try:
                    for operation in (lambda: docflow.state_dir(self.root),
                                      lambda: docflow.lock_path(self.path),
                                      lambda: docflow.atomic_json(self.path, self.record),
                                      lambda: docflow.delete_record(self.path),
                                      lambda: docflow.iter_state_paths(self.root, '*.json')):
                        with self.assertRaises(OSError):
                            operation()
                    self.assertIsNone(docflow.read_record(self.path))
                    self.assertEqual(sentinel.read_text(), 'canario externo')
                    self.assertEqual(stat.S_IMODE(external_state.stat().st_mode), mode_before)
                    self.assertEqual(set(external_state.iterdir()), {sentinel})
                finally:
                    target.unlink()
                    parked.rename(target)
                    sentinel.unlink()
                    if ancestor == '.contexto':
                        external_state.rmdir()

    def test_troca_apos_fd_aberto_grava_somente_no_diretorio_fixado(self):
        opened, release = threading.Event(), threading.Event()
        real_open = os.open
        errors = []
        parked = self.path.parent.with_name('.docflow-original')

        def pause_before_temp(name, flags, *args, **kwargs):
            if isinstance(name, str) and name.startswith('.docflow-') and flags & os.O_EXCL:
                opened.set()
                if not release.wait(3):
                    raise RuntimeError('barreira de teste expirou')
            return real_open(name, flags, *args, **kwargs)

        def writer():
            try:
                docflow.atomic_json(self.path, self.record)
            except BaseException as exc:
                errors.append(exc)

        with mock.patch.object(docflow.os, 'open', side_effect=pause_before_temp):
            thread = threading.Thread(target=writer)
            thread.start()
            try:
                self.assertTrue(opened.wait(3))
                self.path.parent.rename(parked)
                self.path.parent.symlink_to(self.external, target_is_directory=True)
            finally:
                release.set()
                thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(list(self.external.iterdir()), [])
        self.assertEqual(json.loads((parked / self.path.name).read_text()), self.record)

    def test_arquivo_de_projeto_nao_segue_ancestral_nem_folha_simbolica(self):
        (self.external / 'guia.md').write_text('canario externo')
        (self.root / 'docs').symlink_to(self.external, target_is_directory=True)
        with self.assertRaises(OSError):
            docflow.open_project_file(self.root, 'docs/guia.md', os.O_RDONLY)
        (self.root / 'guia.md').symlink_to(self.external / 'guia.md')
        with self.assertRaises(OSError):
            docflow.open_project_file(self.root, 'guia.md', os.O_RDONLY)
        with self.assertRaises(ValueError):
            docflow.open_project_file(self.root, '../fora/guia.md', os.O_RDONLY)

    def test_lock_hardlinkado_nao_altera_permissoes_do_canario(self):
        canary = self.external / 'canario'
        canary.write_text('imutavel')
        canary.chmod(0o640)
        os.link(canary, self.path.with_suffix('.lock'))
        with self.assertRaises(OSError):
            docflow.lock_path(self.path)
        self.assertEqual(stat.S_IMODE(canary.stat().st_mode), 0o640)
        self.assertEqual(canary.read_text(), 'imutavel')

    def test_estado_com_tipos_invalidos_falha_fechado(self):
        for field in ('client', 'status'):
            with self.subTest(field=field):
                record = dict(self.record, **{field: []})
                docflow.atomic_json(self.path, record)
                self.assertIsNone(docflow.read_record(self.path))
