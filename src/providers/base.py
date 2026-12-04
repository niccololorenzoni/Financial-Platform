"""Common interface of all the data providers (Yahoo, Bloomberg, mock...).

The rest of the application never talks to a provider directly: it uses the
DataService, which uses a provider through this interface. To add a new source
it is enough to write a new file in this folder with a class that extends
DataProvider (see yahoo.py and mock.py) and to set PROVIDER=<file name> in .env.
Step-by-step guide: docs/provider_guide.md.

Common data model (what every provider must return):
  prices        DataFrame, index = Date, columns = PRICE_COLUMNS
  dividends     DataFrame, index = Date, column  = Dividend
  fundamentals  dict with the keys of FUNDAMENTAL_FIELDS (None if not available)
"""

from abc import ABC, abstractmethod  # >> Importa ABC e abstractmethod dal modulo standard abc ("abstract base classes"): una classe che eredita da ABC è una classe "astratta", cioè un modello che non si può usare direttamente ma solo estendere, e un metodo decorato con @abstractmethod è un metodo che ogni classe figlia DEVE scrivere; se una fonte dimenticasse uno di questi metodi, Python darebbe errore appena si prova a crearla, invece di fallire più tardi in mezzo alla dashboard.

PRICE_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]  # >> Crea PRICE_COLUMNS, la lista delle colonne che ogni fonte deve restituire per i prezzi giornalieri: apertura, massimo, minimo, chiusura e volume; è il "modello dati comune" descritto nella docstring: yahoo.py e mock.py restituiscono esattamente queste colonne, così repository.py può salvarle nel database senza sapere da quale fonte arrivano.
FUNDAMENTAL_FIELDS = ["name", "currency", "market_cap", "pe", "eps", "pb",  # >> Crea FUNDAMENTAL_FIELDS, la lista dei campi dei dati fondamentali che ogni fonte deve restituire in un dizionario: nome della società, valuta, capitalizzazione, P/E (prezzo diviso utile per azione), EPS (utile per azione), P/B (prezzo diviso valore contabile); la lista continua sulla riga seguente.
                      "dividend_yield"]  # >> Ultimo campo della lista, dividend_yield, il rendimento del dividendo in percentuale; yahoo.py usa proprio questa lista per restituire i campi sempre nello stesso ordine.


class NotSupported(Exception):  # >> CLASSE: è un tipo di errore personalizzato, creato estendendo Exception, la famiglia di quasi tutti gli errori Python; si solleva quando una fonte non offre una funzione facoltativa, per esempio la catena delle opzioni, e come dice la docstring una pagina potrebbe catturarlo e mostrare "non disponibile" invece di crashare; la usano get_option_chain e get_futures_curve di questo file; oggi nessuna pagina chiama quelle funzioni, quindi nella dashboard non si vede niente. Il corpo della classe è solo la docstring, che basta a Python come contenuto. HOW TO SAY IT: "NotSupported is a custom exception raised when a provider does not offer an optional feature, like option chains. A page can catch it and show that the data is not available instead of crashing."
    """The provider does not offer this (optional) feature.

    The page can catch it and show "not available" instead of crashing.
    """


