"""Yahoo Finance connector (library yfinance): the real data provider.

Only this file knows Yahoo: its symbols (e.g. ENI.MI), its field names and its time
zones. Everything is translated into the common data model described in base.py,
so the rest of the platform never depends on Yahoo.
"""
import pandas as pd  # >> Importa pandas con il nome breve pd, la libreria delle tabelle di dati: un DataFrame è una tabella con righe e colonne con nome, per esempio le date sulle righe e Open, Close, Volume sulle colonne; qui serve per restituire tabelle vuote ma con le colonne giuste e per pulire le date.
import yfinance as yf  # >> Importa yfinance con il nome breve yf, la libreria esterna che scarica i dati da Yahoo Finance; come dice la docstring, è l'unico file della piattaforma che la conosce, quindi se un giorno Yahoo cambiasse, andrebbe modificato solo questo file.

from src.providers.base import DataProvider, PRICE_COLUMNS, FUNDAMENTAL_FIELDS  # >> Importa da base.py la classe DataProvider, il contratto da rispettare, e le due liste del modello dati comune: PRICE_COLUMNS (Open, High, Low, Close, Volume) e FUNDAMENTAL_FIELDS (name, currency, market_cap, pe, eps, pb, dividend_yield); usandole, questo file traduce i dati di Yahoo nel formato che il resto della piattaforma si aspetta.


