"""Exercise discovery/preflight and approval boundaries without privileged writes."""

import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from test_repair import make_archive

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location('runner', ROOT / 'run.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class RunnerTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'resources/app.asar'
        self.source.parent.mkdir()
        self.account = types.SimpleNamespace(pw_name='controller', pw_uid=12345)
        self.report = {'source': str(self.source), 'status': 'compatible', 'version': '26.1.1'}

    def run_main(self, argv=None, reports=None, tpm=None, running=False, approve=True):
        reports = reports if reports is not None else [self.report]
        with patch.object(runner, 'selected_account', return_value=self.account), \
                patch.object(runner, 'discover', return_value=[Path(r['source']) for r in reports]), \
                patch.object(runner, 'inspect', side_effect=reports), \
                patch.object(runner, 'running_archives', return_value={self.source} if running else set()), \
                patch.object(runner, 'confirm', return_value=approve), \
                patch.object(runner, 'privileged', return_value=0) as elevated, \
                patch.object(runner, 'tpm_status', return_value=tpm or {'status': 'available'}), \
                contextlib.redirect_stdout(io.StringIO()):
            code = runner.main(argv or [])
        return code, elevated

    def test_running_process_discovery_uses_executable_location(self):
        exe = self.root / 'app with spaces/ChatGPT'
        exe.parent.mkdir()
        exe.touch()
        proc = self.root / 'proc/42'
        proc.mkdir(parents=True)
        (proc / 'exe').symlink_to(exe)
        self.assertEqual(runner.running_archives(proc.parent),
                         {exe.parent / 'resources/app.asar'})

    def test_discovery_deduplicates_process_and_path_locations(self):
        make_archive(self.source)
        exe = self.source.parent.parent / 'ChatGPT'
        exe.touch()
        with patch.object(runner.repair, 'SOURCE', self.source), \
                patch.object(runner, 'running_archives', return_value={self.source}), \
                patch.object(runner.shutil, 'which', return_value=str(exe)), \
                patch.object(Path, 'exists', lambda path: path == self.source), \
                patch.object(Path, 'home', return_value=self.root):
            self.assertEqual(runner.discover(), [self.source])

    def test_inspection_does_not_create_recovery_state_or_change_archive(self):
        original, _ = make_archive(self.source)
        state_dir = self.root / 'state'
        helper = runner.repair.Repair(self.source, state_dir, require_root=False)
        self.assertEqual(helper.inspect()['status'], 'compatible')
        self.assertFalse(state_dir.exists())
        self.assertEqual(self.source.read_bytes(), original)
        make_archive(self.source, damaged=True)
        with self.assertRaises(runner.repair.Unsupported):
            helper.inspect()
        self.assertFalse(state_dir.exists())

    def test_check_never_prompts_or_runs_privileged_helpers(self):
        with patch.object(runner, 'confirm') as confirm:
            code, elevated = self.run_main(['--check'])
        self.assertEqual(code, 0)
        elevated.assert_not_called()
        confirm.assert_not_called()

    def test_unsupported_and_ambiguous_installations_are_not_modified(self):
        unsupported = dict(self.report, status='unsupported', reason='changed layout')
        for reports in [[], [unsupported], [self.report, dict(self.report, source='/opt/other/app.asar')]]:
            with self.subTest(reports=reports):
                code, elevated = self.run_main(['--yes'], reports=reports)
                self.assertEqual(code, 1)
                elevated.assert_not_called()

    def test_running_app_and_declined_patch_are_not_modified(self):
        for running, approve in [(True, True), (False, False)]:
            code, elevated = self.run_main(running=running, approve=approve)
            elevated.assert_not_called()
            self.assertEqual(code, 1 if running else 0)

    def test_successful_patch_is_verified_before_tpm_is_considered(self):
        enabled = dict(self.report, status='already_enabled')
        code, elevated = self.run_main(['--source', str(self.source)],
                                      reports=[self.report, enabled])
        self.assertEqual(code, 0)
        elevated.assert_called_once_with('src/repair.py', ['--ensure', '--source', str(self.source)])

    def test_failed_post_patch_verification_never_grants_tpm_access(self):
        changed = dict(self.report, status='unsupported', reason='app changed')
        code, elevated = self.run_main(['--source', str(self.source), '--yes', '--allow-tpm-access'],
                                      reports=[self.report, changed],
                                      tpm={'status': 'permission_required'})
        self.assertEqual(code, 1)
        self.assertEqual(elevated.call_count, 1)

    def test_yes_does_not_implicitly_approve_tpm_permissions(self):
        enabled = dict(self.report, status='already_enabled')
        code, elevated = self.run_main(['--yes'], reports=[enabled],
                                      tpm={'status': 'permission_required'})
        self.assertEqual(code, 0)
        elevated.assert_not_called()

    def test_explicit_tpm_permission_consent_uses_selected_account(self):
        enabled = dict(self.report, status='already_enabled')
        code, elevated = self.run_main(['--yes', '--allow-tpm-access'], reports=[enabled],
                                      tpm={'status': 'permission_required'})
        self.assertEqual(code, 0)
        elevated.assert_called_once_with('scripts/tpm_user_access.py',
                                        ['--user', 'controller', '--apply'])

    def test_restore_does_not_change_tpm_policy(self):
        enabled = dict(self.report, status='already_enabled')
        code, elevated = self.run_main(['--restore', '--yes'], reports=[enabled])
        self.assertEqual(code, 0)
        elevated.assert_called_once_with('src/repair.py', ['--restore', '--source', str(self.source)])

    def test_noninteractive_confirmation_defaults_to_no(self):
        with patch.object(runner.sys.stdin, 'isatty', return_value=False), \
                patch('builtins.input') as prompt, contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(runner.confirm('Apply?'))
        prompt.assert_not_called()

    def test_privileged_dispatch_never_uses_a_shell(self):
        with patch.object(runner.os, 'geteuid', return_value=1000), \
                patch.object(runner.shutil, 'which', return_value='/usr/bin/sudo'), \
                patch.object(runner.subprocess, 'run') as execute:
            execute.return_value.returncode = 0
            runner.privileged('src/repair.py', ['--ensure', '--source', '/opt/space app/app.asar'])
        self.assertEqual(execute.call_args.args[0],
                         ['/usr/bin/sudo', '--', '/usr/bin/python3', '-I',
                          str(ROOT / 'src/repair.py'), '--ensure', '--source', '/opt/space app/app.asar'])
        self.assertEqual(execute.call_args.kwargs, {'check': False})


if __name__ == '__main__':
    unittest.main(verbosity=2)