class DataProvider(ABC):  # >> CLASSE: è l'interfaccia comune di tutte le fonti dati, cioè il contratto che ogni fonte deve rispettare: tre metodi obbligatori (prezzi, dividendi, fondamentali) e alcuni facoltativi con un comportamento di default; YahooProvider in yahoo.py e MockProvider in mock.py la estendono (class YahooProvider(DataProvider)), e il DataService di service.py usa le fonti solo attraverso questi metodi; nella dashboard non si vede, ma è il motivo per cui si può cambiare fonte con PROVIDER=mock senza toccare il resto. HOW TO SAY IT: "DataProvider is the abstract base class of every data source. It defines three mandatory methods, for prices, dividends and fundamentals, and some optional ones with a default behaviour. Any new source, for example Bloomberg, only needs a new file with a class that extends it."
    name = "base"            # saved in the database as source of the data  # >> Attributo di classe name, il nome della fonte, qui "base"; ogni fonte lo cambia ("yahoo", "mock") e, come dice il commento degli autori, il servizio lo salva nel database accanto a ogni dato per sapere da dove arriva; refresh.py lo controlla anche per non aggiornare mai il database con la fonte mock.
    capabilities = set()     # optional features offered, e.g. {"option_chain"}  # >> Attributo capabilities, un set (un insieme senza doppioni e senza ordine, scritto set() quando è vuoto o {"a", "b"}) con le funzioni facoltative offerte dalla fonte, per esempio {"option_chain"} per Yahoo; qui è vuoto perché la base non offre nulla di facoltativo.

    def supports(self, feature):  # >> FUNZIONE: dice se la fonte offre una funzione facoltativa, restituendo True o False, per esempio provider.supports("option_chain"); self è l'oggetto della fonte su cui si chiama il metodo; oggi nessun file la chiama, è pronta per pagine future che vogliano controllare prima di chiedere un dato facoltativo; nella dashboard non si vede niente. HOW TO SAY IT: "supports tells whether the provider offers an optional feature, by checking its capabilities set. A page could use it to decide whether to show, for example, the option chain."
        """True if the provider offers the optional feature."""
        return feature in self.capabilities  # >> Il chiamante riceve True se il nome della funzione è nell'insieme capabilities: l'operatore "in" su un set controlla l'appartenenza in modo velocissimo.

    # ---------- mandatory: every provider must implement these ----------
    @abstractmethod  # >> Il decoratore @abstractmethod segna il metodo sotto come obbligatorio: ogni classe che estende DataProvider deve scriverne una sua versione, altrimenti non si può creare.
    def get_prices(self, symbol, start=None, end=None):  # >> FUNZIONE: metodo obbligatorio che ogni fonte deve implementare: restituisce i prezzi giornalieri di un simbolo tra start ed end (entrambi facoltativi) come DataFrame con le date come indice e le colonne di PRICE_COLUMNS; qui non ha corpo, solo la docstring, perché il codice vero è in yahoo.py e mock.py; lo chiama il DataService in service.py (update_prices e refresh_prices); nella dashboard sono i prezzi dei grafici. HOW TO SAY IT: "get_prices is the first mandatory method: every provider must return the daily prices of a symbol as a table with the dates as index and the open, high, low, close and volume columns."
        """Daily prices: DataFrame, index Date, columns PRICE_COLUMNS."""

    @abstractmethod  # >> Anche questo metodo è segnato come obbligatorio.
    def get_dividends(self, symbol):  # >> FUNZIONE: metodo obbligatorio che restituisce i dividendi di un simbolo come DataFrame con le date e la colonna Dividend, che può essere vuoto per titoli senza dividendi; implementato in yahoo.py e mock.py; lo chiama update_dividends di service.py; nella dashboard i dati finiscono nella tabella dei dividendi. HOW TO SAY IT: "get_dividends is the second mandatory method: it returns the dividends of a symbol with their dates, or an empty table if there are none."
        """Dividends: DataFrame, index Date, column Dividend (can be empty)."""

    @abstractmethod  # >> Anche questo metodo è segnato come obbligatorio.
    def get_fundamentals(self, symbol):  # >> FUNZIONE: metodo obbligatorio che restituisce un dizionario con i campi di FUNDAMENTAL_FIELDS, con None per i valori non disponibili; implementato in yahoo.py e mock.py; lo chiama update_fundamentals di service.py; nella dashboard finisce nella tabella dei fondamentali delle pagine Equity e Fixed Income. HOW TO SAY IT: "get_fundamentals is the third mandatory method: it returns a dictionary with the fundamental data of a company, using None for anything the source does not have."
        """Dict with the keys of FUNDAMENTAL_FIELDS (None when not available)."""

    # ---------- optional: override only if the source has the data ----------
    def get_prices_many(self, symbols, start=None, end=None):  # >> FUNZIONE: metodo facoltativo che restituisce i prezzi di molti simboli insieme, come dizionario simbolo -> tabella; la versione di default qui sotto chiama semplicemente get_prices una volta per simbolo, mentre una fonte con un download in blocco più veloce, come Yahoo, la riscrive ("override"); lo chiama refresh_prices di service.py nell'aggiornamento dopo il login; nella dashboard non si vede direttamente, ma rende l'aggiornamento molto più rapido. HOW TO SAY IT: "get_prices_many downloads the prices of many symbols. By default it calls get_prices once per symbol and skips the ones that fail; Yahoo replaces it with a single bulk download, which is much faster."
        """Prices of several symbols: {symbol: DataFrame like get_prices}.

        Default: one get_prices call per symbol. A provider with a faster bulk
        download (Yahoo) overrides it. A symbol that fails is simply missing.
        """
        result = {}  # >> Crea un dizionario vuoto che conterrà simbolo -> tabella dei prezzi.
        for symbol in symbols:  # >> Ciclo su ogni simbolo della lista ricevuta.
            try:  # >> Apre un blocco protetto per ogni simbolo, così l'errore di uno non ferma gli altri.
                result[symbol] = self.get_prices(symbol, start, end)  # >> Scarica i prezzi del simbolo con il get_prices della fonte e li salva nel dizionario con il simbolo come chiave.
            except Exception:  # noqa: BLE001  (one bad symbol must not stop the others)  # >> Cattura qualsiasi errore del download di questo simbolo; come dice il commento degli autori un simbolo sbagliato non deve fermare gli altri, e "noqa: BLE001" dice al controllore del codice che la cattura ampia è voluta.
                pass  # >> "pass" non fa niente: il simbolo che ha dato errore semplicemente manca dal risultato, come promette la docstring, e refresh_prices lo riscaricherà da solo.
        return result  # >> refresh_prices riceve il dizionario con i prezzi di tutti i simboli riusciti.

    def get_universe(self, market_code):  # >> FUNZIONE: metodo facoltativo che dovrebbe restituire la lista dei titoli di un mercato come coppie (simbolo, nome); per default non ne restituisce nessuno; nessun file della piattaforma lo chiama oggi, perché i titoli arrivano da seed.py e dai CSV; nella dashboard non si vede niente. HOW TO SAY IT: "get_universe could return the list of securities of a market. The default returns an empty list, and the platform does not use it because the securities come from the seed files."
        """List of (symbol, name) of the securities of a market (default: none)."""
        return []  # >> Il chiamante riceve una lista vuota: questa fonte non sa elencare i titoli di un mercato.

    def get_option_chain(self, symbol):  # >> FUNZIONE: metodo facoltativo per la catena delle opzioni di un simbolo (dizionario con scadenza, call e put); per default solleva NotSupported, mentre yahoo.py e mock.py lo riscrivono; nessuna pagina lo chiama oggi; nella dashboard non si vede niente. HOW TO SAY IT: "get_option_chain returns the calls and puts of the nearest expiry. The base version raises NotSupported, so only providers that really have the data offer it."
        """Dict {"expiry": date, "calls": DataFrame, "puts": DataFrame}."""
        raise NotSupported(f"{self.name}: option chains not available")  # >> Solleva l'errore NotSupported con un messaggio che include il nome della fonte grazie alla f-string, per esempio "base: option chains not available"; "raise" interrompe la funzione e passa l'errore al chiamante.

    def get_futures_curve(self, symbol):  # >> FUNZIONE: metodo facoltativo per la curva dei future, cioè i prezzi dello stesso contratto per scadenze diverse; per default solleva NotSupported, solo mock.py lo riscrive con dati simulati; nessuna pagina lo chiama oggi; nella dashboard non si vede niente. HOW TO SAY IT: "get_futures_curve would return the price of a future for each maturity. Like the option chain, it raises NotSupported unless a provider implements it."
        """DataFrame: index = maturity, column Price (one row per maturity)."""
        raise NotSupported(f"{self.name}: futures curve not available")  # >> Solleva NotSupported con il messaggio "<nome fonte>: futures curve not available", così chi chiama capisce subito che la fonte non offre questo dato.