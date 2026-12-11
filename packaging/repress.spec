# PyInstaller build of the Windows app (one folder; the installer packs it).
#   pyinstaller --noconfirm packaging/repress.spec
# Expects packaging/ffmpeg/ffmpeg.exe + ffprobe.exe and repress/weights/apollo.pt (see the workflow).
import os

from PyInstaller.utils.hooks import collect_data_files

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
PKG = os.path.join(ROOT, "repress")
FF = os.path.join(SPECPATH, "ffmpeg")

datas = [
    (os.path.join(PKG, "gui", "web"), os.path.join("repress", "gui", "web")),
    (os.path.join(PKG, "weights", "apollo.pt"), os.path.join("repress", "weights")),
    (os.path.join(ROOT, "LICENSE"), "."),
    (os.path.join(ROOT, "THIRD_PARTY.md"), "."),
    (os.path.join(FF, "LICENSE.txt"), "ffmpeg"),
] + collect_data_files("grooveclean") + collect_data_files("webview")

binaries = [(os.path.join(FF, "ffmpeg.exe"), "ffmpeg"), (os.path.join(FF, "ffprobe.exe"), "ffmpeg")]

a = Analysis(
    [os.path.join(SPECPATH, "launch.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=["repress.declick", "repress.denoise", "repress.hum", "repress.master",
                   "repress.upscale", "repress.apollo.model", "send2trash", "pyloudnorm"],
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "torchvision", "torchaudio",
              "torch.utils.tensorboard", "tensorboard", "pandas", "PIL"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Repress",
    console=False,
    icon=os.path.join(SPECPATH, "repress.ico"),
    version=os.path.join(SPECPATH, "version_info.txt") if os.path.exists(os.path.join(SPECPATH, "version_info.txt")) else None,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Repress", upx=False)
