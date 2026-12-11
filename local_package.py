"""Build a small downloadable source package from an explicit file allowlist.

No uploaded images, private files, virtual environment or results are included.
The hosted download follows the currently deployed source, not a stale ZIP.
"""
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import stat

ROOT = Path(__file__).resolve().parent
PACKAGE_NAME = 'cardiac_v7_8_web_and_local_edition.zip'
SOURCE_FILES = (
    'app.py', 'analysis.py', 'auto_roi.py', 'large_image.py',
    'resource_guard.py', 'roi_editor_component.py', 'rolling_ball_imagej.py',
    'roi_editor/index.html', 'requirements.txt', 'launch_local.py',
    'Start_Analyzer_Windows.bat', 'Start_Analyzer_macOS.command',
    'Start_Analyzer_Linux.sh', 'LOCAL_SETUP.md', 'README.md', 'local_package.py',
)
EXECUTABLES = {'Start_Analyzer_macOS.command', 'Start_Analyzer_Linux.sh'}


def build_local_zip(root=ROOT):
    root = Path(root)
    buffer = BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_DEFLATED) as archive:
        for name in SOURCE_FILES:
            info = ZipInfo(name)
            info.compress_type = ZIP_DEFLATED
            info.create_system = 3  # Unix permissions preserved in ZIP even on Windows.
            mode = 0o755 if name in EXECUTABLES else 0o644
            info.external_attr = (stat.S_IFREG | mode) << 16
            archive.writestr(info, (root / name).read_bytes())
    return buffer.getvalue()


if __name__ == '__main__':
    # Optional maintainer command to create exactly the same ZIP offered online.
    output = ROOT / PACKAGE_NAME
    output.write_bytes(build_local_zip())
    print(output)
