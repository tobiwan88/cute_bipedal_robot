#!/usr/bin/env python3
"""Local, provider-independent KiCad and Monkey evidence runner."""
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
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def executable(env, candidates):
    override = os.environ.get(env)
    if override:
        return shutil.which(override)
    return next((found for c in candidates if (found := shutil.which(str(c)))), None)


def discover():
    return {
        'native': executable('KICAD_CLI', ['kicad-cli', '/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli']),
        'monkey': executable('KCR_CLI', [ROOT / '.venv-ecad/bin/kcr', ROOT / '.venv-ecad/Scripts/kcr.exe', 'kcr']),
    }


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


def review(schematic, out, found, layout=False, native_only=False):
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
    status = 'FAIL' if any(s['status'] == 'FAIL' for s in steps) else 'PASS'
    (out / 'status.json').write_text(json.dumps({'status': status, 'source': str(schematic),
        'layout_requested': layout, 'native_only': native_only, 'steps': steps,
        'qualification': 'Command success only; independent connectivity and electrical qualification required.'},
        indent=2) + '\n', encoding='utf-8')
    print(status, out)
    return int(status != 'PASS')


class WrapperTests(unittest.TestCase):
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
    p.add_argument('--doctor', action='store_true')
    p.add_argument('--selftest', action='store_true')
    a = p.parse_args()
    if a.selftest:
        return 0 if unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(WrapperTests)).wasSuccessful() else 1
    found = discover()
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
        p.error('provide a root .kicad_sch or use --doctor/--selftest')
    sch = a.schematic.resolve()
    if sch.suffix != '.kicad_sch' or not sch.is_file():
        p.error('root schematic must be an existing .kicad_sch')
    base = ROOT / '.artifacts/ecad'
    base.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix=sch.stem + '-', dir=base))
    return review(sch, out, found, a.layout, a.native_only)


if __name__ == '__main__':
    sys.exit(main())
