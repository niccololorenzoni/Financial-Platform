"""Mock provider: simulated data, no internet needed.

Used for development, tests and demos, and to show that the platform works with
more than one data source (section 5 of the assignment). The data are random but
always the same for a symbol (the random generator is seeded with the symbol).
"""
import hashlib  # >> Importa hashlib, per ricavare da un simbolo un numero sempre uguale (con l'impronta md5), da usare come "seme" del generatore casuale.

import numpy as np  # >> Importa numpy con il nome np, per il generatore di numeri casuali e i calcoli sulle serie di prezzi.
import pandas as pd  # >> Importa pandas con il nome pd, per creare le tabelle di prezzi, dividendi e opzioni con le date.

from src.providers.base import DataProvider  # >> Importa DataProvider da base.py, il contratto che anche questa fonte finta deve rispettare: così il resto della piattaforma non vede differenze rispetto a Yahoo.


def _rng(symbol):  # >> FUNZIONE: restituisce un generatore di numeri casuali con un "seme" fisso ricavato dal simbolo, così, come dice la docstring del file, i dati sono casuali ma sempre uguali per lo stesso simbolo; la usano get_prices, get_fundamentals e get_option_chain di questo file; nella dashboard non si vede, ma fa sì che i grafici della demo siano sempre gli stessi. HOW TO SAY IT: "_rng returns a random generator seeded with the symbol, so the fake data are random but always identical for the same symbol, which makes the tests repeatable."
    """Random generator with a fixed seed for each symbol."""
    seed = int(hashlib.md5(symbol.encode()).hexdigest()[:8], 16)  # >> Calcola l'impronta md5 del simbolo (.encode() lo trasforma in byte, .hexdigest() dà 32 caratteri esadecimali), ne prende i primi 8 e li converte in un numero intero con int(..., 16), cioè leggendoli in base 16.
    return np.random.default_rng(seed)  # >> Il chiamante riceve un generatore di numpy inizializzato con quel numero: stesso seme, stessa sequenza di numeri casuali.


