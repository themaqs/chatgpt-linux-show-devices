#!/usr/bin/env python3
"""Discover a compatible installation and run the existing reversible helpers."""

import argparse
import json
import os
from pathlib import Path
import pwd
import shutil
import stat
import subprocess
import sys

if sys.version_info < (3, 10):
    raise SystemExit('Python 3.10 or newer is required.')

from src import repair
from scripts import tpm_user_access as tpm

ROOT = Path(__file__).resolve().parent
NAMES = ('chatgpt', 'ChatGPT', 'codex', 'Codex')


def running_archives(proc=Path('/proc')):
    """Inspect executable locations only; never read process arguments or credentials."""
    result = set()
    for process in proc.glob('[0-9]*'):
        try:
            executable = (process / 'exe').resolve(strict=True)
            if executable.name in NAMES:
                result.add(executable.parent / 'resources/app.asar')
        except (OSError, RuntimeError):
            continue
    return result


def discover():
    candidates = {repair.SOURCE, *running_archives()}
    for name in NAMES:
        launcher = shutil.which(name)
        if launcher:
            try:
                candidates.add(Path(launcher).resolve(strict=True).parent / 'resources/app.asar')
            except (OSError, RuntimeError):
                pass
        for root in [Path('/opt'), Path('/usr/lib'), Path('/usr/lib64'),
                     Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share')),
                     Path.home() / '.local/opt']:
            candidates.add(root / name / 'resources/app.asar')
    found = set()
    for candidate in candidates:
        try:
            # Canonicalize directories, but leave archive symlinks for the helper to reject.
            candidate = candidate.parent.resolve() / candidate.name
            if candidate.exists() or candidate.is_symlink():
                found.add(candidate)
        except (OSError, RuntimeError):
            continue
    return sorted(found)


def inspect(source, trusted_owner=None):
    try:
        if os.statvfs(source.parent).f_flag & os.ST_RDONLY:
            raise repair.Unsupported('The installation filesystem is read-only.')
        result = repair.Repair(source=source, trusted_owner=trusted_owner).inspect()
        return dict(result, source=str(source))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        return {'source': str(source), 'status': 'unsupported', 'reason': str(error)}


def selected_account(name=None):
    if name is not None:
        account = pwd.getpwnam(name)
    elif os.geteuid() != 0:
        account = pwd.getpwuid(os.getuid())
    elif os.environ.get('SUDO_USER'):
        account = pwd.getpwnam(os.environ['SUDO_USER'])
    else:
        return None
    if account.pw_uid == 0:
        raise ValueError('TPM access must target a non-root user.')
    if os.geteuid() != 0 and account.pw_uid != os.getuid():
        raise ValueError('Run as the selected user, or use sudo with an explicit --user.')
    return account


def tpm_status(account):
    if account is None:
        return {'status': 'skipped', 'reason': 'No explicit non-root user was selected.'}
    try:
        if (tpm.DEVICE.is_symlink() or not tpm.DEVICE.exists()
                or not stat.S_ISCHR(tpm.DEVICE.stat().st_mode)):
            return {'status': 'unavailable', 'reason': 'No TPM resource-manager device.'}
        result = tpm.probe(account)
        if result['open_succeeded']:
            return {'status': 'available', 'user': account.pw_name}
        # Only offer a permission repair for a confirmed permission error.
        if 'PermissionError' not in (result['error'] or ''):
            return {'status': 'unsupported', 'reason': result['error']}
        tpm.check_udev()
        tpm.check_mask(tpm.run('/usr/bin/getfacl', '-n', '-c', str(tpm.DEVICE)))
        if not shutil.which('setfacl'):
            raise RuntimeError('setfacl is not installed; install the distribution ACL tools.')
        return {'status': 'permission_required', 'user': account.pw_name}
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        return {'status': 'unsupported', 'reason': str(error)}


def confirm(message, assume_yes=False):
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print('Interactive confirmation required; use --yes for the UI patch.')
        return False
    try:
        return input(message + ' [y/N] ').strip().lower() in ('y', 'yes')
    except (EOFError, KeyboardInterrupt):
        return False


def privileged(script, arguments):
    command = ['/usr/bin/python3', '-I', str(ROOT / script), *arguments]
    if os.geteuid() != 0:
        sudo = shutil.which('sudo')
        if not sudo:
            raise RuntimeError('sudo is unavailable; run from an administrator terminal.')
        command = [sudo, '--', *command]
    return subprocess.run(command, check=False).returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, help='Explicit absolute app.asar path')
    parser.add_argument('--check', action='store_true', help='Read-only discovery and preflight')
    parser.add_argument('--restore', action='store_true', help='Restore only the selected UI patch')
    parser.add_argument('--yes', action='store_true', help='Approve the UI patch without a prompt')
    parser.add_argument('--allow-tpm-access', action='store_true',
                        help='Explicitly approve persistent per-user TPM permissions')
    parser.add_argument('--trusted-owner', type=int, metavar='UID')
    parser.add_argument('--user', help='Non-root account for the optional TPM check')
    args = parser.parse_args(argv)
    if args.check and args.restore:
        parser.error('--check and --restore are mutually exclusive')
    if args.trusted_owner is not None and args.trusted_owner < 0:
        parser.error('--trusted-owner must be non-negative')
    if args.source is not None and (not args.source.is_absolute() or '..' in args.source.parts):
        parser.error('--source must be an absolute path without parent traversal')
    try:
        account = selected_account(args.user)
        sources = [args.source] if args.source is not None else discover()
        reports = [inspect(source, args.trusted_owner) for source in sources]
        if args.check:
            print(json.dumps({'installations': reports, 'tpm': tpm_status(account)}, indent=2))
            return 0 if len(reports) == 1 and reports[0]['status'] != 'unsupported' else 1
        if len(reports) != 1:
            print(json.dumps({'installations': reports}, indent=2))
            print('No unique installation selected. Use --source with the intended archive.')
            return 1
        report = reports[0]
        print(json.dumps(report, indent=2))
        if report['status'] == 'unsupported':
            return 1
        source = Path(report['source'])
        owner = ['--trusted-owner', str(args.trusted_owner)] if args.trusted_owner is not None else []
        if args.restore or report['status'] != 'already_enabled':
            if args.restore and report['status'] != 'already_enabled':
                print('No matching enabled UI patch to restore.')
                return 1
            if source in running_archives():
                print('Quit this application completely before patching/restoring, then rerun.')
                return 1
            action = '--restore' if args.restore else '--ensure'
            if not confirm('Restore the original archive?' if args.restore else
                           'Apply the compatible UI patch with a verified backup?', args.yes):
                return 0
            code = privileged('src/repair.py', [action, '--source', str(source), *owner])
            if code:
                return code
            if args.restore:
                print('UI restoration finished. TPM permissions were not changed.')
                return 0
            verified = inspect(source, args.trusted_owner)
            if verified['status'] != 'already_enabled':
                print(json.dumps(verified, indent=2))
                print('The UI patch was not verified; TPM changes will not be offered.')
                return 1
        state = tpm_status(account)
        print(json.dumps({'tpm': state}, indent=2))
        if state['status'] == 'permission_required':
            approved = args.allow_tpm_access or (not args.yes and confirm(
                'Grant persistent TPM access to ALL processes of user '
                + account.pw_name + ' (not just ChatGPT), with reversible udev policy?'))
            if approved:
                return privileged('scripts/tpm_user_access.py', ['--user', account.pw_name, '--apply'])
            print('TPM permission change skipped. UI visibility alone does not authorize connections.')
        print('Done. Restart the app after a UI patch, then use its normal authorization flow.')
        return 0
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
