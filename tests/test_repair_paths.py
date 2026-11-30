"""Alternate archive paths must never share recovery state accidentally."""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_repair import make_archive

spec = importlib.util.spec_from_file_location(
    'repair', Path(__file__).resolve().parents[1] / 'src/repair.py')
repair = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repair)


class SourcePathTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.state_root = self.root / 'state'
        self.source = self.root / 'installation A' / 'resources' / 'app.asar'
        self.other = self.root / 'installation B' / 'resources' / 'app.asar'
        for source in [self.source, self.other]:
            source.parent.mkdir(parents=True)
        state_patch = patch.object(repair, 'STATE_DIR', self.state_root)
        state_patch.start()
        self.addCleanup(state_patch.stop)

    def test_default_debian_locations_are_unchanged(self):
        helper = repair.Repair()
        self.assertEqual(helper.source, repair.SOURCE)
        self.assertEqual(helper.state_dir, self.state_root)
        self.assertEqual(helper.legacy_backup, repair.LEGACY_BACKUP)
        self.assertEqual(helper.state_parents, [])

    def test_two_identical_installations_patch_and_restore_independently(self):
        first_original, _ = make_archive(self.source)
        second_original, _ = make_archive(self.other)
        self.state_root.mkdir()
        sentinel = self.state_root / 'state.json'
        sentinel.write_text('{"default_installation":"untouched"}\n')
        default_state = sentinel.read_bytes()
        first = repair.Repair(self.source, require_root=False)
        second = repair.Repair(self.other, require_root=False)
        self.assertNotEqual(first.state_dir, second.state_dir)
        self.assertEqual(first.state_dir,
                         repair.Repair(self.source, require_root=False).state_dir)
        self.assertEqual(first.ensure()['status'], 'patched')
        self.assertFalse(second.status()['enabled'])
        self.assertEqual(second.ensure()['status'], 'patched')
        second_patched = self.other.read_bytes()
        self.assertEqual(first.restore()['status'], 'restored')
        self.assertEqual(self.source.read_bytes(), first_original)
        self.assertEqual(self.other.read_bytes(), second_patched)
        self.assertTrue(second.status()['enabled'])
        self.assertEqual(second.restore()['status'], 'restored')
        self.assertEqual(self.other.read_bytes(), second_original)
        self.assertEqual(sentinel.read_bytes(), default_state)
        self.assertEqual(first.status()['source'], str(self.source))

    def test_shared_explicit_state_cannot_restore_or_patch_another_archive(self):
        make_archive(self.source)
        other_original, _ = make_archive(self.other)
        shared = self.root / 'explicit-state'
        first = repair.Repair(self.source, shared, require_root=False)
        first.ensure()
        other = repair.Repair(self.other, shared, require_root=False)
        for operation in [other.ensure, other.restore, other.status]:
            with self.subTest(operation=operation.__name__), self.assertRaisesRegex(
                    repair.Unsupported, 'different application archive'):
                operation()
        self.assertEqual(self.other.read_bytes(), other_original)

    def test_legacy_state_without_source_remains_valid_for_default_installation(self):
        original, _ = make_archive(self.source)
        with patch.object(repair, 'SOURCE', self.source):
            helper = repair.Repair(self.source, require_root=False)
            helper.ensure()
            state_path = helper.state_dir / 'state.json'
            state = json.loads(state_path.read_text())
            del state['source']
            repair.atomic_json(state_path, state)
            self.assertTrue(helper.status()['enabled'])
            self.assertEqual(helper.ensure()['status'], 'already_enabled')
            self.assertEqual(helper.restore()['status'], 'restored')
        self.assertEqual(self.source.read_bytes(), original)

    def test_custom_legacy_backup_is_local_to_selected_archive(self):
        helper = repair.Repair(self.source)
        self.assertEqual(helper.legacy_backup.parent, self.source.parent)
        self.assertEqual(helper.legacy_backup.name, repair.LEGACY_BACKUP.name)

    def test_relative_and_parent_traversal_paths_are_rejected(self):
        for source in ['resources/app.asar', '/opt/app/../app.asar', '/']:
            with self.subTest(source=source), self.assertRaises(ValueError):
                repair.Repair(source)

    def test_status_of_unmanaged_path_does_not_create_state(self):
        helper = repair.Repair(self.source, require_root=False)
        self.assertFalse(helper.status()['enabled'])
        self.assertFalse(self.state_root.exists())

    def test_symlinked_state_parent_is_rejected_before_patching(self):
        original, _ = make_archive(self.source)
        target = self.root / 'unrelated-state'
        target.mkdir()
        self.state_root.symlink_to(target, target_is_directory=True)
        helper = repair.Repair(self.source, require_root=False)
        with self.assertRaisesRegex(repair.Unsupported, 'symbolic link'):
            helper.ensure()
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(list(target.iterdir()), [])

    def test_cli_forwards_source_and_explicit_owner(self):
        argv = ['repair.py', '--status', '--source', str(self.source),
                '--trusted-owner', '12345']
        with patch.object(repair.sys, 'argv', argv), patch.object(repair, 'Repair') as factory, \
                contextlib.redirect_stdout(io.StringIO()):
            factory.return_value.status.return_value = {'enabled': False}
            self.assertEqual(repair.main(), 0)
        factory.assert_called_once_with(source=self.source, trusted_owner=12345)


if __name__ == '__main__':
    unittest.main(verbosity=2)
