# seed/

Configuration data loaded into the database by `py manage.py init-db`.

- `markets.csv`: one row per market (exchange, asset class, country, currency, benchmark, module that shows it).
- `securities.csv`: one row per security, with **one column per provider** containing the symbol used by that provider (e.g. Eni -> `ENI.MI` for Yahoo).

To add a market or a security you edit these files, **not the code**.
The database keeps one symbol per security (`provider_symbol`, the Yahoo one): a provider
with different symbols translates them inside its own file (see `docs/provider_guide.md`).








## Come aggiungere un mercato

`markets.csv` contiene solo l'intestazione: i 28 mercati di base sono già nel codice
(`DEFAULT_EXCHANGES` in `src/data/seed.py`). Le righe di questo file vengono caricate
DOPO i default: un codice nuovo aggiunge un mercato, un codice già esistente lo sovrascrive.

ATTENZIONE: niente commenti o righe di testo dentro il CSV, ogni riga viene letta come un mercato.

### 1. markets.csv: una riga per mercato

    market_id,name,asset_class,region,country,currency,benchmark,module
    BME,Bolsa de Madrid,equity,Europe,ES,EUR,^IBEX,

- market_id:   codice breve e univoco (lo stesso va usato in securities.csv)
- name:        nome mostrato nella dashboard
- asset_class: equity | fixed_income | derivatives | commodities | fx
               (valore non riconosciuto -> equity)
- region, country, currency: es. Europe, ES, EUR
- benchmark:   simbolo Yahoo dell'indice di riferimento (può restare vuoto)
- module:      lasciare vuota, non viene letta

### 2. securities.csv: i titoli del mercato, con lo stesso market_id

    SAN.MC,Banco Santander,BME,stock,EUR,SAN.MC,SAN.MC
    ^IBEX,IBEX 35,BME,index,EUR,^IBEX,^IBEX

- yahoo_symbol deve essere il simbolo esatto di Yahoo Finance.
- Aggiungere anche l'indice benchmark come titolo (security_type = index),
  altrimenti beta, tracking error e confronto con l'indice restano vuoti.

### 3. Caricare e scaricare i dati

    py manage.py seed      # inserisce mercato e titoli nel database
    py manage.py update    # scarica i prezzi

Il mercato compare da solo nella pagina della sua asset class.
Una riga sbagliata viene saltata (avviso nel log), non blocca l'app.