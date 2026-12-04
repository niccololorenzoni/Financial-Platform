"""Data layer: SQLite database, repository, update service and seed."""
from .database import finalize_db, get_connection, get_db_path, init_db  # >> Importa da database.py le quattro funzioni del database (finalize_db, get_connection, get_db_path, init_db), così gli altri file possono scrivere "from src.data import init_db" invece del percorso completo; questo file __init__.py è il "biglietto da visita" del pacchetto src/data.
from .quality import check_data_quality  # >> Importa check_data_quality da quality.py, il controllo della qualità dei dati usato da manage.py.
from .repository import Repository  # >> Importa la classe Repository, il livello di accesso al database.
from .seed import seed_all  # >> Importa seed_all, che riempie il database con mercati e titoli; main.py la importa da qui.
from .service import DataService  # >> Importa DataService, il servizio dati usato da main.py e da tutte le pagine.

__all__ = ["get_connection", "get_db_path", "init_db", "finalize_db", "check_data_quality",  # >> __all__ è la lista dei nomi "pubblici" del pacchetto: dice cosa esce con "from src.data import *" e documenta cosa il pacchetto offre agli altri file; qui le funzioni del database e il controllo di qualità, ...
           "Repository", "DataService", "seed_all"]  # >> ... e le tre classi e funzioni principali: Repository, DataService e seed_all.