class YahooProvider(DataProvider):  # >> CLASSE: è la fonte dati vera, collegata a Yahoo Finance tramite yfinance; estende DataProvider (le parentesi dopo il nome indicano la classe "madre" da cui eredita) e scrive i suoi metodi obbligatori, prezzi, dividendi e fondamentali, più il download in blocco e la catena delle opzioni; la crea get_provider in providers/__init__.py quando PROVIDER vale "yahoo", e la usa il DataService di service.py; nella dashboard da qui arrivano, attraverso il database, tutti i prezzi reali di grafici, tabelle e home. HOW TO SAY IT: "YahooProvider is the real data source. It extends the DataProvider interface and translates Yahoo's data, symbols and time zones into our common data model, so the rest of the platform never depends on Yahoo."
    name = "yahoo"                  # saved in the database as the source of the data  # >> Il nome della fonte, "yahoo": come dice il commento degli autori viene salvato nel database come origine di ogni dato, ed è lo stesso nome del file che get_provider importa.
    capabilities = {"option_chain"}  # >> Le funzioni facoltative offerte: solo "option_chain", la catena delle opzioni, perché Yahoo la fornisce; la curva dei future invece non c'è, quindi get_futures_curve resta quella di base che solleva NotSupported.

    def get_prices(self, symbol, start=None, end=None):  # >> FUNZIONE: scarica da Yahoo i prezzi giornalieri di un simbolo, per esempio "ENI.MI", tra start ed end, e li restituisce come DataFrame con le date come indice e le colonne di PRICE_COLUMNS; la chiama update_prices di service.py, e refresh_prices quando un titolo va scaricato da solo o ricostruito; nella dashboard sono le linee dei grafici dei prezzi. HOW TO SAY IT: "get_prices downloads the daily prices of one symbol from Yahoo. It removes the time zone from the dates, so markets in different countries can be aligned by day, and returns only the common price columns."
        ticker = yf.Ticker(symbol)  # >> Crea un oggetto Ticker di yfinance per il simbolo, che rappresenta quel titolo su Yahoo e permette di chiedere storico, dividendi e informazioni.
        if start is None and end is None:  # >> Se il chiamante non ha indicato né la data di inizio né quella di fine, ...
            data = ticker.history(period="5y")  # >> ... chiede gli ultimi 5 anni di storico con period="5y", la scorciatoia di yfinance per un periodo; .history restituisce un DataFrame con le colonne Open, High, Low, Close, Volume, Dividends e Stock Splits.
        else:  # >> Altrimenti, se c'è almeno una data, ...
            data = ticker.history(start=start, end=end)  # >> ... chiede i prezzi tra start ed end; per yfinance la data end è esclusa, ed è per questo che refresh_prices passa il giorno dopo l'ultimo giorno voluto.
        if data.empty:  # >> .empty è True se la tabella non ha righe, per esempio per un simbolo che Yahoo non conosce o un periodo senza borsa; ...
            return pd.DataFrame(columns=PRICE_COLUMNS)  # >> ... in quel caso il servizio riceve un DataFrame vuoto ma con le colonne di PRICE_COLUMNS, così il codice che lo salva non va in errore cercando colonne inesistenti.
        # remove time zone and time of day, so exchanges can be aligned by date
        data.index = data.index.tz_localize(None).normalize()  # >> Pulisce le date: Yahoo le dà con il fuso orario della borsa (per esempio Tokyo o New York) e con l'ora; .tz_localize(None) toglie il fuso e .normalize() porta l'ora a mezzanotte; come dice il commento degli autori, così le borse di paesi diversi si allineano per giorno e un confronto tra Nikkei e S&P 500 usa le stesse date.
        data.index.name = "Date"  # >> Dà il nome "Date" all'indice delle date, il nome che si aspetta il modello comune e che repository.py usa quando salva.
        return data[PRICE_COLUMNS]  # >> Il servizio riceve la tabella con le sole colonne del modello comune, nell'ordine di PRICE_COLUMNS: le colonne extra di Yahoo, come Dividends e Stock Splits, vengono scartate selezionando una lista di colonne con data[lista].

    def get_prices_many(self, symbols, start=None, end=None):  # >> FUNZIONE: scarica i prezzi di molti simboli in UNA sola chiamata a Yahoo, in parallelo, e restituisce un dizionario simbolo -> tabella dei prezzi; riscrive il metodo di default di base.py, che farebbe una chiamata per simbolo; come spiega la docstring, è molto più veloce perché il tempo dipende dal numero di richieste più che dalla quantità di dati; la chiama refresh_prices di service.py nell'aggiornamento dopo il login; nella dashboard rende veloce l'aggiornamento mostrato nella home. HOW TO SAY IT: "get_prices_many downloads the prices of many symbols in a single parallel request to Yahoo, which is much faster than one request per symbol. It then splits the result by symbol and cleans the dates like get_prices does."
        """Bulk download: many symbols in ONE call, downloaded in parallel by yfinance.

        Much faster than one get_prices per symbol (the time is in the number of
        requests, not in the amount of data). Same adjusted prices as get_prices.
        """
        symbols = list(symbols)  # >> Trasforma in lista quello che riceve con list(...), così funziona anche se il chiamante passa un altro tipo di sequenza, e si può controllare se è vuota.
        if not symbols:  # >> Se la lista è vuota (una lista vuota vale False, "not" la rende True), ...
            return {}  # >> ... il chiamante riceve un dizionario vuoto, senza fare nessuna richiesta inutile a Yahoo.
        data = yf.download(symbols, start=start, end=end, group_by="ticker",  # >> yf.download scarica tutti i simboli insieme; group_by="ticker" raggruppa le colonne per simbolo, cioè la tabella ha due livelli di intestazione, il simbolo e poi Open, Close...; l'istruzione continua sulla riga seguente.
                           auto_adjust=True, threads=True, progress=False)  # >> auto_adjust=True chiede prezzi già rettificati per dividendi e frazionamenti, gli stessi che restituisce get_prices, come dice la docstring; threads=True scarica i simboli in parallelo; progress=False toglie la barra di avanzamento che yfinance stamperebbe nel terminale.
        result = {}  # >> Crea il dizionario vuoto del risultato.
        for symbol in symbols:  # >> Ciclo su ogni simbolo richiesto, per estrarre la sua parte della grande tabella.
            if isinstance(data.columns, pd.MultiIndex):     # one block of columns per symbol  # >> Se le colonne hanno più livelli (un MultiIndex di pandas, cioè intestazioni a due piani come ("ENI.MI", "Close")), come dice il commento degli autori c'è un blocco di colonne per ogni simbolo; isinstance controlla di che tipo è un oggetto.
                if symbol not in data.columns.get_level_values(0):  # >> Se il simbolo non compare nel primo livello delle colonne (get_level_values(0) dà i nomi dei simboli), Yahoo non ha restituito niente per lui, ...
                    continue  # >> ... e "continue" passa al simbolo seguente: il simbolo mancante semplicemente non sarà nel risultato e refresh_prices lo scaricherà da solo.
                frame = data[symbol]  # >> Prende il blocco di colonne di questo simbolo: data["ENI.MI"] dà una tabella normale con Open, High, Low, Close, Volume.
            else:  # >> Altrimenti le colonne hanno un solo livello: succede quando è stato chiesto un solo simbolo, e yfinance restituisce direttamente la sua tabella.
                frame = data  # >> In quel caso la tabella del simbolo è tutta la tabella scaricata.
            frame = frame[PRICE_COLUMNS].dropna(how="all")  # >> Tiene solo le colonne del modello comune e con .dropna(how="all") toglie le righe in cui TUTTI i valori mancano: nel download in blocco ogni simbolo ha tutte le date di tutti gli altri, e i giorni in cui la sua borsa era chiusa resterebbero righe vuote.
            if frame.empty:  # >> Se dopo la pulizia la tabella è vuota, ...
                continue  # >> ... passa al simbolo seguente, senza mettere nel risultato una tabella vuota.
            index = pd.DatetimeIndex(frame.index)  # >> Trasforma l'indice delle righe in un DatetimeIndex, l'indice di date di pandas, per poter usare i metodi sui fusi orari.
            if index.tz is not None:  # >> Se le date hanno un fuso orario (tz non è None), ...
                index = index.tz_localize(None)  # >> ... lo toglie, come in get_prices; il controllo serve perché tz_localize(None) su date senza fuso darebbe errore.
            frame.index = index.normalize()  # >> Porta tutte le date a mezzanotte e le rimette come indice della tabella.
            frame.index.name = "Date"  # >> Dà il nome "Date" all'indice, come vuole il modello comune.
            result[symbol] = frame  # >> Mette la tabella pulita nel dizionario del risultato, con il simbolo come chiave.
        return result  # >> refresh_prices riceve il dizionario simbolo -> prezzi, con i soli simboli per cui Yahoo ha restituito dati.

    def get_dividends(self, symbol):  # >> FUNZIONE: scarica da Yahoo i dividendi di un simbolo e li restituisce come DataFrame con le date come indice e la colonna Dividend; la chiama update_dividends di service.py; nella dashboard finiscono nella tabella dei dividendi delle pagine Equity e Fixed Income. HOW TO SAY IT: "get_dividends downloads the dividend history of a symbol from Yahoo and returns it as a table with one column, Dividend, indexed by date."
        series = yf.Ticker(symbol).dividends  # >> .dividends dell'oggetto Ticker è una Series di pandas (una colonna con le date come indice) con gli importi pagati, per esempio 0.47 euro per azione.
        if series.empty:  # >> Se la serie è vuota, il titolo non ha mai pagato dividendi, ...
            return pd.DataFrame(columns=["Dividend"])  # >> ... e il servizio riceve una tabella vuota con la sola colonna Dividend, così il salvataggio non va in errore.
        series.index = series.index.tz_localize(None).normalize()  # >> Toglie il fuso orario e l'ora dalle date, come per i prezzi.
        series.index.name = "Date"  # >> Dà il nome "Date" all'indice.
        return series.to_frame("Dividend")  # >> Il servizio riceve la serie trasformata in tabella con .to_frame("Dividend"), che la mette in un DataFrame con una colonna di nome Dividend.

    def get_fundamentals(self, symbol):  # >> FUNZIONE: scarica da Yahoo i dati fondamentali di un simbolo (nome, valuta, capitalizzazione, P/E, EPS, P/B, rendimento del dividendo) e li restituisce come dizionario con i nomi del modello comune; la chiama update_fundamentals di service.py; nella dashboard finiscono nella tabella dei fondamentali. HOW TO SAY IT: "get_fundamentals reads the company information from Yahoo and maps Yahoo's field names to our common names, like trailingPE to pe. Missing values become None, and an error simply gives an empty result."
        try:  # >> Apre un blocco protetto, perché la richiesta delle informazioni a Yahoo è quella che fallisce più spesso.
            info = yf.Ticker(symbol).info  # >> .info restituisce un grande dizionario con decine di informazioni sul titolo, con i nomi dei campi scelti da Yahoo, per esempio "trailingPE" o "marketCap".
        except Exception:  # >> Se qualsiasi cosa va storta, per esempio un simbolo senza informazioni o un blocco di Yahoo, ...
            info = {}  # >> ... usa un dizionario vuoto, così tutti i campi sotto diventeranno None invece di far fallire l'aggiornamento.
        # left: common model - right: Yahoo field
        mapping = {  # >> Crea il dizionario di traduzione: come dice il commento degli autori, a sinistra il nome del modello comune e a destra il valore preso dal campo di Yahoo; info.get(...) restituisce None se il campo manca.
            "name": info.get("longName") or info.get("shortName"),  # >> Il nome della società: il nome lungo, per esempio "Eni S.p.A.", oppure, grazie a "or", quello breve se il lungo manca.
            "currency": info.get("currency"),  # >> La valuta in cui è quotato il titolo, per esempio "EUR".
            "market_cap": info.get("marketCap"),  # >> La capitalizzazione di mercato, cioè il prezzo per il numero di azioni, il valore totale della società in borsa.
            "pe": info.get("trailingPE"),  # >> Il P/E, il rapporto prezzo/utili degli ultimi 12 mesi ("trailing"): quante volte il prezzo contiene l'utile per azione.
            "eps": info.get("trailingEps"),  # >> L'EPS, l'utile per azione degli ultimi 12 mesi.
            "pb": info.get("priceToBook"),  # >> Il P/B, il rapporto tra prezzo e valore contabile (patrimonio) per azione.
            "dividend_yield": info.get("dividendYield"),  # >> Il rendimento del dividendo, cioè il dividendo annuo diviso per il prezzo.
        }
        return {field: mapping[field] for field in FUNDAMENTAL_FIELDS}  # >> Il servizio riceve un nuovo dizionario costruito con una dict comprehension, che prende i campi nell'ordine di FUNDAMENTAL_FIELDS: così il risultato ha sempre esattamente i campi del modello comune, nello stesso ordine, qualunque cosa abbia restituito Yahoo.

    def get_option_chain(self, symbol):  # >> FUNZIONE: scarica da Yahoo la catena delle opzioni della scadenza più vicina di un simbolo e restituisce un dizionario con la scadenza, le call e le put; riscrive il metodo di base.py che solleverebbe NotSupported; oggi nessuna pagina la chiama; nella dashboard non si vede niente. HOW TO SAY IT: "get_option_chain returns the calls and puts of the nearest expiry of a symbol from Yahoo. It is ready for a future derivatives page, but no page uses it yet."
        ticker = yf.Ticker(symbol)  # >> Crea l'oggetto Ticker di yfinance per il simbolo.
        expiries = ticker.options  # >> .options è la lista delle date di scadenza delle opzioni disponibili, in ordine, per esempio ("2026-12-05", "2026-12-12", ...).
        if not expiries:  # >> Se non ci sono scadenze, il titolo non ha opzioni quotate, ...
            return {"expiry": None, "calls": pd.DataFrame(), "puts": pd.DataFrame()}  # >> ... e il chiamante riceve un risultato vuoto ma con la stessa struttura, scadenza None e due tabelle vuote, così può gestirlo senza errori.
        chain = ticker.option_chain(expiries[0])  # >> Chiede la catena delle opzioni della prima scadenza, la più vicina, con ticker.option_chain.
        return {"expiry": expiries[0], "calls": chain.calls, "puts": chain.puts}  # >> Il chiamante riceve la scadenza e le due tabelle: .calls e .puts hanno una riga per ogni prezzo di esercizio (strike), con prezzo, domanda, offerta, volume e volatilità implicita.


Provider = YahooProvider    # the registry (providers/__init__.py) looks for this name  # >> Crea il nome Provider uguale alla classe YahooProvider: come dice il commento degli autori, get_provider in providers/__init__.py cerca sempre questo nome comune in ogni file di fonte, così può creare la fonte senza conoscere il nome vero della classe.