#!/usr/bin/env python3
"""Host regression fixtures. Run with EROFS_BIN pointing to erofs-utils 1.8.6."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import warnings
import zipfile

REPO = Path(__file__).resolve().parents[2]
TOOLS = REPO / 'tools'
EROFS = os.environ.get('EROFS_BIN')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(*args, **kwargs):
    return subprocess.run(args, text=True, capture_output=True, **kwargs)


class ReleaseMetadata(unittest.TestCase):
    def test_uses_all_v7_pins(self):
        workflow = (REPO / '.github/workflows/deathui-v7-system-components.yml').read_text()
        pins = workflow.split("          cat > v7-parts.sha256 <<'EOF'\n")[1].split('          EOF')[0]
        pins = ''.join(line.strip() + '\n' for line in pins.splitlines())
        start = workflow.index('          while read -r digest part; do')
        end = workflow.index('          test ! -e V7.zip', start)
        script = '\n'.join(line[10:] for line in workflow[start:end].splitlines())
        assets = [{'name': name, 'digest': 'sha256:' + digest}
                  for digest, name in (line.split() for line in pins.splitlines())]
        self.assertEqual(len(assets), 4)
        self.assertTrue(assets[2]['digest'].endswith('07f'))
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'v7-parts.sha256').write_text(pins)
            metadata = Path(tmp) / 'v7-release.json'
            for case, expected in ((assets, 0), (assets[:3], 1), (assets + assets[:1], 1),
                                   (assets[:2] + [assets[2] | {'digest': 'sha256:' + '0' * 64}] + assets[3:], 1)):
                metadata.write_text(json.dumps({'assets': case}))
                result = run('bash', '-euo', 'pipefail', '-c', script, cwd=tmp)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)


class DeviceHelpers(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = {**os.environ, 'PATH': f'{self.root}:{os.environ["PATH"]}',
                    'STATE': str(self.root / 'state'), 'WRITES': str(self.root / 'writes')}
        self.mock('id', 'echo 0')
        self.mock('getenforce', 'echo Enforcing')

    def mock(self, name, body):
        executable = self.root / name
        executable.write_text('#!/bin/sh\n' + body + '\n')
        executable.chmod(0o755)

    def test_hotspot(self):
        band = 'com.deathui.a55.wifi.band.resources'
        fallback = 'com.deathui.a55.wifi.wificond.fallback.resources'
        self.mock('getprop', 'echo "${WIFICOND:-running}"')
        self.mock('pm', 'echo package:/fixture/apk')
        self.mock('cmd', f'''case "$1:$2" in
  wifi:status) echo "${{WIFI:-Wifi is enabled}}" ;;
  wifi:get-country-code) echo "Wifi Country Code = $COUNTRY" ;;
  overlay:list)
      printf '%s %s\\n' "${{OVERLAY:-[x]}}" '{band}'
      state='[ ]'
      if test -f "$WRITES" && [ "$(tail -n 1 "$WRITES")" = enable ]; then state='[x]'; fi
      printf '%s %s\\n' "$state" '{fallback}' ;;
  overlay:lookup)
      case "$6" in
          *config_wificondMigrationEnabled)
              if [ "${{BLOCK_MIGRATION:-0}}" = 0 ] && test -f "$WRITES" && [ "$(tail -n 1 "$WRITES")" = enable ]; then
                  echo false
              else
                  echo true
              fi ;;
          *) echo "${{LOOKUP:-true}}" ;;
      esac ;;
  overlay:enable|overlay:disable) echo "$2" >> "$WRITES" ;;
esac''')
        self.mock('dumpsys', '''printf '%s\\n' 'CMD_UPDATE_AP_CAPABILITY SupportedChannelListIn5g=[36,40]'
case "$CAPABILITY" in
  empty) echo 'CMD_UPDATE_AP_CAPABILITY SupportedChannelListIn5g=[]' ;;
  missing) echo 'CMD_UPDATE_AP_CAPABILITY record without channel details' ;;
esac''')
        image = self.root / 'overlay.apk'
        image.touch()
        text = (TOOLS / 'wifi-overlay-test.sh').read_text()
        script = self.root / 'wifi.sh'
        script.write_text(re.sub(r'^IMAGE_OVERLAY=.*$', f'IMAGE_OVERLAY={image}', text, flags=re.M))
        good = {**self.env, 'COUNTRY': 'BR', 'CAPABILITY': 'empty'}
        for override in ({'COUNTRY': 'null'}, {'COUNTRY': '00'}, {'COUNTRY': 'ZZ'},
                         {'COUNTRY': 'UNKNOWN'}, {'COUNTRY': ''}, {'CAPABILITY': 'missing'},
                         {'CAPABILITY': 'populated'}, {'WIFICOND': 'stopped'}, {'WIFI': 'Wifi is disabled'},
                         {'OVERLAY': '[ ]'}, {'LOOKUP': 'false'}):
            with self.subTest(override=override):
                for force in ((), ('--force',)):
                    result = run('sh', script, 'fallback', 'on', *force, env=good | override)
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertFalse((self.root / 'writes').exists())
        enabled = run('sh', script, 'fallback', 'on', env=good)
        self.assertEqual(enabled.returncode, 0, enabled.stdout + enabled.stderr)
        self.assertEqual(run('sh', script, 'fallback', 'off', env=good | {'COUNTRY': ''}).returncode, 0)
        self.assertEqual((self.root / 'writes').read_text(), 'enable\ndisable\n')
        (self.root / 'writes').unlink()
        blocked = run('sh', script, 'fallback', 'on', env=good | {'BLOCK_MIGRATION': '1'})
        self.assertEqual(blocked.returncode, 1)
        self.assertIn('was reverted', blocked.stderr)
        self.assertEqual((self.root / 'writes').read_text(), 'enable\ndisable\n')

    def test_a2dp(self):
        prop = 'persist.bluetooth.a2dp_offload.disabled'
        self.mock('getprop', f'''case "${{1:-}}" in
  '') if [ -f "$STATE" ]; then printf '[{prop}]: [%s]\\n' "$(cat "$STATE")"; fi ;;
  ro.vendor.build.fingerprint) echo samsung/a55xnsxx/a55x:15/AP3A.240905.015.A2/A556EXXSABYI4:user/release-keys ;;
  ro.hdeath.rom.version) echo 1.0.6 ;;
  {prop}) if [ -f "$STATE" ]; then cat "$STATE"; fi ;;
esac''')
        self.mock('setprop', '''[ "${REJECT:-0}" = 0 ] || exit 1
printf '%s\\n' "$2" > "$STATE"
echo "$2" >> "$WRITES"''')
        backup = self.root / 'original'
        script = self.root / 'a2dp.sh'
        source = (TOOLS / 'test-byi4-a2dp-software.sh').read_text()
        script.write_text(re.sub(r'^state=.*$', f'state={backup}', source, flags=re.M))

        def command(*args, expected=0, **env):
            result = run('sh', script, *args, env=self.env | env)
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

        property_file = self.root / 'state'
        command('software', expected=1)
        self.assertFalse(backup.exists())
        command('software', '--allow-false-restore', expected=1, REJECT='1')
        self.assertEqual(backup.read_text(), 'absent\n')
        command('restore', '--allow-false-restore')
        self.assertFalse(property_file.exists())
        command('software', '--allow-false-restore')
        command('restore', expected=1)
        command('restore', '--allow-false-restore', expected=1, REJECT='1')
        self.assertTrue(backup.exists())
        command('restore', '--allow-false-restore')
        self.assertEqual(property_file.read_text(), 'false\n')
        command('software')
        self.assertEqual(backup.read_text(), 'false\n')
        command('restore')
        self.assertEqual(property_file.read_text(), 'false\n')
        backup.write_text('\n')
        command('restore', expected=1)
        command('restore', '--allow-false-restore')
        self.assertFalse(backup.exists())


@unittest.skipUnless(EROFS, 'set EROFS_BIN for the EROFS fixture')
class CameraFixture(unittest.TestCase):
    def test_camera_variants_and_invalid_archives(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = tmp / 'repo'
            tools = repo / 'tools'
            tools.mkdir(parents=True)
            (repo / 'inputs').symlink_to(REPO / 'inputs')
            for name in ('merge-system-ext.py', 'patch-byi4-camera.py', 'patch-byi4-video-hdr.py'):
                shutil.copyfile(TOOLS / name, tools / name)
            builder = runpy.run_path(str(TOOLS / 'build-1.0.6-camera-candidate.py'))
            hdr = runpy.run_path(str(TOOLS / 'patch-byi4-mfhdr.py'))
            stage = runpy.run_path(str(TOOLS / 'stage-1.0.6-camera.py'))

            def pin_script(name, **pins):
                script = (TOOLS / name).read_text()
                for constant, value in pins.items():
                    script, count = re.subn(rf"^{constant}\s*=\s*'[^']+'$", f"{constant} = '{value}'",
                                            script, flags=re.M)
                    self.assertEqual(count, 1)
                (tools / name).write_text(script)

            tag = hdr['TAG']
            floating = f'<root><{tag}>{hdr["EXPECTED"]}</{tag}></root>'.encode()
            normal = hdr['patch'](floating)
            isolated = normal.replace(b',localtm.samsung.v1_1', b'', 1)
            stock_lib = b'fixture stock library'
            mpbase = b'fixture mpbase'
            apk_file = tmp / 'camera.apk'
            with zipfile.ZipFile(apk_file, 'w') as archive:
                archive.writestr('lib/arm64-v8a/libmpbase.so', mpbase)
                archive.writestr('lib/arm64-v8a/libnode-jni.so', f'mfhdr _tag_ARC_HDR_Param_V2 {hdr["LIB"]}')
            pin_script('patch-byi4-mfhdr.py', APK_SHA=sha(apk_file.read_bytes()),
                       MP_SHA=sha(mpbase), LIB_SHA=sha(stock_lib))
            pin_script('stage-1.0.6-camera.py', FLOAT_SHA=sha(floating), OUT_SHA=sha(normal),
                       ISOLATION_SHA=sha(isolated))

            cam = (REPO / 'inputs/byi4-camera-feature.xml').read_bytes()
            uhd = (REPO / 'inputs/a55-camera-uhd60.xml').read_bytes()
            old_cam = runpy.run_path(str(tools / 'patch-byi4-camera.py'))['patch_image_config'](cam, uhd)
            gui, patched = b'fixture GUI', b'fixture EGL'
            (tools / 'patch-byi4-legacy-present-mode.py').write_text(f'def patch(data):\n    return {patched!r}\n')
            files = {builder['CAM']: cam, builder['FLOAT']: floating, builder['APK']: apk_file.read_bytes(),
                     builder['PROP']: b'ro.hdeath.rom.version=1.0.4\n', builder['GUI']: gui}
            for path in re.findall(r"(/[\w.\-/]+\.(?:apk|jar|so))", (TOOLS / 'build-1.0.6-camera-candidate.py').read_text()):
                files.setdefault(path, b'protected')
            del files[builder['LIB']]
            siblings = ('/system/lib64/libhdr.fixture.arcsoft.so', '/system/lib64/libhdr.other.arcsoft.so')
            image_tar = tmp / 'root.tar'
            with tarfile.open(image_tar, 'w', format=tarfile.PAX_FORMAT) as archive:
                for path in siblings:
                    files[path] = b'metadata template'
                for path, data in files.items():
                    info = tarfile.TarInfo('.' + path)
                    info.mode, info.size = 0o644, len(data)
                    if path in siblings:
                        info.pax_headers['SCHILY.xattr.security.selinux'] = 'u:object_r:system_file:s0'
                    archive.addfile(info, io.BytesIO(data))
            source = tmp / 'base.img'
            result = run(Path(EROFS) / 'mkfs.erofs', '--tar=f', source, image_tar)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            pin_script('build-1.0.6-camera-candidate.py', BASE=sha(source.read_bytes()),
                       GUI_SHA=sha(gui), GUI_PATCH_SHA=sha(patched))

            for name, data in (('camera.xml', old_cam), ('floating.xml', floating), ('stock.so', stock_lib)):
                (tmp / name).write_bytes(data)
            out = tmp / 'staged'
            result = run(sys.executable, tools / 'stage-1.0.6-camera.py', tmp / 'camera.xml',
                         tmp / 'floating.xml', apk_file, tmp / 'stock.so', out, '--isolate-localtm')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual((out / stage['FLOAT']).read_bytes(), normal)
            self.assertEqual((out / stage['ISOLATION']).read_bytes(), isolated)
            staged = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob('*') if p.is_file()}

            def build(name, contents, options=(), duplicate=False, error=None):
                archive_path = tmp / f'{name}.zip'
                with zipfile.ZipFile(archive_path, 'w') as archive:
                    for path, data in contents.items():
                        archive.writestr(path, data)
                    if duplicate:
                        with warnings.catch_warnings():
                            warnings.simplefilter('ignore', UserWarning)
                            archive.writestr(stage['FLOAT'], isolated)
                output = tmp / f'{name}.img'
                incremental = '--consume-base' in options
                build_source = source
                if incremental:
                    build_source = tmp / f'{name}-disposable.img'
                    shutil.copyfile(source, build_source)
                result = run(sys.executable, tools / 'build-1.0.6-camera-candidate.py', build_source, archive_path,
                             output, '--repo', repo, '--erofs', EROFS, *options)
                if error:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(error, result.stderr)
                    self.assertFalse(output.exists())
                    self.assertFalse(output.with_suffix('.img.manifest.json').exists())
                    return None
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                manifest = json.loads(output.with_suffix('.img.manifest.json').read_text())
                self.assertEqual(sha(output.read_bytes()), manifest['image_sha256'])
                self.assertEqual(manifest['build_method'], 'incremental' if incremental else 'full-repack')
                self.assertEqual(build_source.exists(), not incremental)
                return manifest['changes']

            baseline_changes = {builder[name] for name in ('CAM', 'FLOAT', 'LIB', 'PROP')}
            camera_changes = build('camera', staged)
            self.assertEqual(set(camera_changes), baseline_changes)
            self.assertEqual(build('camera-incremental', staged, ('--consume-base',)), camera_changes)
            self.assertEqual(set(build('egl', staged, ('--legacy-egl-experimental',))), baseline_changes | {builder['GUI']})
            isolation_changes = build('localtm', staged, ('--localtm-isolation',))
            self.assertEqual(build('localtm-incremental', staged, ('--consume-base', '--localtm-isolation')),
                             isolation_changes)
            self.assertEqual(isolation_changes[builder['FLOAT']]['after']['sha256'], sha(isolated))
            self.assertEqual(isolation_changes[builder['LIB']]['after']['xattrs']['SCHILY.xattr.security.selinux'],
                             'u:object_r:system_file:s0')
            build('both', staged, ('--legacy-egl-experimental', '--localtm-isolation'), error='separately')
            build('duplicate', staged, duplicate=True, error='Duplicate candidate')
            build('wrong-xml', staged | {stage['FLOAT']: isolated}, error='Candidate content mismatch')
            build('invalid-manifest', staged | {'manifest.json': b'{"changes": {}}'}, error='Candidate manifest')
            build('invalid-sums', staged | {'SHA256SUMS': b''}, error='Candidate SHA256SUMS')
            build('invalid-incremental', staged | {'SHA256SUMS': b''}, ('--consume-base',),
                  error='Candidate SHA256SUMS')
            self.assertTrue((tmp / 'invalid-incremental-disposable.img').exists())
            without_isolation = {p: data for p, data in staged.items() if p != stage['ISOLATION']}
            build('missing-isolation', without_isolation, ('--localtm-isolation',), error=stage['ISOLATION'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
