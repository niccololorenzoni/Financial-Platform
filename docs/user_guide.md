# FARSIGHT – User guide

> A formatted version with screenshots: [user_guide.pdf](user_guide.pdf).

FARSIGHT is a financial data platform: prices, returns, risk and statistics of
**28 markets** in five asset classes (equity, fixed income, derivatives,
commodities, foreign exchange), in a web dashboard or a desktop application.

The two versions work in the same way: this guide is valid for both.

---

## 1. Getting started

### Desktop application (`farsight.exe`)
1. Double-click `farsight.exe`. The first time it can take **10–20 seconds** before the
   FARSIGHT logo appears (the program unpacks itself).
   If Windows shows *"Windows protected your PC"*, click **More info → Run anyway**
   (normal for programs without a paid digital signature).
2. **First start only: create your account.**
   - Choose a **username** and a **password of at least 12 characters**, then **Continue**.
   - Open **Google Authenticator** or **Microsoft Authenticator** on your phone, tap **+**
     and scan the **QR code** on the screen. (Cannot scan? Open *"Cannot scan? Type this key"*
     and type the key in the app.)
   - Type the **6-digit code** shown by the app and click **Create account and sign in**.
   The account is created only after a correct code. This page never appears again.
3. From then on: normal sign in (below).

### Web version
The account is created by the administrator (`manage.py create-user`), who gives you a
QR code to scan with the authenticator app. Then open the address of the platform.

### Signing in
1. **Username** and **password** → **Continue**.
2. **Code**: the 6 digits shown *now* by the authenticator app (a new code every 30 seconds)
   → **Sign in**.

| Message | What to do |
|---|---|
| *Invalid credentials, or account temporarily locked* | check username and password. After **5 errors** the account is locked for **15 minutes** |
| *Invalid code ... A code can be used only once* | wait for the next code in the app and type it |
| The code is always refused | the time of the phone must be correct: set it to automatic |
| *The page has expired* | reload the page and sign in again |

A session lasts **8 hours**; after that, or after **Logout** (top right), the platform
asks to sign in again.

---

## 2. The home page

After the sign in you see **Markets**: one section per asset class, with a tile for each
main benchmark (S&P 500, FTSE MIB, DAX, Nikkei, US Treasury yields, VIX, gold, oil, EUR/USD...).

Each tile shows the **last price**, the **change** over the chosen period and an arrow.
- Prices: **green ↑** when up, **red ↓** when down.
- Yields (fixed income): change in **basis points**, and the colours are reversed:
  rising yields = falling bond prices = **red**.
- **Click a tile** to open its market.

**Period buttons** (top right): **1D, 1M, 6M, YTD, 1Y**: they change the period of every tile.

**Last close** (under the title): the date of the latest data in the database.

### Data update
Right after the sign in, the platform updates its data **in the background**: you can use
it at once, on the data already stored. The line under *Last close* shows the progress:

| Line | Meaning |
|---|---|
| *Updating prices... 120 / 218* | latest prices of every instrument (about a minute) |
| *Updating dividends and fundamentals... 40 / 150* | dividends, market cap, P/E, EPS, P/B |
| *Data updated at 15:34 (14 series re-adjusted by the source)* | done; the tiles are redrawn. Re-adjusted series are instruments that paid a dividend or had a split: their history was downloaded again |
| *No connection: showing the data in the database* | no internet: the platform works on the stored data |

Only **closed** trading days are saved (never a day still in progress). The update runs at
most once every 30 minutes; signing in again soon after downloads nothing.

---

## 3. Navigation

- **Market ▾** (top bar): all the markets, grouped by asset class and region.
  Move the mouse on it (or tab to it) and click a market.
- **FARSIGHT logo**: back to the home page from anywhere.
- **Breadcrumb** at the top of every market page (*Markets › Equity › Borsa Italiana*):
  click *Markets* to go back to the home.
- **Portfolio** and **News**: sections planned for a future version.

---

## 4. Common controls of the market pages

| Control | What it does |
|---|---|
| **Period** buttons: 6 months, 1 year, 3 years, 5 years, YTD | sets the period of the whole page, ending on the last date with data |
| **Custom period** (dates) | any start and end date; the buttons set these dates for you |
| **Security** menu | choose one security (type to search) |
| **Chart frequency**: Daily, Weekly, Monthly | resamples the price chart |
| **Download CSV** | downloads the table or the prices shown, for the selected period. In the desktop app the file goes to the *Downloads* folder |
| Charts | hover for the values; drag to zoom; double-click to reset; the legend hides/shows a line |

