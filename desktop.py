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
import sys  # >> Importa sys, per gli argomenti del programma, per la cartella dei file estratti dall'.exe (sys._MEIPASS), per redirigere l'output su file e per uscire con sys.exit.
import threading  # >> Importa threading, per far girare il server web in un thread separato, in parallelo alla finestra.
from pathlib import Path  # >> Importa Path, per costruire i percorsi dell'icona, del logo e del file di log.

from PySide6.QtCore import QStandardPaths, Qt, QUrl  # >> Importa da PySide6, la versione Python della libreria grafica Qt per le finestre desktop: QStandardPaths (le cartelle standard dell'utente, come Download), Qt (costanti come gli allineamenti) e QUrl (un indirizzo web).
from PySide6.QtGui import QIcon, QPixmap  # >> Importa QIcon, l'icona della finestra, e QPixmap, un'immagine da mostrare, qui il logo della schermata di caricamento.
from PySide6.QtWebEngineWidgets import QWebEngineView  # >> Importa QWebEngineView, un browser completo (motore Chromium) da mettere dentro una finestra, senza barra degli indirizzi: come dice la docstring, è lì dentro che si vede la dashboard Dash.
from PySide6.QtWidgets import QApplication, QMainWindow, QSplashScreen  # >> Importa QApplication (l'applicazione Qt, una sola per programma), QMainWindow (la finestra principale) e QSplashScreen (la piccola finestra "caricamento" mostrata all'avvio).

# Inside the .exe the files of the project are unpacked in a temporary folder (sys._MEIPASS).
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))  # >> Crea BUNDLE_DIR, la cartella dei file del programma: nell'.exe i file sono estratti in una cartella temporanea scritta in sys._MEIPASS; con Python normale quell'attributo non c'è e getattr usa la riserva, la cartella di questo file, cioè FARSIGHT_studio.
ICON = BUNDLE_DIR / "assets" / "farsight.ico"  # >> Crea ICON, il percorso dell'icona assets/farsight.ico, usata per la finestra e la barra delle applicazioni.
LOGO = BUNDLE_DIR / "assets" / "farsight_logo.png"  # >> Crea LOGO, il percorso del logo assets/farsight_logo.png, mostrato nella schermata di caricamento.


def log_to_file() -> None:  # >> FUNZIONE: nell'.exe, che non ha una console, manda tutto l'output di Python in un file di log nella cartella dell'utente; come spiega la docstring, senza questo una libreria che stampa qualcosa farebbe crashare l'app, perché sys.stdout è None; la chiama main all'inizio; nella dashboard non si vede, ma gli errori finiscono nel file farsight.log. HOW TO SAY IT: "log_to_file is needed only in the executable, which has no console: it sends everything Python prints to a log file in the user's folder, otherwise a simple print would crash the app."
    """The .exe has no console: Python's output goes to a log file in the user folder.

    Without this, a library that prints something would crash the app (stdout is None).
    """
    if sys.stdout is not None and sys.stderr is not None:  # >> Se l'output standard e quello degli errori esistono, cioè c'è una console (Python normale), ...
        return  # >> ... non fa niente.
    folder = Path.home() / ".financial_platform"  # >> La cartella del log nella cartella personale dell'utente, per esempio /Users/nome/.financial_platform, la stessa del database dell'app desktop.
    folder.mkdir(parents=True, exist_ok=True)  # >> Crea la cartella se manca.
    log = open(folder / "farsight.log", "a", encoding="utf-8", buffering=1)  # >> Apre il file farsight.log in modalità "a" (append, aggiunge in fondo senza cancellare), con buffering=1, che scrive su disco ogni riga subito, così il log è completo anche se l'app si chiude all'improvviso.
    sys.stdout = sys.stderr = log  # >> Assegna lo stesso file sia all'output normale sia a quello degli errori: da qui ogni print o messaggio di errore finisce nel log.


def start_server(flask_server):  # >> FUNZIONE: avvia il server web della dashboard in un thread in background e lo restituisce, perché il chiamante ha bisogno di sapere su quale porta ascolta; la chiama main; nella dashboard è il server che la finestra mostra. HOW TO SAY IT: "start_server starts the Flask server of the dashboard in a background thread, on a free port of this computer only, and returns it so the window knows the port."
    """Start the web server in a background thread and return it (it knows its port)."""
    from werkzeug.serving import make_server   # werkzeug comes with Flask/Dash  # >> Importa make_server da werkzeug, la libreria che, come dice il commento degli autori, arriva insieme a Flask e Dash e fornisce un server web semplice; è importata qui dentro perché serve solo all'app desktop.

    server = make_server("127.0.0.1", 0, flask_server, threaded=True)   # 0 = any free port  # >> Crea il server: "127.0.0.1" vuol dire solo questo computer, non raggiungibile dall'esterno; la porta 0, come dice il commento degli autori, chiede al sistema una porta libera qualsiasi, così non si scontra con altri programmi; threaded=True gestisce più richieste insieme, necessario perché Dash fa molte richieste in parallelo.
    threading.Thread(target=server.serve_forever, name="web-server", daemon=True).start()  # >> Avvia un thread che esegue server.serve_forever, cioè ascolta le richieste per sempre; daemon=True fa sì che il thread si chiuda insieme al programma.
    return server  # >> main riceve il server, che conosce la porta scelta in server.server_port.


