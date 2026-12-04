# Desktop application and executable (farsight.exe)

The desktop application is the **same Dash app** of the web version, shown inside a
window (PySide6 + Qt WebEngine). `desktop.py` starts the web server on this PC only
(`127.0.0.1`, a free port) and opens the window on it. No logic is duplicated.

## 1. Build environment (once)

As in the course, the project uses its own **virtual environment**, so the executable
contains only the libraries of the project. From the project folder, in a terminal:

```
C:\...\financial-platform> python -m venv .venv
C:\...\financial-platform> .venv\Scripts\activate
(.venv) C:\...\financial-platform> python -m pip install -r requirements.txt
```

`python -m pip` (not just `pip`) makes sure the libraries go into the active environment.
`.venv` is ignored by Git.

## 2. Try the desktop app before building

```
(.venv) C:\...\financial-platform> python desktop.py
```

## 3. Build the executable

```
(.venv) C:\...\financial-platform> pyinstaller app.spec
```

`app.spec` is the PyInstaller configuration (the equivalent of `pyinstaller --onefile
desktop.py`, plus the files PyInstaller cannot find by itself: assets, login pages,
database, the pages loaded by name). The result is **`dist\farsight.exe`**: the only
file to deliver. `build\` contains intermediate files and can be deleted.

Before the delivery, record the exact versions used for the build:

```
(.venv) C:\...\financial-platform> python -m pip freeze > requirements-lock.txt
```

## 4. What happens when the user starts farsight.exe

1. The exe unpacks itself (a single file: it can take 10-20 seconds), then a FARSIGHT
   splash appears while the app starts.
2. **First start only**: the market database inside the exe is copied to
   `C:\Users\<name>\.financial_platform\data\` (the files inside the exe are read-only).
3. **First start only**: since no account exists, the app shows **"Create your account"**:
   username, password (12+ characters), then a QR code to scan with Google or Microsoft
   Authenticator and the first code. The account is created only after a correct code.
   From then on: normal login (password + code). This page never exists in the web version.
4. After the login the data are updated in the background (`src/data/refresh.py`):
   prices first, then dividends and fundamentals; the home page shows the progress.
   Without internet the app simply shows the data already in the database.

## 5. Useful to know

| Need | How |
|---|---|
| Start again from zero (new account, original database) | delete `C:\Users\<name>\.financial_platform` |
| See errors of the exe (it has no console) | `C:\Users\<name>\.financial_platform\farsight.log` |
| Switch off the data refresh after the login | `AUTO_REFRESH=false` in `.env` (development) |
| The exe is blocked by the antivirus | normal for unsigned PyInstaller files: "More info" -> "Run anyway" |
