# PyInstaller build recipe:  pyinstaller packaging/formcoach.spec --noconfirm
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).parent
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "formcoach/__init__.py").read_text()).group(1)
MODEL = ROOT / "packaging/models/pose_landmarker_full.task"
if not MODEL.exists():
    raise SystemExit("Run  python packaging/fetch_model.py  first")
ICON = str(ROOT / "packaging/icon.png")

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(ROOT)],
    datas=[(str(MODEL), "models")] + collect_data_files("mediapipe"),
    # MediaPipe loads its native library by path, which PyInstaller cannot see by itself
    binaries=collect_dynamic_libs("mediapipe"),
    hiddenimports=["mediapipe.tasks.c"] + collect_submodules("pyttsx3"),
    excludes=["tkinter", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="FormCoach", icon=ICON, console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="FormCoach")
if sys.platform == "darwin":
    app = BUNDLE(
        coll, name="FormCoach.app", icon=ICON, bundle_identifier="io.github.ltsz16.formcoach", version=VERSION,
        info_plist={
            "NSCameraUsageDescription": "FormCoach watches your lifts through the cameras. Video stays on this Mac.",
            "NSHighResolutionCapable": True,
        },
    )