class MockProvider(DataProvider):  # >> CLASSE: è la fonte dati finta: produce prezzi, dividendi, fondamentali, opzioni e curve dei future simulati, senza internet; come dice la docstring del file serve per sviluppo, test e demo, e per mostrare che la piattaforma funziona con più di una fonte; la crea get_provider in providers/__init__.py quando PROVIDER=mock; nella dashboard, se attiva, i grafici mostrano dati simulati. HOW TO SAY IT: "MockProvider is a fake data source that needs no internet. It implements the same interface as Yahoo with random but repeatable data, which proves that the platform does not depend on one specific source."
    name = "mock"  # >> Il nome della fonte, "mock": viene salvato nel database come origine dei dati, e refresh.py lo controlla per non aggiornare mai il database vero con dati simulati.
    capabilities = {"option_chain", "futures_curve"}  # >> Le funzioni facoltative offerte: la catena delle opzioni e la curva dei future, entrambe simulate.

    def get_prices(self, symbol, start=None, end=None):  # >> FUNZIONE: restituisce circa 5 anni di prezzi giornalieri finti (1300 giorni lavorativi) per un simbolo, tagliati tra start ed end se indicati, nel formato comune con le colonne Open, High, Low, Close, Volume; la chiamano il DataService di service.py e get_dividends di questo file; nella dashboard sono i grafici della demo. HOW TO SAY IT: "get_prices of the mock provider generates about five years of fake daily prices with a random walk starting at one hundred, in exactly the same format as Yahoo."
        rng = _rng(symbol)  # >> Il generatore casuale di questo simbolo.
        dates = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=1300)  # >> Le date: pd.bdate_range crea 1300 giorni lavorativi (dal lunedì al venerdì) che finiscono oggi, con .normalize() per l'ora a mezzanotte.
        close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(dates))))  # >> I prezzi di chiusura come "passeggiata casuale" che parte da 100: rng.normal(0.0003, 0.012, ...) dà un rendimento casuale al giorno con media 0,03% e deviazione 1,2%, np.cumsum li somma nel tempo e np.exp li trasforma in un fattore di crescita, così i prezzi restano sempre positivi.
        data = pd.DataFrame({  # >> Crea la tabella dei prezzi da un dizionario di colonne.
            "Open": close * (1 + rng.normal(0, 0.002, len(dates))),  # >> L'apertura è la chiusura con un piccolo rumore casuale dello 0,2%.
            "High": close * 1.01,  # >> Il massimo del giorno è la chiusura più l'1%.
            "Low": close * 0.99,  # >> Il minimo del giorno è la chiusura meno l'1%.
            "Close": close,  # >> La chiusura, la serie calcolata sopra.
            "Volume": rng.integers(500_000, 5_000_000, len(dates)).astype(float),  # >> Il volume: numeri interi casuali tra 500 mila e 5 milioni, convertiti in decimali come quelli di Yahoo.
        }, index=dates)  # >> Chiude il dizionario e usa le date come indice delle righe.
        data.index.name = "Date"  # >> Dà il nome "Date" all'indice, come vuole il modello comune.
        if start is not None:  # >> Se c'è una data di inizio, ...
            data = data[data.index >= pd.Timestamp(start)]  # >> ... tiene solo le righe da quella data in poi.
        if end is not None:  # >> Se c'è una data di fine, ...
            data = data[data.index <= pd.Timestamp(end)]  # >> ... tiene solo le righe fino a quella data.
        return data  # >> Il chiamante riceve la tabella dei prezzi finti.

    def get_dividends(self, symbol):  # >> FUNZIONE: restituisce dividendi finti circa ogni 3 mesi, pari allo 0,5% del prezzo; la chiama update_dividends di service.py; nella dashboard sono le righe della tabella dei dividendi nella demo. HOW TO SAY IT: "get_dividends of the mock provider creates a fake dividend about every three months, equal to half a percent of the price."
        prices = self.get_prices(symbol)  # >> Prende i prezzi finti dello stesso simbolo.
        quarterly = prices["Close"].iloc[::63]          # about every 3 months  # >> .iloc[::63] prende una chiusura ogni 63 righe, cioè circa ogni 3 mesi di borsa, come dice il commento degli autori.
        return pd.DataFrame({"Dividend": (quarterly * 0.005).round(3)})  # >> Il chiamante riceve una tabella con la colonna Dividend uguale allo 0,5% di quelle chiusure, arrotondata a 3 decimali.

    def get_fundamentals(self, symbol):  # >> FUNZIONE: restituisce dati fondamentali finti ma ripetibili (nome, valuta, capitalizzazione, P/E, EPS, P/B, rendimento del dividendo); la chiama update_fundamentals di service.py; nella dashboard è la tabella dei fondamentali nella demo. HOW TO SAY IT: "get_fundamentals of the mock provider returns random but repeatable fundamental data with the same keys as the real source."
        rng = _rng(symbol)  # >> Il generatore casuale del simbolo.
        return {  # >> Il chiamante riceve un dizionario con i campi del modello comune: ...
            "name": f"Mock {symbol}", "currency": "USD",  # >> ... il nome "Mock" seguito dal simbolo e la valuta USD, ...
            "market_cap": float(rng.integers(1, 500)) * 1e9,  # >> ... una capitalizzazione casuale tra 1 e 500 miliardi (1e9 vuol dire un miliardo), ...
            "pe": float(round(rng.uniform(8, 35), 1)),  # >> ... un P/E casuale tra 8 e 35, con un decimale, ...
            "eps": float(round(rng.uniform(1, 12), 2)),  # >> ... un EPS casuale tra 1 e 12, ...
            "pb": float(round(rng.uniform(0.8, 8), 2)),  # >> ... un P/B casuale tra 0,8 e 8, ...
            "dividend_yield": float(round(rng.uniform(0, 4), 2)),  # >> ... e un rendimento del dividendo casuale tra 0 e 4%; float() trasforma i numeri di numpy in numeri Python normali, che il database accetta.
        }

    def get_universe(self, market_code):  # >> FUNZIONE: restituisce 5 società finte per un mercato, come coppie (simbolo, nome); nessun file della piattaforma la usa, perché i titoli arrivano dal seed; nella dashboard non si vede. HOW TO SAY IT: "get_universe returns five fake companies for a market; it is part of the interface but not used by the pages."
        return [(f"{market_code}-{i}", f"Mock Company {i}") for i in range(1, 6)]  # >> Il chiamante riceve una lista creata con una list comprehension, per esempio ("BIT-1", "Mock Company 1") ... ("BIT-5", ...); range(1, 6) dà i numeri da 1 a 5.

    def get_option_chain(self, symbol):  # >> FUNZIONE: restituisce una catena di opzioni finte con scadenza tra 30 giorni, cioè una tabella di call e una di put per gli strike da 80 a 120; nessuna pagina la usa; nella dashboard non si vede. HOW TO SAY IT: "get_option_chain of the mock provider creates fake calls and puts expiring in thirty days, for strikes from eighty to one hundred and twenty."
        rng = _rng(symbol)  # >> Il generatore casuale del simbolo.
        strikes = np.arange(80, 121, 5)  # >> Gli strike, i prezzi di esercizio, da 80 a 120 a passi di 5: np.arange(80, 121, 5) dà 80, 85, ..., 120.
        def side():  # >> FUNZIONE: definita dentro get_option_chain, crea una tabella di opzioni finte, usata due volte, per le call e per le put; nessun file esterno la chiama. HOW TO SAY IT: "side builds one table of fake options, used once for the calls and once for the puts."
            return pd.DataFrame({  # >> Restituisce una tabella creata da un dizionario di colonne.
                "strike": strikes,  # >> Gli strike.
                "lastPrice": rng.uniform(0.5, 20, len(strikes)).round(2),  # >> L'ultimo prezzo casuale dell'opzione, tra 0,5 e 20.
                "bid": rng.uniform(0.4, 19, len(strikes)).round(2),  # >> Il prezzo "bid", quanto un compratore offre.
                "ask": rng.uniform(0.6, 21, len(strikes)).round(2),  # >> Il prezzo "ask", quanto chiede un venditore.
                "volume": rng.integers(0, 5000, len(strikes)),  # >> Il volume casuale scambiato.
                "openInterest": rng.integers(0, 20000, len(strikes)),  # >> L'open interest casuale, cioè quanti contratti sono ancora aperti.
                "impliedVolatility": rng.uniform(0.15, 0.5, len(strikes)).round(3),  # >> La volatilità implicita casuale tra 15% e 50%, cioè la volatilità che il mercato "si aspetta", ricavata dal prezzo delle opzioni.
            })
        expiry = (pd.Timestamp.today() + pd.Timedelta(days=30)).date()  # >> La scadenza: oggi più 30 giorni, solo la data.
        return {"expiry": expiry, "calls": side(), "puts": side()}  # >> Il chiamante riceve un dizionario con la scadenza, le call e le put; side() viene chiamata due volte, e dato che il generatore va avanti, le due tabelle sono diverse.

    def get_futures_curve(self, symbol):  # >> FUNZIONE: restituisce una curva dei future finta: il prezzo dello stesso contratto per 6 scadenze mensili; è l'unica fonte che la offre; nessuna pagina la usa; nella dashboard non si vede. HOW TO SAY IT: "get_futures_curve of the mock provider returns a fake futures curve that rises one percent per month, which is called contango."
        maturities = pd.date_range(pd.Timestamp.today().normalize(), periods=6, freq="MS")  # >> Le 6 scadenze: il primo giorno di ciascuno dei prossimi 6 mesi (freq="MS" vuol dire "month start").
        price = 100 * (1 + 0.01 * np.arange(6))         # rising curve = contango  # >> I prezzi: 100, 101, 102, ... cioè +1% per ogni mese; come dice il commento degli autori una curva crescente si chiama contango, tipica quando conservare la merce costa.
        return pd.DataFrame({"Price": price}, index=maturities)  # >> Il chiamante riceve la tabella scadenza -> prezzo.


Provider = MockProvider    # the registry (providers/__init__.py) looks for this name  # >> Crea il nome Provider uguale a MockProvider: come dice il commento degli autori, get_provider in providers/__init__.py cerca questo nome comune in ogni file di fonte.