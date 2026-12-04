# Limiti dei dati

Stato del database al 24/11/2026. Fonte unica: Yahoo Finance (connector `src/providers/yahoo.py`).
**Prezzi aggiornati al 20/11/2026 e congelati per la consegna**: l'app deve girare con
`auto_update=False`, che è il valore predefinito. Un dato che non esiste resta NULL e la dashboard mostra `n/a`:
nessun valore è stimato o inventato.

## 1. Dati non disponibili

| Dato | Dove manca | Perché |
|---|---|---|
| P/E | 10 titoli con EPS negativo (STLAM.MI, KER.PA, 3690.HK, VOD.L, INTC, UEC, UUUU, 601012.SS, 7267.T, BAYN.DE) e 005930.KS; ETF GLD, ARKG, IEF, TLT, EUNH.DE | Con utili negativi il P/E non ha significato; per gli altri Yahoo non lo fornisce |
| EPS e market cap | Tutti gli ETF (11 azionari, 6 obbligazionari); EPS anche per 005930.KS | Yahoo non li fornisce |
| P/B | 5 ETF ARK, EUNH.DE, 005930.KS | Yahoo non lo fornisce |
| Beta | Tutti gli strumenti | Il connector non lo richiede (patch proposta) |
| Dividendi | UEC, UUUU, GLD, AMD, AMZN, NFLX, TSLA, 1810.HK, 3690.HK | Yahoo non ne restituisce: probabilmente non ne distribuiscono |
| Fondamentali e dividendi | FX, futures, tassi, indici, ETC del LME | Non esistono per questi strumenti; per gli ETC non sono scaricati |
| Volumi | FX, rendimenti, indici di volatilità | Non esistono: Yahoo restituisce 0, salvato come 0 |
| Term structure (curva futures) | Commodities diverse da CL, NG, GC, ZC; storico delle curve | Vedi sezione 5. Il mock genera dati finti e non va usato |
| Opzioni | CBOE_OPT | Il connector le fornisce, ma non esistono tabella né pagina |
| Contratti LME | LME | Yahoo non li ha tra i ticker provati: il mercato è coperto da 3 ETC proxy (sezione 5) |
| Futures EUREX | EUREX | FDAX=F, FESX=F, FGBL=F e ^V1X.DE non esistono su Yahoo: il mercato è coperto da 2 indici (sezione 5) |
| Curva dei rendimenti | EUGOV, CORP | Nessun ticker di rendimento configurato |
| ISIN, settore | Tutti gli strumenti | Non caricati; nessuna pagina li mostra |

## 2. Prezzi rettificati e aggiornamento incrementale (aperto)

Yahoo restituisce `Close` **già rettificato** per dividendi e split; `adj_close` è quindi NULL ovunque.
L'aggiornamento scarica solo dall'ultima data in poi: dopo uno stacco di dividendo o uno split le righe
vecchie restano sulla base precedente e nella serie compare un **gradino falso**. Oggi ogni serie è
coerente, perché è stata scaricata in una volta sola. Per questo l'aggiornamento degli strumenti
esistenti è **sospeso** (fase E).

**Soluzione proposta:** il connector fornisce `Close` grezzo e `Adj Close`, poi si riscarica tutto lo storico.
Le analisi usano già `adj_close` quando è presente.

