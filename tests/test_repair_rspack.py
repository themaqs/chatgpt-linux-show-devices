"""Synthetic Rspack compatibility contract; no upstream application code or assets."""

import hashlib
import importlib.util
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    'repair', Path(__file__).resolve().parents[1] / 'src/repair.py')
repair = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repair)

PAGE_ASSET = 'webview/assets/async/110001.aaaaaaaaaa.js'
SEARCH_ASSET = 'webview/assets/async/220002.bbbbbbbbbb.js'
UNRELATED = b'const unchanged = "unrelated synthetic asset";'


def make_rspack_archive(path, broken=None):
    """Model the duplicated gate module and its page/search consumers independently."""
    gate_module = (
        'gAtE(e,t,n){var a=n("atom"),g=n("gate"),r=n("rout");'
        'let f="782640499",labels={otherDevices:{'
        'id:"settings.remoteConnections.tabs.accessOtherDevices",'
        'defaultMessage:"Control other devices"}},'
        'items=(0,a.un)(r.u,({get:e})=>{let ready=e(r.h9),out=[];'
        'ready&&!e(g.P,f)&&out.push(tab("access-other-devices",ready));'
        'return out});function tab(id,platform){return{'
        'id:`connections-${id}`,path:"/settings/connections/devices",'
        'title:labels.otherDevices}}n.d(t,{},{K0:f,V4:items})}'
    )
    page = (
        ',pAgE(e,t,n){var g=n("gate"),shared=n("gAtE"),view=n("view");'
        'function Settings(){let hidden=(0,g.Zj)(shared.K0),shown=!hidden;'
        'return view.render({showControlOtherDevices:shown})}'
        'n.d(t,{},{RemoteConnectionsSettings:Settings})}'
    )
    search = (
        ',sRch(e,t,n){var shared=n("gAtE");'
        'let sections={connections:({get:e})=>e(shared.V4)};'
        'n.d(t,{},{sections:sections})}'
    )
    page_module = gate_module
    search_module = gate_module
    if broken == 'page_visibility':
        page = page.replace('showControlOtherDevices:shown',
                            'showControlOtherDevices:unrelated')
    elif broken == 'search_gate':
        search_module = search_module.replace('!e(g.P,f)', '!e(g.P,otherGate)')
    elif broken == 'page_import':
        page = page.replace('shared=n("gAtE")', 'shared=n("else")')
    elif broken == 'navigation_export':
        search_module = search_module.replace('V4:items', 'V4:unrelated')
    elif broken == 'duplicate_gate_read':
        page = page.replace('shown=!hidden;', 'shown=!hidden,again=(0,g.Zj)(shared.K0);')
    elif broken == 'page_reader_import':
        page = page.replace('g=n("gate"),', '')
    elif broken == 'search_integrity':
        pass
    elif broken is not None:
        raise ValueError('Unknown synthetic layout variant: ' + broken)
    files = {
        'package.json': json.dumps({
            'name': 'openai-codex-electron', 'version': '26.1120.50957',
        }).encode(),
        PAGE_ASSET: ('export const __rspack_esm_ids=[110001];'
                     'export const __webpack_modules__={' + page_module + page + '};').encode(),
        SEARCH_ASSET: ('export const __rspack_esm_ids=[220002];'
                       'export const __webpack_modules__={' + search_module + search + '};').encode(),
        'unrelated.js': UNRELATED,
    }
    header = {'files': {}}
    offset = 0
    for name, data in files.items():
        directory = header
        for part in name.split('/')[:-1]:
            directory = directory['files'].setdefault(part, {'files': {}})
        digest = hashlib.sha256(data).hexdigest()
        directory['files'][name.split('/')[-1]] = {
            'size': len(data), 'offset': str(offset),
            'integrity': {'algorithm': 'SHA256', 'hash': digest,
                          'blockSize': 4194304, 'blocks': [digest]},
        }
        offset += len(data)
    if broken == 'search_integrity':
        repair.node(header, SEARCH_ASSET)['integrity']['hash'] = '0' * 64
    raw = json.dumps(header, separators=(',', ':')).encode()
    padded_length = (len(raw) + 3) // 4 * 4
    prefix = struct.pack('<4I', 4, 8 + padded_length, 4 + padded_length, len(raw))
    original = prefix + raw + b'\0' * (padded_length - len(raw)) + b''.join(files.values())
    path.write_bytes(original)
    return original, files


class RspackRepairTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'app.asar'
        self.helper = repair.Repair(self.source, self.root / 'state',
                                    self.root / 'legacy', require_root=False)

    def test_rspack_patch_both_chunks_and_exact_restore(self):
        original, files = make_rspack_archive(self.source)
        before, _, before_base = repair.archive(self.source)
        self.assertEqual(self.helper.ensure()['status'], 'patched')
        patched = self.source.read_bytes()
        self.assertEqual(len(patched), len(original))
        after, raw, base = repair.archive(self.source)
        self.assertEqual(base, before_base)
        for name in [PAGE_ASSET, SEARCH_ASSET]:
            data = repair.content(self.source, after, base, name)
            self.assertNotEqual(data, files[name])
            self.assertEqual(len(data), len(files[name]))
            self.assertNotIn(b'!e(g.P,f)', data)
            self.assertIn(b'ready&&', data)
            self.assertIn(b'out.push(tab("access-other-devices",ready))', data)
            digest = hashlib.sha256(data).hexdigest()
            entry = repair.node(after, name)
            self.assertEqual(entry['integrity']['hash'], digest)
            self.assertEqual(entry['integrity']['blocks'], [digest])
            self.assertEqual(raw.count(digest.encode()), 2)
            entry['integrity'] = repair.node(before, name)['integrity']
        page = repair.content(self.source, after, base, PAGE_ASSET)
        self.assertNotIn(b'(0,g.Zj)(shared.K0)', page)
        self.assertIn(b'shown=!hidden', page)
        self.assertIn(b'showControlOtherDevices:shown', page)
        self.assertEqual(after, before)
        self.assertEqual(repair.content(self.source, after, base, 'unrelated.js'), UNRELATED)
        state = json.loads((self.root / 'state/state.json').read_text())
        self.assertEqual(Path(state['backup']).read_bytes(), original)
        self.assertTrue(self.helper.status()['enabled'])
        self.assertEqual(self.helper.ensure()['status'], 'already_enabled')
        self.assertEqual(self.source.read_bytes(), patched)
        self.assertEqual(self.helper.restore()['status'], 'restored')
        self.assertEqual(self.source.read_bytes(), original)

    def test_rspack_incomplete_relationship_leaves_both_chunks_untouched(self):
        for broken in ['page_visibility', 'search_gate', 'page_import', 'search_integrity',
                       'navigation_export', 'duplicate_gate_read', 'page_reader_import']:
            with self.subTest(broken=broken):
                original, _ = make_rspack_archive(self.source, broken=broken)
                with self.assertRaises(repair.Unsupported):
                    self.helper.ensure()
                self.assertEqual(self.source.read_bytes(), original)
                self.assertFalse((self.root / 'state/state.json').exists())
                self.assertEqual(list((self.root / 'state/backups').glob('*.asar')), [])

    @unittest.skipUnless(shutil.which('node'), 'Node.js is required for synthetic JS evaluation')
    def test_rspack_runtime_visibility_preserves_readiness(self):
        _, files = make_rspack_archive(self.source)
        self.helper.ensure()
        header, _, base = repair.archive(self.source)
        chunks = []
        for name in [PAGE_ASSET, SEARCH_ASSET]:
            chunks.append({'original': files[name].decode(),
                           'patched': repair.content(self.source, header, base, name).decode()})
        # Evaluate only our synthetic modules with mocked gate/state dependencies.
        script = r'''
const fs = require('fs');
const assert = require('assert/strict');
const chunks = JSON.parse(fs.readFileSync(0, 'utf8'));
for (const chunk of chunks) {
  for (const ready of [false, true]) {
    for (const hidden of [false, true]) {
      for (const kind of ['original', 'patched']) {
        const modules = new Function(chunk[kind].replaceAll('export const ', 'const ')
          + ';return __webpack_modules__;')();
        const cache = {};
        const deps = {
          atom: {un: (_, compute) => compute({get: key => key === 'ready' ? ready : hidden})},
          gate: {P: 'gate', Zj: () => hidden},
          rout: {u: {}, h9: 'ready'},
          view: {render: props => props},
        };
        function load(id) {
          if (deps[id]) return deps[id];
          if (cache[id]) return cache[id];
          const exports = cache[id] = {};
          modules[id]({}, exports, load);
          return exports;
        }
        load.d = (exports, _, values) => Object.assign(exports, values);
        assert.equal(load('gAtE').K0, '782640499');
        assert.equal(load('gAtE').V4.length, ready && (kind === 'patched' || !hidden) ? 1 : 0);
        if (modules.pAgE) {
          assert.equal(load('pAgE').RemoteConnectionsSettings().showControlOtherDevices,
            kind === 'patched' || !hidden);
        } else {
          assert.deepEqual(load('sRch').sections.connections({get: value => value}),
            load('gAtE').V4);
        }
      }
    }
  }
}
'''
        subprocess.run([shutil.which('node'), '-e', script], input=json.dumps(chunks),
                       text=True, capture_output=True, check=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
