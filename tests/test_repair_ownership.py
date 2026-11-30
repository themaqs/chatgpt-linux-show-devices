"""Distribution-independent ownership policy; no root or system-file writes."""

import hashlib
import contextlib
import importlib.util
import stat
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from test_repair import make_archive

spec = importlib.util.spec_from_file_location(
    'repair', Path(__file__).resolve().parents[1] / 'src/repair.py')
repair = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repair)


class OwnershipTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'app.asar'
        self.source.write_bytes(b'independent ownership fixture')

    def validate(self, uid, trusted_owner=None, mode=0o644, parent=None):
        helper = repair.Repair(self.source, self.root / 'state', trusted_owner=trusted_owner)
        metadata = types.SimpleNamespace(st_uid=uid, st_gid=2345,
                                         st_mode=stat.S_IFREG | mode)
        real_stat = Path.stat
        real_lstat = Path.lstat

        def source_stat(path, *args, **kwargs):
            return metadata if path == self.source else real_stat(path, *args, **kwargs)

        def parent_lstat(path, *args, **kwargs):
            if path in self.source.absolute().parents:
                return types.SimpleNamespace(st_uid=0, st_mode=stat.S_IFDIR | 0o755)
            return real_lstat(path, *args, **kwargs)

        if parent is not None:
            baseline = parent_lstat

            def parent_lstat(path, *args, **kwargs):
                return parent if path == self.source.parent else baseline(path, *args, **kwargs)

        with patch.object(Path, 'stat', source_stat), patch.object(Path, 'lstat', parent_lstat):
            helper.validate_source()

    def test_root_owned_installation_remains_accepted_by_default(self):
        self.validate(0)

    def test_no_non_root_owner_is_implicitly_trusted(self):
        for uid in [1000, 12345, 65534, 345678]:
            with self.subTest(uid=uid), self.assertRaisesRegex(repair.Unsupported, 'trusted-owner'):
                self.validate(uid)

    def test_explicit_numeric_owner_is_independent_of_account_names(self):
        for uid in [1000, 12345, 65534, 345678]:
            with self.subTest(uid=uid):
                self.validate(uid, trusted_owner=uid)
                self.validate(uid, trusted_owner=uid, parent=types.SimpleNamespace(
                    st_uid=uid, st_mode=stat.S_IFDIR | 0o755))

    def test_trust_does_not_accept_another_owner_or_writable_archive(self):
        with self.assertRaises(repair.Unsupported):
            self.validate(12345, trusted_owner=23456)
        for uid in [0, 12345]:
            for mode in [0o664, 0o646]:
                with self.subTest(uid=uid, mode=mode), self.assertRaises(repair.Unsupported):
                    self.validate(uid, trusted_owner=12345, mode=mode)

    def test_non_root_trust_rejects_unsafe_parent_directories(self):
        for source_uid in [0, 12345]:
            for uid, mode in [(23456, stat.S_IFDIR | 0o755),
                              (12345, stat.S_IFDIR | 0o775),
                              (0, stat.S_IFDIR | 0o777),
                              (0, stat.S_IFLNK | 0o755)]:
                with self.subTest(source_uid=source_uid, uid=uid, mode=mode), \
                        self.assertRaisesRegex(repair.Unsupported, 'unsafe parent'):
                    self.validate(source_uid, trusted_owner=12345,
                                  parent=types.SimpleNamespace(st_uid=uid, st_mode=mode))

    def test_non_root_backup_is_an_independent_root_owned_copy(self):
        helper = repair.Repair(self.source, self.root / 'state', trusted_owner=12345)
        helper.backups.mkdir(parents=True)
        digest = hashlib.sha256(self.source.read_bytes()).hexdigest()
        real_stat = Path.stat

        def source_stat(path, *args, **kwargs):
            metadata = real_stat(path, *args, **kwargs)
            if path == self.source:
                fields = list(metadata)
                fields[4] = 12345  # stat_result.st_uid; no actual ownership change.
                return type(metadata)(fields)
            return metadata

        with patch.object(Path, 'stat', source_stat), patch.object(repair.os, 'link') as link, \
                patch.object(repair.os, 'chown') as chown:
            backup = helper.backup(self.source, '1.2.3', digest)
        link.assert_not_called()
        chown.assert_called_once_with(backup, 0, 0)
        self.assertNotEqual(backup.stat().st_ino, self.source.stat().st_ino)
        self.assertEqual(backup.read_bytes(), self.source.read_bytes())
        self.source.write_bytes(b'later owner changes')
        self.assertEqual(hashlib.sha256(backup.read_bytes()).hexdigest(), digest)

    def test_invalid_numeric_trust_is_rejected(self):
        for uid in [-1, 'nobody']:
            with self.subTest(uid=uid), self.assertRaises(ValueError):
                repair.Repair(trusted_owner=uid)

    def test_patch_and_restore_keep_selected_owner_and_group(self):
        original, _ = make_archive(self.source)
        helper = repair.Repair(self.source, self.root / 'state', trusted_owner=12345)
        helper.backups.mkdir(parents=True)
        real_stat = Path.stat

        def source_stat(path, *args, **kwargs):
            metadata = real_stat(path, *args, **kwargs)
            if path == self.source:
                fields = list(metadata)
                fields[4:6] = [12345, 23456]
                return type(metadata)(fields)
            return metadata

        # Exercise all archive I/O locally; mock only privilege/ownership operations.
        with patch.object(Path, 'stat', source_stat), \
                patch.object(helper, 'locked', side_effect=contextlib.nullcontext), \
                patch.object(helper, 'validate_source'), \
                patch.object(repair.os, 'chown') as chown:
            self.assertEqual(helper.ensure()['status'], 'patched')
            self.assertEqual(helper.ensure()['status'], 'already_enabled')
            self.assertEqual(helper.restore()['status'], 'restored')
        self.assertEqual(self.source.read_bytes(), original)
        owner_calls = [(call.args[1], call.args[2]) for call in chown.call_args_list]
        self.assertEqual(owner_calls, [(12345, 23456), (0, 0), (12345, 23456)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