Conseguenza da conoscere: i rendimenti dei titoli includono i dividendi, mentre quasi tutti gli indici
benchmark sono indici di prezzo (il DAX è un'eccezione). Il confronto favorisce quindi i titoli.

## 3. Unità di misura

- **`GBp`** (Londra): prezzi e dividendi in pence, non convertiti. L'**EPS di Yahoo è in sterline**:
  prezzo diviso EPS dà 100 volte il P/E. Il P/E salvato è corretto.
- **`USX`**: centesimi di dollaro per unità. KC=F, SB=F, CT=F per libbra; ZC=F, ZW=F, ZS=F per bushel.
  Esempio: caffè 274,85 USX = 2,7485 USD per libbra.
- Market cap ed EPS sono in valuta locale: non sono confrontabili tra mercati.
- `dividend_yield` è già in percentuale (3,61 = 3,61%).

## 4. Anomalie note (dati lasciati come forniti dalla fonte)

| Anomalia | Dettaglio |
|---|---|
| FX nel weekend | 6 quotazioni del 21-22/11/2026: AUDUSD, USDBRL, GBPUSD, USDCAD, USDINR, USDZAR. La data massima del database è quindi il 22/11 |
| FX, OHLC incoerente | 569 barre con close fuori da high/low. Le pagine usano il close |
| Commodities, OHLC incoerente | KC=F 375 barre, CT=F 305, CC=F 263, SB=F 6; ETC: NICK.L 776, ALUM.L 706, COPA.L 214 |
| ALUM.L, volumi 0 | 289 giorni su 2.522: scambi sottili |
| Salti degli ETC | NICK.L 2022-03-07 (+60,9%) e 2022-03-08 (−21%), COPA.L 2025-07-31 (−21,5%): lasciati come dalla fonte |
| HG=F rivisto | Al 20/11/2026 Yahoo oggi dà 5,477, il database ha 5,485: la fonte ha rivisto il dato dopo il 22/11. Non modificato; altri futures possono avere revisioni simili |
| Azioni e tassi, OHLC incoerente | 19 barre su 16 titoli; 2 su ^IRX |
| Volumi 0 a Tokyo | 22 giorni identici su tutti i titoli TSE (fino al 31/12/2018), probabili festività. Casi simili su HKEX e SSE |
| Salti oltre il 20% nei futures | 11 giorni. Marzo-aprile 2020 (PA=F, RB=F) e marzo 2022 (HO=F) coincidono con shock di mercato. CC=F 2024-09-16 (−22,9%) e CT=F 2022-06-24 (−23,9%): probabile cambio di contratto nella serie continua, non verificato |
| Close ≤ 0 | CL=F 2020-04-20 (−37,63) e ^IRX, 7 giorni di marzo 2020: valori reali |
| Dividend yield discordante | Oltre 1 punto di differenza dai dividendi a 12 mesi: ISP.MI, UCG.MI, 005930.KS (10,05% contro 3,23%), 0005.HK, 1398.HK, HSBA.L, 601288.SS, 601398.SS |
| P/E degli ETF obbligazionari | Non significativo (SHY 3.707,7; HYG 10,5; LQD 31,4). La pagina fixed income non lo mostra |
| Date dei fondamentali | 2026-11-24 per i 6 ETF obbligazionari e SVM; 2026-11-22 per gli altri |
| CT=F | Yahoo lo etichetta "Cotton Mar 26", mese già passato: non verificato |
| Inizio della storia | 24-25/11/2016 per quasi tutti; 28/11/2016 per i 19 strumenti aggiunti; più corta per 9988.HK (2019), 9618.HK (2020), ARKF (2019), SVM (2017) |

**NGD → SVM.** Di NGD Yahoo dà un solo prezzo (20/03/2026): è disattivato (`is_active = 0`), non cancellato.
TGB scartato perché senza dividendi; SVM scelto per copertura completa (prezzi, dividendi, fondamentali).

**Errori mascherati.** `yahoo.py` trasforma un errore sui fondamentali in "nessun dato": il registro segna
`empty`, che vale come dato fresco per 24 ore.

## 5. Dati aggiunti in chiusura

### EUREX: indici, non futures
`^STOXX50E` e `^STOXX` (tipo `index`, EUR). Il nome riporta "(index, not a future)".

### LME: ETC proxy, non prezzi LME
`COPA.L`, `NICK.L`, `ALUM.L`: ETC di WisdomTree quotati a Londra in USD, a replica sintetica. Replicano gli
**indici Bloomberg** su futures di rame, nichel e alluminio (fonti: Yahoo e schede justETF; il sito
dell'emittente non era leggibile). **Non sono il prezzo LME**: includono commissioni (0,49% annuo secondo
justETF) e il costo di rinnovo dei futures. Il rame segue da vicino il future COMEX (correlazione settimanale
0,95 con HG=F). Il nome riporta "(ETC proxy, LSE)". Esclusi ZINC.L (18% di giorni senza scambi) e ALI=F
(68%, ed è un contratto COMEX).

### Term structure: 24 contratti
Yahoo fornisce i singoli contratti con il simbolo della scadenza (es. `CLF27.NYM`) e il connector esistente
li scarica. Tabella `term_structure`: 36.766 righe, 6 scadenze ciascuno per CL=F, NG=F, GC=F, ZC=F, una riga
per contratto e data. La scadenza viene da yfinance; la data di scaricamento è in `update_log`.

**Limite importante: ci sono solo i contratti vivi al 20/11/2026, non quelli già scaduti.**
- La curva completa è corretta **solo alla data del 20/11/2026**. Andando indietro manca la parte vicina: il
  primo contratto disponibile era a circa 13 mesi nel novembre 2025 e a circa 36 mesi nel gennaio 2024.
- I confronti nel tempo tra **gli stessi due contratti** sono validi.
- **Roll yield storico e contango/backwardation delle date passate non si possono calcolare.**
- Tutti e 6 i contratti insieme: CL dal 20/11/2018, NG dal 25/11/2016, GC dal 26/06/2025, ZC dal 13/12/2024.
- Molti giorni lontani dalla scadenza hanno volume 0: il prezzo c'è, gli scambi no.

**Contratti scaduti** (prova in sola lettura del 24/11/2026): CLZ25, CLF26, NGZ25, ZCZ25 e CLZ23 non esistono più
su Yahoo. Solo GCZ25 risponde (1.510 righe, 30/12/2019 - 29/12/2025). Non inserito.

**Nessuna pagina legge ancora `term_structure`**: i dati ci sono, ma la dashboard non li mostra.

## 6. Aggiornare i dati

1. **Prima di avviare l'app controllare di avere il seed aggiornato.** `main.py` rilancia il seed a ogni
   avvio. Il seed attuale non scrive nulla se i dati sono già uguali; con un seed vecchio invece riporta le 6 valute `USX` a `USD`, riattiva NGD e riporta i 6 ETF obbligazionari al tipo `rate`.
2. **Il database si condivide con un solo commit** (branch `feature/final-database`). Non va committato di nuovo
   dopo aver avviato l'app: se git mostra `data/platform.db` modificato, annullare la modifica.
3. Le pagine leggono solo il database (`auto_update=False`). Con codice precedente, FX, derivati e reddito degli ETF
   obbligazionari contattano Yahoo e scrivono nel database quando i dati hanno più di 12 ore.
4. Fare sempre prima una copia del database.

**Aggiornamento sospeso** per il motivo della sezione 2. Comandi, da usare solo dopo averlo risolto (fase E):

```
python manage.py update --asset-class equity      # poi fixed_income, commodities, derivatives, fx
python manage.py check
python manage.py status
```

Per un nuovo strumento senza prezzi il problema della sezione 2 non si pone: basta scaricare solo quello.
`manage.py update` non aggiorna la term structure.