def save_downloads(view: QWebEngineView) -> None:  # >> FUNZIONE: fa sì che i pulsanti CSV delle pagine salvino i file nella cartella Download dell'utente, perché il browser integrato da solo non saprebbe dove metterli; la chiama main; nella dashboard è l'effetto del pulsante "Download CSV" nell'app desktop. HOW TO SAY IT: "save_downloads makes the CSV buttons work in the desktop app: every download requested by the page is accepted and saved in the user's Downloads folder."
    """The CSV buttons of the pages: save the files in the Downloads folder of the user."""
    folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)  # >> Chiede a Qt il percorso della cartella Download dell'utente, quella in cui si può scrivere.

    def accept(download):  # >> FUNZIONE: definita dentro save_downloads, accetta un download chiesto dalla pagina e lo salva nella cartella Download; la chiama Qt ogni volta che la pagina chiede un download. HOW TO SAY IT: "accept sets the Downloads folder as destination and accepts the download."
        download.setDownloadDirectory(folder)  # >> Imposta la cartella di destinazione del file.
        download.accept()  # >> Accetta il download: senza questa chiamata Qt lo annullerebbe.

    view.page().profile().downloadRequested.connect(accept)  # >> Collega il "segnale" downloadRequested del profilo del browser alla funzione accept: in Qt un segnale è un evento a cui si collegano funzioni con .connect, ed è il meccanismo simile ai callback di Dash.


def main() -> None:  # >> FUNZIONE: è il punto d'ingresso dell'app desktop: mostra subito una finestra di caricamento, costruisce l'app Dash importando main.py, avvia il server, apre la finestra principale con il browser integrato su quell'indirizzo e, quando la finestra si chiude, ferma il server; la esegue l'if in fondo al file quando si lancia "python desktop.py" o farsight.exe; nella dashboard è la finestra dell'app desktop. HOW TO SAY IT: "main is the entry point of the desktop app. It shows a splash screen, builds the same Dash app as the web version by importing main.py, starts its server on a local port and opens a window with an embedded browser on that address."
    log_to_file()  # >> Prima di tutto, nell'.exe, redirige l'output nel file di log.
    qt_app = QApplication(sys.argv)  # >> Crea l'applicazione Qt, che serve prima di creare qualsiasi finestra; riceve gli argomenti della riga di comando.
    qt_app.setApplicationName("FARSIGHT")  # >> Imposta il nome dell'applicazione, "FARSIGHT".
    qt_app.setWindowIcon(QIcon(str(ICON)))  # >> Imposta l'icona di tutte le finestre; str() trasforma il Path in testo, perché Qt vuole una stringa.

    splash = QSplashScreen(QPixmap(str(LOGO)).scaledToWidth(420, Qt.SmoothTransformation))  # >> Crea la schermata di caricamento con il logo, ridimensionato a 420 pixel di larghezza con Qt.SmoothTransformation, una riduzione di qualità che non lo rende sgranato.
    splash.showMessage("Starting FARSIGHT...", Qt.AlignBottom | Qt.AlignHCenter)  # >> Scrive in basso al centro il messaggio "Starting FARSIGHT..."; | combina due allineamenti.
    splash.show()  # >> Mostra la schermata di caricamento.
    qt_app.processEvents()                     # draw the splash before the slow part  # >> processEvents fa disegnare subito la schermata: come dice il commento degli autori, va disegnata prima della parte lenta, altrimenti l'utente vedrebbe per qualche secondo niente.

    import main as web_app                     # builds the Dash app (database, pages, login)  # >> Importa main.py con il nome web_app: come dice il commento degli autori, importarlo esegue il suo codice e costruisce l'app Dash con database, pagine e login, ma senza avviare il server, perché il suo if __name__ == "__main__" qui è falso.
    server = start_server(web_app.server)  # >> Avvia il server web passando il server Flask di main.py, web_app.server.

    window = QMainWindow()  # >> Crea la finestra principale.
    window.setWindowTitle("FARSIGHT - Financial Data Platform")  # >> Imposta il titolo della finestra.
    view = QWebEngineView()  # >> Crea il browser integrato.
    save_downloads(view)  # >> Prepara il browser a salvare i CSV nella cartella Download.
    view.load(QUrl(f"http://127.0.0.1:{server.server_port}/"))  # >> Carica nel browser l'indirizzo della dashboard: una f-string con 127.0.0.1 e la porta scelta dal sistema, per esempio http://127.0.0.1:54321/; la prima pagina sarà il login.
    window.setCentralWidget(view)  # >> Mette il browser al centro della finestra, occupandola tutta.
    window.resize(1400, 900)  # >> Dimensione di partenza 1400 × 900 pixel, usata quando la finestra non è ingrandita.
    window.showMaximized()  # >> Mostra la finestra ingrandita a tutto schermo.
    splash.finish(window)  # >> Chiude la schermata di caricamento appena la finestra principale è pronta.

    exit_code = qt_app.exec()                  # runs until the window is closed  # >> qt_app.exec() avvia il ciclo degli eventi di Qt, che gestisce clic e disegni; come dice il commento degli autori il programma resta fermo su questa riga finché la finestra non viene chiusa, poi restituisce un codice di uscita.
    server.shutdown()                          # stop the web server, then leave  # >> Ferma il server web, come dice il commento degli autori, prima di uscire.
    sys.exit(exit_code)  # >> Esce dal programma con il codice di uscita di Qt (0 = tutto bene).


if __name__ == "__main__":  # >> Questo if è vero solo quando il file viene lanciato direttamente (python desktop.py o farsight.exe), non quando viene importato, per esempio dai test.
    main()  # >> Avvia l'app desktop.
