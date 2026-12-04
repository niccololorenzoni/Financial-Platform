"""Entry point of the DESKTOP application (the one packaged as farsight.exe).

It shows the SAME Dash app of main.py inside a desktop window (PySide6 + Qt WebEngine,
a browser engine without address bar): web and desktop share 100% of the logic,
of the interface and of the login.

    1. a small "loading" window appears at once (the app needs a few seconds to start);
    2. the Dash app is built (import main) and its web server starts in a background
       thread, on a free port of this PC only (127.0.0.1: not reachable from outside);
    3. the main window opens on that address; closing it stops the server.

Run it from the project folder with:  python desktop.py
Build the .exe with:                  pyinstaller app.spec   (see docs/desktop.md)
"""
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QUrl
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMainWindow, QSplashScreen

# Inside the .exe the files of the project are unpacked in a temporary folder (sys._MEIPASS).
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ICON = BUNDLE_DIR / "assets" / "farsight.ico"
LOGO = BUNDLE_DIR / "assets" / "farsight_logo.png"


def log_to_file() -> None:
    """The .exe has no console: Python's output goes to a log file in the user folder.

    Without this, a library that prints something would crash the app (stdout is None).
    """
    if sys.stdout is not None and sys.stderr is not None:
        return
    folder = Path.home() / ".financial_platform"
    folder.mkdir(parents=True, exist_ok=True)
    log = open(folder / "farsight.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log


def start_server(flask_server):
    """Start the web server in a background thread and return it (it knows its port)."""
    from werkzeug.serving import make_server   # werkzeug comes with Flask/Dash

    server = make_server("127.0.0.1", 0, flask_server, threaded=True)   # 0 = any free port
    threading.Thread(target=server.serve_forever, name="web-server", daemon=True).start()
    return server


def save_downloads(view: QWebEngineView) -> None:
    """The CSV buttons of the pages: save the files in the Downloads folder of the user."""
    folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)

    def accept(download):
        download.setDownloadDirectory(folder)
        download.accept()

    view.page().profile().downloadRequested.connect(accept)


def main() -> None:
    log_to_file()
    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName("FARSIGHT")
    qt_app.setWindowIcon(QIcon(str(ICON)))

    splash = QSplashScreen(QPixmap(str(LOGO)).scaledToWidth(420, Qt.SmoothTransformation))
    splash.showMessage("Starting FARSIGHT...", Qt.AlignBottom | Qt.AlignHCenter)
    splash.show()
    qt_app.processEvents()                     # draw the splash before the slow part

    import main as web_app                     # builds the Dash app (database, pages, login)
    server = start_server(web_app.server)

    window = QMainWindow()
    window.setWindowTitle("FARSIGHT - Financial Data Platform")
    view = QWebEngineView()
    save_downloads(view)
    view.load(QUrl(f"http://127.0.0.1:{server.server_port}/"))
    window.setCentralWidget(view)
    window.resize(1400, 900)
    window.showMaximized()
    splash.finish(window)

    exit_code = qt_app.exec()                  # runs until the window is closed
    server.shutdown()                          # stop the web server, then leave
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
