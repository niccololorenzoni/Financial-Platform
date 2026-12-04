# PyInstaller configuration of the desktop application: builds ONE file, dist/farsight.exe.
#
# Build it (from the project folder, with the .venv active, see docs/desktop.md):
#     pyinstaller app.spec
# The equivalent of "pyinstaller --onefile desktop.py", plus the files that PyInstaller
# cannot find by itself. A .spec file is Python code, read by PyInstaller.
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files

PROJECT = Path(SPECPATH)                        # folder of this file (given by PyInstaller)


def modules_in(folder):
    """Dotted names of the .py files of a folder: "src/providers" -> ["src.providers.yahoo", ...]."""
    package = folder.replace("/", ".")
    return [f"{package}.{file.stem}" for file in sorted((PROJECT / folder).glob("*.py"))
            if file.stem != "__init__"]


# 1) Files that are not Python code: (file or folder in the project, folder inside the exe)
datas = [
    ("assets", "assets"),                       # style.css, logo, icons (served by Dash)
    ("src/auth/templates", "src/auth/templates"),   # login pages
    ("src/auth/static", "src/auth/static"),     # login style and script
    ("data/platform.db", "data"),               # market database, copied at the first start
    ("seed", "seed"),                           # markets and securities (seed/*.csv)
]

# 2) Modules imported "by name" (importlib): PyInstaller cannot see them in the code.
#    The pages (src/modules) and the providers (src/providers) are found that way,
#    so every file of the two folders is listed here (a new page or provider: nothing to do).
hiddenimports = modules_in("src/modules") + modules_in("src/providers")

# 3) Libraries with their own data files (JavaScript of Dash, chart templates of Plotly)
dash_datas, dash_binaries, dash_hidden = collect_all("dash")
datas += dash_datas + collect_data_files("plotly")
hiddenimports += dash_hidden

a = Analysis(
    ["desktop.py"],                             # entry point of the desktop application
    pathex=[str(PROJECT)],
    binaries=dash_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["pytest", "tkinter", "matplotlib", "IPython", "notebook"],   # not used: lighter
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="farsight",                            # dist/farsight.exe
    icon="assets/farsight.ico",
    console=False,                              # a window application: no black terminal
    upx=False,                                  # compression often flagged by antivirus
)
