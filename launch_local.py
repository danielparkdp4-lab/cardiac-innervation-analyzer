"""Bootstrap a private, loopback-only local Streamlit session.

Run with a supported 64-bit Python. First launch installs the existing project's
requirements into .venv; subsequent launches reuse that environment.
"""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent
SUPPORTED = ((3, 11), (3, 12), (3, 13))


def supported_python():
    return sys.version_info[:2] in SUPPORTED and struct.calcsize('P') == 8


def venv_python(root):
    return root / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def run_checked(args, **kwargs):
    subprocess.run([str(arg) for arg in args], cwd=ROOT, check=True, **kwargs)


def setup_environment():
    env_dir = ROOT / '.venv'
    interpreter = venv_python(env_dir)
    if not interpreter.is_file():
        print('Creating an isolated Python environment...', flush=True)
        venv.EnvBuilder(with_pip=True).create(env_dir)
    # Check the interpreter actually used, not just the bootstrap interpreter.
    run_checked([interpreter, '-c', 'import sys,struct; assert sys.version_info[:2] in ((3,11),(3,12),(3,13)) and struct.calcsize("P")==8, "Unsupported virtual environment Python"'])
    requirements = ROOT / 'requirements.txt'
    fingerprint = hashlib.sha256(requirements.read_bytes()).hexdigest()
    stamp = env_dir / '.cardiac_requirements_sha256'
    previous = stamp.read_text(encoding='ascii').strip() if stamp.is_file() else ''
    if previous != fingerprint:
        print('Installing research software dependencies into .venv. Internet access is needed for this first setup.', flush=True)
        run_checked([interpreter, '-m', 'pip', 'install', '--disable-pip-version-check', '--only-binary=:all:', '-r', requirements])
        run_checked([interpreter, '-m', 'pip', 'check'])
        run_checked([interpreter, '-c', 'import streamlit, numpy, pandas, cv2, PIL, numba, psutil'])
        with (env_dir / 'installed_versions.txt').open('w', encoding='utf-8') as out:
            run_checked([interpreter, '-m', 'pip', 'freeze'], stdout=out)
        stamp.write_text(fingerprint + '\n', encoding='ascii')
    else:
        # Detect missing packages without contacting the network.
        run_checked([interpreter, '-m', 'pip', 'check'])
        run_checked([interpreter, '-c', 'import streamlit, numpy, pandas, cv2, PIL, numba, psutil'])
    return interpreter


def launch_command(interpreter):
    return [str(interpreter), '-m', 'streamlit', 'run', str(ROOT / 'app.py'),
            '--server.address=127.0.0.1', '--server.headless=false',
            '--browser.gatherUsageStats=false',
            '--server.maxUploadSize=512', '--server.maxMessageSize=512']


def main():
    if not supported_python():
        print('Install 64-bit Python 3.12 (recommended) from https://www.python.org/downloads/ and run the launcher again. Python 3.11–3.13 are accepted.', file=sys.stderr)
        return 1
    try:
        interpreter = setup_environment()
        env = os.environ.copy()
        env['CARDIAC_LOCAL_MODE'] = '1'
        # Avoid carrying a web deployment's environment overrides into the local app.
        for name in ('MAX_UPLOAD_MB', 'MAX_IMAGE_PIXELS', 'MAX_PREVIEW_PIXELS',
                     'MAX_STACK_FRAMES', 'MEMORY_RESERVE_MB', 'ESTIMATED_BYTES_PER_PIXEL'):
            env.pop(name, None)
        print('\nStarting Cardiac Innervation Analyzer — Local Edition.', flush=True)
        print('Open the Local URL shown below if your browser does not open. Keep this window open; Ctrl+C stops the app.', flush=True)
        return subprocess.call(launch_command(interpreter), cwd=ROOT, env=env)
    except KeyboardInterrupt:
        print('\nAnalyzer stopped.')
        return 0
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        print(f'\nSetup or launch failed: {exc}', file=sys.stderr)
        print('Check the error above and LOCAL_SETUP.md. If the virtual environment is damaged, close the app, delete only .venv, and rerun the launcher.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