**How returns are measured**: from the last price *on or before* the start of the period
(the "base price") to the last price of the period. Numbers that cannot be computed
(not enough data, missing source data) are shown as **n/a**, never as zero.

---

## 5. Equity markets

13 stock markets (New York, Nasdaq, Milan, Frankfurt, Paris, London, Tokyo, Hong Kong,
Shanghai...).

1. **Index / Market**: the market and its benchmark index.
2. **Security**: one stock, or **Whole market**.

### One security
| Section | Content |
|---|---|
| Key numbers | last price, return, volatility (annualised), max drawdown, Sharpe ratio, period high and low |
| Prices | price chart; cumulative return %; log return |
| Risk | drawdown from the previous peak; rolling volatility |
| **Performance** | return over fixed horizons (1 day ... 5 years, YTD), up to the last date in the database |
| **Financial indicators** | market cap, P/E, EPS, P/B, dividend yield (latest values from the source) |
| **Dividends** | last dividend, dividends and payments in the last 12 months, trailing yield, dividend history chart |
| **Comparison** | *Compare with the benchmark*: both returns, excess return, correlation, beta, tracking error, base-100 chart. *Several securities*: base-100 chart and correlation of 2+ securities |

### Whole market (market statistics)
Table of every security of the market, distribution of the returns, mean and
median return, standard deviation, best and worst security, mean volatility, performance
over different horizons, and **comparison with the other equity markets** in the same period.

---

## 6. Fixed income markets

US Treasury, European government bonds, corporate bonds. Two kinds of instruments:
- **Yields** (symbols starting with `^`, e.g. `^TNX` = US 10-year): levels in %, changes in
  **basis points** (1 bp = 0.01%).
- **Bond ETFs** (e.g. `TLT`, `LQD`): prices, analysed like any other security.

| Section | Content |
|---|---|
| Market overview | **Yield curve** (latest yield by maturity, 10Y–3M spread, normal or inverted curve), **Yields** table (level and change in bp), **Bond ETFs** table |
| Market statistics | yields and ETFs in two separate groups, with the comparison with the other fixed income markets |
| Single security | a yield: level chart, changes in bp, period low and high. An ETF: price view plus **Income** (distributions, trailing yield) |

---

## 7. Commodities markets

NYMEX (energy), COMEX (metals), London Metal Exchange, ICE, agricultural commodities.

| Section | Content |
|---|---|
| Market overview | table of all the commodities (last price, 1M, YTD and period return, volatility), base-100 chart, correlation heatmap |
| Market statistics | as for the equity *Whole market*, with the comparison with the other commodity markets |
| Single commodity | key numbers, price with moving averages, drawdown and rolling volatility |
| **Seasonality** | average return of each calendar month over the whole history |
| Comparison | a commodity against a benchmark |

Prices are in the unit of the exchange: e.g. coffee in **US cents per pound** (`USX`),
corn in US cents per bushel. See [data limitations](data_limitations.md).

---

## 8. Derivatives and foreign exchange

Derivatives (Eurex, CME, Cboe, CBOT: index futures, VIX...) and FX (major, minor and
emerging-market pairs): choose an instrument, period and chart frequency to see its key
numbers (last price, return, volatility, max drawdown, Sharpe), the price chart and
the volume.

---

## 9. Good to know

| Topic | Note |
|---|---|
| Source of the data | Yahoo Finance; prices are adjusted for dividends and splits |
| Delays | daily closing prices: the most recent day is the last **closed** trading day |
| Currencies | each security in its own currency (London in pence, `GBp`); values of different markets are not converted |
| Fundamentals | snapshot at the time of the update (market cap uses the price of that moment) |
| Risk-free rate | 2% per year in the Sharpe ratio |
| Not investment advice | the platform is for educational purposes only |

## 10. Problems

| Problem | Solution |
|---|---|
| The exe does not open / closes at once | look at `C:\Users\<name>\.financial_platform\farsight.log` |
| Forgot password or lost the phone | the administrator resets the code (`manage.py reset-otp`) or unlocks the account (`manage.py unlock`). Desktop: delete the folder `C:\Users\<name>\.financial_platform` to start again with a new account (and the original database) |
| A page shows *n/a* or *No prices in the selected period* | the source has no data for that security in that period: choose a longer period |
| Back to the login page while working | the session expired (8 hours): sign in again |
