#!/usr/bin/env python3
"""Portable KiCad review runner: native kicad-cli checks, optional KiCad Monkey bundle, parity and intent.

Standard library only. Works from any location: the project root is the git top level of the schematic
(or its directory); evidence goes to --out-dir, $ECAD_REVIEW_DIR or <project>/.artifacts/ecad.
"""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
FIXTURE = SKILL_DIR / 'assets' / 'fixtures' / 'rdiv'


def executable(env, candidates):
    override = os.environ.get(env)
    if override:
        return shutil.which(override)
    return next((found for c in candidates if (found := shutil.which(str(c)))), None)


def project_root(start):
    """Git top level containing start, else start itself."""
    start = Path(start).resolve()
    try:
        p = subprocess.run(['git', '-C', str(start), 'rev-parse', '--show-toplevel'], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, text=True, timeout=30, check=False)
        if p.returncode == 0 and p.stdout.strip():
            return Path(p.stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        pass
    return start


def discover(root):
    return {
        'native': executable('KICAD_CLI', ['kicad-cli', '/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli',
                                           'C:/Program Files/KiCad/10.0/bin/kicad-cli.exe']),
        'monkey': executable('KCR_CLI', [root / '.venv-ecad/bin/kcr', root / '.venv-ecad/Scripts/kcr.exe', 'kcr']),
    }


def evidence_dir(root, override=None):
    """Base directory for runs; marked ignored so no repository needs a rule for it."""
    base = Path(override or os.environ.get('ECAD_REVIEW_DIR') or root / '.artifacts' / 'ecad').resolve()
    base.mkdir(parents=True, exist_ok=True)
    ignore = base / '.gitignore'
    if not ignore.exists():
        ignore.write_text('*\n', encoding='utf-8')
    return base


def run(name, args, out, expected=(), cwd=None):
    argv = [str(x) for x in args]
    try:
        p = subprocess.run(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors='replace', timeout=300, check=False)
        output, rc = p.stdout, p.returncode
    except (OSError, subprocess.TimeoutExpired) as exc:
        output, rc = str(exc), 1
    (out / (name + '.log')).write_text(output, encoding='utf-8')
    missing = [str(x.relative_to(out)) for x in expected if not x.is_file()]
    return {'name': name, 'argv': argv, 'returncode': rc, 'missing': missing,
            'status': 'PASS' if rc == 0 and not missing else 'FAIL'}


def native_groups(xml_path):
    """Terminal groups {(ref, pin), ...} per net from a kicadxml netlist."""
    root = ET.parse(xml_path).getroot()
    return {frozenset((n.get('ref'), n.get('pin')) for n in net.iter('node')) for net in root.iter('net')}


def monkey_groups(json_path):
    """Terminal groups per net from a Monkey source_documents/*_netlist.json."""
    nets = json.loads(Path(json_path).read_text(encoding='utf-8'))['nets']
    return {frozenset((t['designator'], str(t['pin'])) for t in n['terminals']) for n in nets}


def parity(native_xml, monkey_json):
    """Compare terminal sets, not net names (auto names differ between tools)."""
    a, b = native_groups(native_xml), monkey_groups(monkey_json)
    fmt = lambda groups: sorted(sorted('%s.%s' % t for t in g) for g in groups)
    only_native, only_monkey = fmt(a - b), fmt(b - a)
    return {'name': 'parity', 'status': 'PASS' if a == b else 'FAIL', 'nets': len(a),
            'only_native': only_native, 'only_monkey': only_monkey}


def intent(native_xml, expected_json):
    """Compare native terminal groups with an approved intent file {"nets": {name: ["REF.PIN", ...]}}."""
    nets = json.loads(Path(expected_json).read_text(encoding='utf-8'))['nets']
    want = {frozenset(tuple(t.rsplit('.', 1)) for t in terms) for terms in nets.values()}
    have = native_groups(native_xml)
    fmt = lambda groups: sorted(sorted('%s.%s' % t for t in g) for g in groups)
    return {'name': 'intent', 'status': 'PASS' if want == have else 'FAIL', 'source': str(expected_json),
            'only_native': fmt(have - want), 'only_expected': fmt(want - have)}


def review(schematic, out, found, layout=False, native_only=False, expect=None):
    native, monkey = found['native'], found['monkey']
    board = schematic.with_suffix('.kicad_pcb')
    project = schematic.with_suffix('.kicad_pro')
    steps = []
    def add(name, args, expected=()):
        steps.append(run(name, args, out, expected, cwd=schematic.parent))
    def mark(name, status, reason):
        steps.append({'name': name, 'status': status, 'reason': reason})
    if not native:
        mark('native', 'FAIL', 'kicad-cli not found; see setup guide')
    else:
        add('native-version', [native, 'version'])
        erc, net, bom = (out / n for n in ('erc.json', 'netlist.xml', 'bom.csv'))
        svg = out / 'schematics'
        svg.mkdir()
        add('erc', [native, 'sch', 'erc', '--format', 'json', '--severity-all',
                    '--exit-code-violations', '-o', erc, schematic], [erc])
        add('netlist', [native, 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o', net, schematic], [net])
        add('bom', [native, 'sch', 'export', 'bom', '-o', bom, schematic], [bom])
        add('svg', [native, 'sch', 'export', 'svg', '-o', str(svg) + os.sep, schematic])
        if not any(svg.glob('*.svg')):
            steps[-1].update(status='FAIL', missing=['schematics/*.svg'])
        if expect:
            try:
                steps.append(intent(net, expect))
            except (OSError, ValueError, KeyError, ET.ParseError) as exc:
                mark('intent', 'FAIL', 'cannot compare intent: %s' % exc)
        if layout:
            if not board.is_file():
                mark('drc', 'FAIL', 'same-name PCB not found')
            else:
                drc = out / 'drc.json'
                add('drc', [native, 'pcb', 'drc', '--format', 'json', '--severity-all',
                            '--schematic-parity', '--exit-code-violations', '-o', drc, board], [drc])
        else:
            mark('drc', 'SKIP', 'schematic-only run; use --layout')
    if native_only:
        mark('monkey', 'SKIP', '--native-only requested')
    elif not monkey:
        mark('monkey', 'FAIL', 'kcr not found; see setup guide')
    else:
        add('monkey-version', [monkey, '--version'])
        bundle = out / 'monkey'
        cmd = [monkey, 'design', project if project.is_file() else schematic,
               '--include-source-docs', '-o', bundle]
        if layout and board.is_file():
            cmd += ['--doc', board]
        add('monkey', cmd, [bundle / n for n in ('design_review_manifest.json',
            'design_review_report.json', 'compilation.json', 'review_summary.json')])
        net = out / 'netlist.xml'
        mj = sorted(bundle.glob('source_documents/*_netlist.json'))
        if not native or not net.is_file() or len(mj) != 1:
            mark('parity', 'FAIL', 'needs native netlist.xml and exactly one Monkey *_netlist.json')
        else:
            try:
                steps.append(parity(net, mj[0]))
            except (OSError, ValueError, KeyError, ET.ParseError) as exc:
                mark('parity', 'FAIL', 'unreadable netlist: %s' % exc)
    status = 'FAIL' if any(s['status'] == 'FAIL' for s in steps) else 'PASS'
    (out / 'status.json').write_text(json.dumps({'status': status, 'source': str(schematic),
        'layout_requested': layout, 'native_only': native_only, 'expect': str(expect) if expect else None, 'steps': steps,
        'qualification': 'Parity means native and Monkey agree, not that the design is right; intent compares with an approved file. Electrical review still required.'},
        indent=2) + '\n', encoding='utf-8')
    print(status, out)
    return int(status != 'PASS')


XML = '''<export><nets>
<net code="1" name="/MID"><node ref="R1" pin="2"/><node ref="R2" pin="1"/></net>
<net code="2" name="unconnected-(R2-Pad2)"><node ref="R2" pin="2"/></net>
</nets></export>'''


class WrapperTests(unittest.TestCase):
    def test_parity(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'n.xml').write_text(XML)
            nets = [{'name': 'MID', 'terminals': [{'designator': 'R1', 'pin': '2'}, {'designator': 'R2', 'pin': '1'}]},
                    {'name': 'N$1', 'terminals': [{'designator': 'R2', 'pin': '2'}]}]
            (root / 'ok.json').write_text(json.dumps({'nets': nets}))
            self.assertEqual(parity(root / 'n.xml', root / 'ok.json')['status'], 'PASS')
            nets[0]['terminals'][1]['pin'] = '2'
            nets[1]['terminals'][0]['pin'] = '1'
            (root / 'bad.json').write_text(json.dumps({'nets': nets}))
            r = parity(root / 'n.xml', root / 'bad.json')
            self.assertEqual(r['status'], 'FAIL')
            self.assertEqual(r['only_native'], [['R1.2', 'R2.1'], ['R2.2']])

    def test_evidence_dir_and_root(self):
        with tempfile.TemporaryDirectory() as d:
            base = evidence_dir(Path(d), Path(d) / 'ev')
            self.assertEqual((base / '.gitignore').read_text(), '*\n')
            self.assertTrue(project_root(Path(d)).is_dir())
            self.assertTrue((FIXTURE / 'rdiv.kicad_sch').is_file())

    def test_intent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'n.xml').write_text(XML)
            (root / 'ok.json').write_text(json.dumps({'nets': {'MID': ['R1.2', 'R2.1'], 'NC': ['R2.2']}}))
            self.assertEqual(intent(root / 'n.xml', root / 'ok.json')['status'], 'PASS')
            (root / 'bad.json').write_text(json.dumps({'nets': {'MID': ['R1.2', 'R2.2'], 'NC': ['R2.1']}}))
            r = intent(root / 'n.xml', root / 'bad.json')
            self.assertEqual((r['status'], r['only_expected']), ('FAIL', [['R1.2', 'R2.2'], ['R2.1']]))

    def setUp(self):
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

    def test_missing_tools(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(review(root / 'test.kicad_sch', root, {'native': None, 'monkey': None}), 1)
            self.assertEqual(json.loads((root / 'status.json').read_text())['status'], 'FAIL')

    def test_command_exit_and_missing_report(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(run('bad', [sys.executable, '-c', 'raise SystemExit(5)'], root)['returncode'], 5)
            self.assertEqual(run('missing', [sys.executable, '-c', 'pass'], root, [root / 'absent'])['status'], 'FAIL')
            self.assertEqual(run('ok', [sys.executable, '-c', 'print("ok")'], root)['status'], 'PASS')

    def test_schematic_and_missing_board(self):
        def fake_run(name, args, out, expected=(), cwd=None):
            for p in expected:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.touch()
            if name == 'svg':
                (out / 'schematics/test.svg').touch()
            return {'name': name, 'status': 'PASS'}
        for layout, expected_rc in [(False, 0), (True, 1)]:
            with tempfile.TemporaryDirectory() as d, patch(__name__ + '.run', side_effect=fake_run):
                root = Path(d)
                self.assertEqual(review(root / 'test.kicad_sch', root, {'native': 'fake', 'monkey': None},
                                        layout=layout, native_only=True), expected_rc)
                report = json.loads((root / 'status.json').read_text())
                self.assertIn({'name': 'monkey', 'status': 'SKIP', 'reason': '--native-only requested'}, report['steps'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('schematic', nargs='?', type=Path)
    p.add_argument('--layout', action='store_true')
    p.add_argument('--native-only', action='store_true')
    p.add_argument('--expect', type=Path, help='approved intent JSON {"nets": {name: ["REF.PIN", ...]}}')
    p.add_argument('--out-dir', type=Path, help='evidence base directory (default $ECAD_REVIEW_DIR or <project>/.artifacts/ecad)')
    p.add_argument('--doctor', action='store_true', help='find kicad-cli and kcr and print their versions')
    p.add_argument('--selftest', action='store_true', help='unit tests of this script; no KiCad needed')
    p.add_argument('--qualify', action='store_true', help='full run on the bundled fixture with its intent file')
    a = p.parse_args()
    if a.qualify:
        a.schematic, a.expect = FIXTURE / 'rdiv.kicad_sch', FIXTURE / 'rdiv.expected.json'
    if a.selftest:
        return 0 if unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(WrapperTests)).wasSuccessful() else 1
    found = discover(project_root(a.schematic.parent if a.schematic else Path.cwd()))
    if a.doctor:
        rc = 0
        for key, path in found.items():
            if key == 'monkey' and a.native_only:
                print('monkey: SKIP (--native-only)')
                continue
            if not path:
                print(key + ': MISSING')
                rc = 1
                continue
            print(key + ': ' + path, flush=True)
            try:
                rc |= int(subprocess.run([path, 'version' if key == 'native' else '--version'],
                                         timeout=30, check=False).returncode != 0)
            except (OSError, subprocess.TimeoutExpired) as exc:
                print(exc)
                rc = 1
        return rc
    if not a.schematic:
        p.error('provide a root .kicad_sch or use --doctor/--selftest/--qualify')
    sch = a.schematic.resolve()
    if sch.suffix != '.kicad_sch' or not sch.is_file():
        p.error('root schematic must be an existing .kicad_sch')
    base = evidence_dir(project_root(Path.cwd()) if a.qualify else project_root(sch.parent), a.out_dir)
    out = Path(tempfile.mkdtemp(prefix=sch.stem + '-', dir=base))
    if a.expect and not a.expect.is_file():
        p.error('--expect file not found')
    return review(sch, out, found, a.layout, a.native_only, a.expect.resolve() if a.expect else None)


if __name__ == '__main__':
    sys.exit(main())
