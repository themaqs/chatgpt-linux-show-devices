#!/usr/bin/python3
"""Maintain the requested UI-only change in a compatible installed app archive."""

import argparse
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import struct
import sys
import tempfile
from pathlib import Path

SOURCE = Path('/usr/lib/chatgpt/resources/app.asar')
STATE_DIR = Path('/var/lib/chatgpt-show-other-devices')
LEGACY_BACKUP = SOURCE.with_name('app.asar.before-devices-unhide-26.1027.30824')
LEGACY_ORIGINAL = '51b2f5e45e42b9123f067c697c4cf53fac35b4af9c46aa3c716f13922bcf9e1b'
LEGACY_PATCHED = '131c71b5eb5539f0176f466beebc28658356bbc28e8239a75a5a2c939ac95233'
GATE = '782640499'
MARKER = b'!1/*show-ui*/'
IDENTIFIER = rb'[A-Za-z_$][A-Za-z0-9_$]*'
ASSIGNMENT = re.compile(rb'(?<![A-Za-z0-9_$])(' + IDENTIFIER + rb')=(' + IDENTIFIER + rb'\(`782640499`\))')


class Unsupported(RuntimeError):
    pass


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha256(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def archive(path):
    with path.open('rb') as stream:
        prefix = stream.read(16)
        if len(prefix) != 16:
            raise Unsupported('The archive header is incomplete.')
        size, pickle_size, _, json_size = struct.unpack('<4I', prefix)
        if size != 4 or not 0 < json_size < 32 * 1024 * 1024 or json_size + 8 > pickle_size:
            raise Unsupported('The archive header format changed.')
        raw = stream.read(json_size)
    return json.loads(raw), raw, 8 + pickle_size


def node(header, path):
    result = header
    for name in path.split('/'):
        result = result['files'][name]
    return result


def entries(header, prefix=''):
    for name, entry in header.get('files', {}).items():
        path = prefix + name
        if 'files' in entry:
            yield from entries(entry, path + '/')
        else:
            yield path, entry


def content(path, header, base, name):
    entry = node(header, name)
    if entry.get('unpacked') or entry.get('link') or entry['size'] > 16 * 1024 * 1024:
        raise Unsupported('The target asset layout changed.')
    with path.open('rb') as stream:
        stream.seek(base + int(entry['offset']))
        result = stream.read(entry['size'])
    if len(result) != entry['size']:
        raise Unsupported('The target asset is truncated.')
    return result


def replace_spans(asset, spans, marker=MARKER):
    for start, end in sorted(spans, reverse=True):
        if end - start < len(marker):
            raise Unsupported('The replacement expression would change archive offsets.')
        asset = asset[:start] + marker.ljust(end - start, b' ') + asset[end:]
    return asset


def legacy_patch(asset):
    matches = list(ASSIGNMENT.finditer(asset))
    if len(matches) != 1:
        raise Unsupported('The known UI-only gate expression changed; the app was left untouched.')
    match = matches[0]
    gate_variable = match.group(1)
    visibility = list(re.finditer(rb'(?<![A-Za-z0-9_$])(' + IDENTIFIER
                                  + rb')=!' + re.escape(gate_variable) + rb'(?=[,;])', asset))
    if len(visibility) != 1:
        raise Unsupported('The UI visibility relationship changed; the app was left untouched.')
    visible_variable = visibility[0].group(1)
    if not re.search(rb'showControlOtherDevices:' + re.escape(visible_variable)
                     + rb'(?=[,}])', asset):
        raise Unsupported('The gate is no longer linked only to this UI entry; the app was left untouched.')
    if b'Control other devices' not in asset:
        raise Unsupported('The expected connection UI content is missing.')
    return replace_spans(asset, [(match.start(2), match.end(2))])


def rspack_modules(asset):
    # Accept only the reviewed minified module-table shape, not arbitrary JS files.
    boundary = re.compile(rb'(?:__webpack_modules__=\{|},)(' + IDENTIFIER
                          + rb')\((' + IDENTIFIER + rb'),(' + IDENTIFIER
                          + rb'),(' + IDENTIFIER + rb')\)\{')
    matches = list(boundary.finditer(asset))
    result = {}
    for index, match in enumerate(matches):
        module_id, _, exports, loader = match.groups()
        if module_id in result:
            raise Unsupported('Duplicate Rspack module identity.')
        end = matches[index + 1].start() if index + 1 < len(matches) else len(asset)
        result[module_id] = (match.end(), asset[match.end():end], exports, loader)
    return result


def rspack_patches(source, header, base):
    candidates = []
    for name, entry in entries(header):
        if not re.fullmatch(r'webview/assets/async/[0-9]+\.[A-Za-z0-9_-]+\.js', name):
            continue
        asset = content(source, header, base, name)
        if GATE.encode() in asset:
            candidates.append((name, asset))
    if len(candidates) != 2:
        raise Unsupported('The reviewed two-chunk Rspack gate layout changed.')
    patches = []
    identities = set()
    page_count = search_count = 0
    for name, asset in candidates:
        if not re.search(rb'export const __rspack_esm_ids=\[[0-9]+\];', asset):
            raise Unsupported('The Rspack chunk identity changed.')
        modules = rspack_modules(asset)
        owners = [(key, value) for key, value in modules.items() if GATE.encode() in value[1]]
        if len(owners) != 1 or asset.count(GATE.encode()) != 1:
            raise Unsupported('The Rspack gate module is ambiguous.')
        module_id, (offset, body, exports, loader) = owners[0]
        definitions = list(re.finditer(rb'(?<![A-Za-z0-9_$])(' + IDENTIFIER
                                      + rb')="782640499"(?=[,;])', body))
        if len(definitions) != 1:
            raise Unsupported('The Rspack gate constant changed.')
        flag = definitions[0].group(1)
        identities.add((module_id, flag))
        tables = list(re.finditer(re.escape(loader) + rb'\.d\(' + re.escape(exports)
                                 + rb',\{\},\{([A-Za-z0-9_$:,]+)\}\)', body))
        if len(tables) != 1:
            raise Unsupported('The Rspack gate export changed.')
        fields = tables[0].group(1).split(b',')
        if any(field.count(b':') != 1 for field in fields):
            raise Unsupported('The Rspack export table changed.')
        exported = dict(field.split(b':') for field in fields)
        if (len(exported) != len(fields) or exported.get(b'K0') != flag
                or b'V4' not in exported or not re.search(
                    rb'(?<![A-Za-z0-9_$])' + re.escape(exported[b'V4'])
                    + rb'=\(0,' + IDENTIFIER + rb'\.un\)\(', body)):
            raise Unsupported('The Rspack gate/navigation exports changed.')
        if (b'settings.remoteConnections.tabs.accessOtherDevices' not in body
                or b'Control other devices' not in body or b'V4:' not in body):
            raise Unsupported('The Rspack navigation metadata changed.')
        navigation = list(re.finditer(
            rb'(?<![A-Za-z0-9_$])' + IDENTIFIER + rb'&&(!(' + IDENTIFIER
            + rb')\((' + IDENTIFIER + rb')\.P,' + re.escape(flag)
            + rb'\))&&' + IDENTIFIER + rb'\.push\(', body))
        if len(navigation) != 1:
            raise Unsupported('The Rspack navigation gate relationship changed.')
        nav = navigation[0]
        if b'({get:' + nav.group(2) + b'})=>' not in body:
            raise Unsupported('The Rspack navigation state getter changed.')
        if not re.search(re.escape(nav.group(3)) + rb'=' + re.escape(loader)
                         + rb'\("[A-Za-z0-9_$]+"\)', body):
            raise Unsupported('The Rspack gate reader import changed.')
        if not re.match(IDENTIFIER + rb'\("access-other-devices",', body[nav.end():]):
            raise Unsupported('The Rspack navigation destination changed.')
        # Replace the gate read, preserving the negation and the readiness check.
        spans = [(offset + nav.start(1) + 1, offset + nav.end(1))]
        consumers = 0
        for other_id, (start, consumer, _, consumer_loader) in modules.items():
            if other_id == module_id:
                continue
            imports = list(re.finditer(rb'(?<![A-Za-z0-9_$])(' + IDENTIFIER + rb')='
                                      + re.escape(consumer_loader) + rb'\("'
                                      + re.escape(module_id) + rb'"\)', consumer))
            for imported in imports:
                shared = re.escape(imported.group(1))
                reads = list(re.finditer(rb'(?<![A-Za-z0-9_$])(' + IDENTIFIER
                                        + rb')=(\(0,(' + IDENTIFIER + rb')\.Zj\)\('
                                        + shared + rb'\.K0\))', consumer))
                if reads:
                    if len(reads) != 1:
                        raise Unsupported('The Rspack page gate is ambiguous.')
                    read = reads[0]
                    if not re.search(re.escape(read.group(3)) + rb'='
                                     + re.escape(consumer_loader)
                                     + rb'\("[A-Za-z0-9_$]+"\)', consumer):
                        raise Unsupported('The Rspack page gate reader import changed.')
                    inversions = list(re.finditer(rb'(?<![A-Za-z0-9_$])(' + IDENTIFIER
                                                 + rb')=!' + re.escape(read.group(1))
                                                 + rb'(?=[,;])', consumer))
                    if len(inversions) != 1 or not re.search(
                            rb'showControlOtherDevices:' + re.escape(inversions[0].group(1))
                            + rb'(?=[,}])', consumer):
                        raise Unsupported('The Rspack page visibility relationship changed.')
                    spans.append((start + read.start(2), start + read.end(2)))
                    page_count += 1
                    consumers += 1
                elif re.search(rb'connections:\(\{get:(' + IDENTIFIER
                               + rb')\}\)=>\1\(' + shared + rb'\.V4\)', consumer):
                    search_count += 1
                    consumers += 1
                else:
                    raise Unsupported('An unreviewed Rspack gate consumer was found.')
        if consumers != 1:
            raise Unsupported('The Rspack gate consumer layout changed.')
        # The navigation predicate is shorter than MARKER; false is still padded.
        patches.append((name, asset, replace_spans(asset, spans, marker=b'!1')))
    if len(identities) != 1 or page_count != 1 or search_count != 1:
        raise Unsupported('The paired Rspack gate modules disagree.')
    return patches


def read_json(path, default=None):
    if not path.exists():
        return default
    if path.is_symlink():
        raise Unsupported('Unexpected state symbolic link.')
    return json.loads(path.read_text())


def patch_plan(source, header, raw_header, base):
    """Prepare and validate all changed bytes without writing files or state."""
    candidates = [(name, entry) for name, entry in entries(header)
                  if re.fullmatch(r'webview/assets/remote-connections-settings-[A-Za-z0-9_-]+\.js', name)]
    if len(candidates) > 1:
        raise Unsupported('The connection settings asset layout changed; the app was left untouched.')
    if candidates:
        asset_name, _ = candidates[0]
        asset = content(source, header, base, asset_name)
        patches = [(asset_name, asset, legacy_patch(asset))]
    else:
        patches = rspack_patches(source, header, base)
    patched_header = raw_header
    for asset_name, asset, patched_asset in patches:
        entry = node(header, asset_name)
        old_hash = hashlib.sha256(asset).hexdigest()
        new_hash = hashlib.sha256(patched_asset).hexdigest()
        integrity = entry.get('integrity', {})
        if (integrity.get('algorithm') != 'SHA256' or integrity.get('hash') != old_hash
                or integrity.get('blocks') != [old_hash]
                or len(asset) > integrity.get('blockSize', 0)
                or raw_header.count(old_hash.encode()) != 2):
            raise Unsupported('The target file integrity layout changed; the app was left untouched.')
        if len(patched_asset) != len(asset):
            raise Unsupported('The proposed patch would change archive offsets.')
        patched_header = patched_header.replace(old_hash.encode(), new_hash.encode())
    decoded = json.loads(patched_header)
    for asset_name, _, _ in patches:
        node(decoded, asset_name)['integrity'] = node(header, asset_name)['integrity']
    if decoded != header:
        raise Unsupported('The proposed patch would change unrelated archive metadata.')
    return patched_header, patches


def atomic_json(path, data):
    fd, name = tempfile.mkstemp(prefix='.state-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(name, 0o644)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def sync_directory(path):
    fd = os.open(path, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Repair:
    def __init__(self, source=SOURCE, state_dir=None, legacy_backup=None,
                 require_root=True, trusted_owner=None):
        self.source = Path(source)
        if not self.source.is_absolute() or '..' in self.source.parts or not self.source.name:
            raise ValueError('The source must be an absolute archive path without parent traversal.')
        self.state_parents = []
        if state_dir is None:
            if self.source == SOURCE:
                state_dir = STATE_DIR
            else:
                key = hashlib.sha256(os.fsencode(self.source)).hexdigest()
                state_dir = STATE_DIR / 'installations' / key
                self.state_parents = [STATE_DIR, STATE_DIR / 'installations']
        self.state_dir = Path(state_dir)
        self.backups = self.state_dir / 'backups'
        self.legacy_backup = (Path(legacy_backup) if legacy_backup is not None else
                              self.source.with_name(self.source.name
                                                    + '.before-devices-unhide-26.1027.30824'))
        self.require_root = require_root
        if trusted_owner is not None and (not isinstance(trusted_owner, int) or trusted_owner < 0):
            raise ValueError('The trusted owner must be a non-negative numeric UID.')
        self.trusted_owner = trusted_owner

    @contextlib.contextmanager
    def locked(self):
        if self.require_root and os.geteuid() != 0:
            raise RuntimeError('Administrator privileges are required.')
        for path in [*self.state_parents, self.state_dir, self.backups]:
            if path.is_symlink():
                raise Unsupported('Unexpected state directory symbolic link.')
            path.mkdir(mode=0o755, parents=True, exist_ok=True)
            if self.require_root and (path.stat().st_uid != 0 or path.stat().st_mode & 0o022):
                raise Unsupported('State directory permissions are unsafe.')
        lock = self.state_dir / 'repair.lock'
        fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'r+') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            yield

    def validate_source(self):
        if self.source.is_symlink() or not self.source.is_file():
            raise Unsupported('The installed app archive is missing or is a symbolic link.')
        metadata = self.source.stat()
        if not self.require_root:
            return
        if metadata.st_mode & 0o022:
            raise Unsupported('Unexpected app archive ownership or permissions.')
        if metadata.st_uid == 0 and self.source == SOURCE:
            return
        if metadata.st_uid != 0 and metadata.st_uid != self.trusted_owner:
            raise Unsupported('The app archive is not root-owned. Review its installation and '
                              'explicitly select --trusted-owner UID if appropriate.')
        # Trust is an administrator decision, never inferred from a user name or distro.
        for parent in self.source.absolute().parents:
            info = parent.lstat()
            if (not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, self.trusted_owner)
                    or info.st_mode & 0o022):
                raise Unsupported('The selected archive has an unsafe parent directory.')

    def read_state(self):
        state = read_json(self.state_dir / 'state.json', {})
        # Old Debian state did not store a source path; it belongs to SOURCE only.
        if state and state.get('source', str(SOURCE)) != str(self.source):
            raise Unsupported('The saved state belongs to a different application archive.')
        return state

    def record_result(self, result):
        result = dict(result, checked_at=now())
        atomic_json(self.state_dir / 'last-result.json', result)
        return result

    def backup(self, original, version, expected_hash):
        safe_version = re.sub(r'[^A-Za-z0-9_.+-]', '_', version)
        destination = self.backups / (safe_version + '-' + expected_hash[:16] + '.asar')
        private_copy = self.require_root and original.stat().st_uid != 0
        if destination.exists():
            if destination.is_symlink() or sha256(destination) != expected_hash:
                raise Unsupported('The existing original backup does not match.')
            if private_copy and (destination.stat().st_uid != 0
                                 or destination.stat().st_mode & 0o022):
                raise Unsupported('The existing original backup has unsafe ownership or permissions.')
            return destination
        if private_copy:
            # A hard link or a non-root-owned backup could be changed by the trusted UID.
            shutil.copy2(original, destination)
            os.chown(destination, 0, 0)
        else:
            try:
                os.link(original, destination)
            except OSError:
                shutil.copy2(original, destination)
        if sha256(destination) != expected_hash:
            destination.unlink(missing_ok=True)
            raise Unsupported('Original backup verification failed.')
        return destination

    def save_state(self, state):
        atomic_json(self.state_dir / 'state.json',
                    dict(state, source=str(self.source), installed_at=now()))
        # Keep the current original plus one previous original. Only our own backups are eligible.
        current = Path(state['backup'])
        others = sorted((p for p in self.backups.glob('*.asar') if p != current),
                        key=lambda p: p.stat().st_ctime_ns, reverse=True)
        for stale in others[1:]:
            stale.unlink()

    def inspect(self):
        """Read-only preflight; ensure() repeats the checks while holding its lock."""
        self.validate_source()
        original_hash = sha256(self.source)
        state = self.read_state()
        if original_hash == state.get('patched_sha256'):
            backup = Path(state['backup'])
            if (backup.parent != self.backups or backup.is_symlink()
                    or sha256(backup) != state['original_sha256']):
                raise Unsupported('The enabled patch has no verified recovery backup.')
            return {'status': 'already_enabled', 'version': state['version']}
        header, raw, base = archive(self.source)
        package = json.loads(content(self.source, header, base, 'package.json'))
        if package.get('name') != 'openai-codex-electron' or not isinstance(package.get('version'), str):
            raise Unsupported('The application identity changed.')
        if original_hash == LEGACY_PATCHED:
            if (self.legacy_backup.is_symlink() or not self.legacy_backup.is_file()
                    or sha256(self.legacy_backup) != LEGACY_ORIGINAL):
                raise Unsupported('The earlier verified original backup is unavailable.')
        else:
            patch_plan(self.source, header, raw, base)
        return {'status': 'compatible', 'version': package['version']}

    def ensure(self):
        with self.locked():
            if not self.source.exists():
                return self.record_result({'status': 'app_not_installed'})
            self.validate_source()
            source_metadata = self.source.stat()
            ownership = ({'original_uid': source_metadata.st_uid,
                          'original_gid': source_metadata.st_gid}
                         if self.require_root and source_metadata.st_uid != 0 else {})
            original_hash = sha256(self.source)
            state = self.read_state()
            if original_hash == state.get('patched_sha256'):
                return self.record_result({'status': 'already_enabled', 'version': state['version']})
            header, raw_header, base = archive(self.source)
            package = json.loads(content(self.source, header, base, 'package.json'))
            if package.get('name') != 'openai-codex-electron' or not isinstance(package.get('version'), str):
                raise Unsupported('The application identity changed.')
            version = package['version']
            if original_hash == LEGACY_PATCHED:
                if (self.legacy_backup.is_symlink() or not self.legacy_backup.is_file()
                        or sha256(self.legacy_backup) != LEGACY_ORIGINAL):
                    raise Unsupported('The earlier verified original backup is unavailable.')
                backup = self.backup(self.legacy_backup, version, LEGACY_ORIGINAL)
                self.save_state({'version': version, 'original_sha256': LEGACY_ORIGINAL,
                                 'patched_sha256': LEGACY_PATCHED, 'backup': str(backup),
                                 'kind': 'adopted_existing_patch', **ownership})
                return self.record_result({'status': 'adopted_existing_patch', 'version': version})
            patched_header, patches = patch_plan(self.source, header, raw_header, base)
            metadata = self.source.stat()
            fd, temporary_name = tempfile.mkstemp(prefix='.chatgpt-show-devices-', dir=self.source.parent)
            os.close(fd)
            temporary = Path(temporary_name)
            try:
                shutil.copy2(self.source, temporary)
                with temporary.open('r+b') as stream:
                    stream.seek(16)
                    stream.write(patched_header)
                    for asset_name, _, patched_asset in patches:
                        stream.seek(base + int(node(header, asset_name)['offset']))
                        stream.write(patched_asset)
                    stream.flush()
                    os.fsync(stream.fileno())
                if self.require_root:
                    os.chown(temporary, metadata.st_uid, metadata.st_gid)
                test_header, _, test_base = archive(temporary)
                for asset_name, _, patched_asset in patches:
                    if content(temporary, test_header, test_base, asset_name) != patched_asset:
                        raise Unsupported('Patched archive verification failed.')
                if temporary.stat().st_size != metadata.st_size or sha256(self.source) != original_hash:
                    raise Unsupported('The app changed during preparation; no changes made.')
                patched_hash = sha256(temporary)
                backup = self.backup(self.source, version, original_hash)
                new_state = {'version': version, 'original_sha256': original_hash,
                             'patched_sha256': patched_hash, 'backup': str(backup),
                             'kind': 'guarded_ui_patch', **ownership}
                if len(patches) == 1:
                    new_state['asset'] = patches[0][0]
                else:
                    new_state['assets'] = [name for name, _, _ in patches]
                # Save recovery metadata before the atomic replacement to survive interruption.
                self.save_state(new_state)
                os.replace(temporary, self.source)
                sync_directory(self.source.parent)
                return self.record_result({'status': 'patched', 'version': version,
                                           'restart_required': True})
            finally:
                temporary.unlink(missing_ok=True)

    def restore(self):
        with self.locked():
            state = self.read_state()
            if not state or not self.source.exists():
                return self.record_result({'status': 'nothing_to_restore'})
            self.validate_source()
            current = sha256(self.source)
            if current == state.get('original_sha256'):
                return self.record_result({'status': 'already_original'})
            if current != state.get('patched_sha256'):
                return self.record_result({'status': 'newer_app_left_untouched'})
            backup = Path(state['backup'])
            if backup.parent != self.backups or backup.is_symlink() or sha256(backup) != state['original_sha256']:
                raise Unsupported('The verified backup is missing or invalid.')
            fd, name = tempfile.mkstemp(prefix='.chatgpt-restore-devices-', dir=self.source.parent)
            os.close(fd)
            temporary = Path(name)
            try:
                shutil.copy2(backup, temporary)
                if sha256(temporary) != state['original_sha256']:
                    raise Unsupported('Restored archive verification failed.')
                if self.require_root and 'original_uid' in state:
                    os.chown(temporary, state['original_uid'], state['original_gid'])
                with temporary.open('rb') as stream:
                    os.fsync(stream.fileno())
                os.replace(temporary, self.source)
                sync_directory(self.source.parent)
                return self.record_result({'status': 'restored', 'restart_required': True})
            finally:
                temporary.unlink(missing_ok=True)

    def status(self):
        state = self.read_state()
        result = read_json(self.state_dir / 'last-result.json', {})
        current = sha256(self.source) if self.source.is_file() else None
        return {'enabled': bool(current and current == state.get('patched_sha256')),
                'source': str(self.source), 'state_dir': str(self.state_dir),
                'version': state.get('version'), 'backup': state.get('backup'),
                'last_result': result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--ensure', action='store_true')
    modes.add_argument('--restore', action='store_true')
    modes.add_argument('--status', action='store_true')
    parser.add_argument('--quiet', action='store_true')
    parser.add_argument('--source', type=Path, default=SOURCE, metavar='PATH',
                        help='Absolute app.asar path (default: %(default)s)')
    parser.add_argument('--trusted-owner', type=int, metavar='UID',
                        help='Explicitly trust this non-root installation owner (numeric UID)')
    args = parser.parse_args()
    if args.trusted_owner is not None and args.trusted_owner < 0:
        parser.error('--trusted-owner must be a non-negative numeric UID')
    try:
        repair = Repair(source=args.source, trusted_owner=args.trusted_owner)
    except ValueError as error:
        parser.error(str(error))
    try:
        result = repair.ensure() if args.ensure else repair.restore() if args.restore else repair.status()
    except Exception as error:
        result = {'status': 'skipped', 'reason': str(error), 'checked_at': now()}
        if os.geteuid() == 0:
            try:
                with repair.locked():
                    repair.record_result(result)
            except Exception:
                pass
        print(json.dumps(result, ensure_ascii=False), file=sys.stderr)
        return 1
    if not args.quiet or result.get('status') in ['patched', 'adopted_existing_patch', 'restored']:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
