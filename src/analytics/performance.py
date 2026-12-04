"""
Risk-adjusted performance: HOW MUCH return per unit of risk.

Each ratio combines a return measure (from returns.py) with a risk measure
(from risk.py): nothing is computed twice.
    - Sharpe       return over total risk (volatility)
    - Sortino      return over downside risk (downside deviation)
    - Treynor      return over systematic risk (beta)
    - Information  extra return vs benchmark over tracking error
    - Calmar       return over the worst loss (max drawdown)
    - CAPM regression: alpha, beta and their statistical significance

All functions are PURE and work with a Series (one security) or a DataFrame
(one column per security). The benchmark is always a Series.

Risk-free rate (rf): an ANNUAL rate as a number (e.g. 0.03 for 3%), default 0.
Where it comes from (typed by the user, or read from the DB by the service)
is decided by the caller, never here. Every function passes rf through
_check_rf(): that is the ONLY place to change to support new kinds of rf
(e.g. a time series of rates from the DB).
"""

from numbers import Real  # >> Importa Real, la "classe astratta" di tutti i numeri reali (int, float e anche quelli di numpy), usata per controllare che il tasso senza rischio sia un numero.

import numpy as np  # >> Importa numpy con il nome np; qui serve np.errstate, per non mostrare avvisi nelle divisioni per zero.
import pandas as pd  # >> Importa pandas con il nome pd, per affiancare le serie e costruire i risultati.
from scipy import stats as scipy_stats    # named like this to avoid confusion with our stats.py  # >> Importa stats di scipy rinominato scipy_stats, come dice il commento degli autori per non confonderlo con il nostro stats.py; servono linregress (la regressione lineare) e la distribuzione t.

from src.analytics.returns import (  # >> Importa da returns.py, sulla riga seguente, ...
    PERIODS_PER_YEAR, annualized_return, simple_returns, annual_to_period_rate,  # >> ... i periodi in un anno, il rendimento annualizzato composto, i rendimenti semplici e la conversione da tasso annuo a tasso per periodo; come dice la docstring, ogni rapporto combina una misura di rendimento con una di rischio senza ricalcolare niente.
)
from src.analytics.risk import (  # >> Importa da risk.py, sulla riga seguente, ...
    volatility, downside_deviation, max_drawdown, beta, tracking_error,  # >> ... volatilità, downside deviation, massimo drawdown, beta e tracking error, cioè le misure di rischio dei rapporti.
)


def _check_rf(rf):  # >> FUNZIONE: unico punto di ingresso del tasso senza rischio, come dice la docstring: oggi accetta un tasso annuo come numero e lo restituisce come float; per supportare in futuro una serie di tassi presa dal database basta estendere questa funzione, senza toccare i rapporti; la usano tutte le funzioni di questo file; nella dashboard non si vede. HOW TO SAY IT: "_check_rf is the single entry point for the risk-free rate. Today it accepts an annual number; supporting a time series of rates would only require changing this function."
    """
    Single entry point for the risk-free rate. Today it accepts an annual rate
    as a number. To support a time series of rates in the future (e.g. T-bill
    yields from the DB), extend THIS function: the ratios below need no change.
    """
    if isinstance(rf, Real) and not isinstance(rf, bool):  # >> Se rf è un numero reale ma non un booleano (in Python True e False sono anche numeri, 1 e 0, quindi vanno esclusi a parte), ...
        return float(rf)  # >> ... il chiamante riceve il tasso come float.
    raise TypeError(  # >> Altrimenti solleva un TypeError, l'errore per un tipo sbagliato, con un messaggio che spiega ...
        "rf must be an annual rate as a number (e.g. 0.03). "  # >> ... che rf deve essere un tasso annuo come numero, per esempio 0.03, ...
        "A time-varying rf (e.g. a Series from the DB) is not supported yet: "  # >> ... che un rf variabile nel tempo, come una serie dal database, non è ancora supportato, ...
        "extend _check_rf() in performance.py to add it."  # >> ... e dove intervenire per aggiungerlo.
    )


def sharpe_ratio(returns, rf=0.0, freq="D"):  # >> FUNZIONE: calcola lo Sharpe ratio, (rendimento annualizzato - tasso senza rischio) / volatilità annualizzata: quanto rendimento in più del tasso senza rischio si ottiene per ogni unità di rischio; la chiamano equity.py, _common.py e compare.summary_table; nella dashboard è il numero "Sharpe" (con rf del 2% di config.RISK_FREE). HOW TO SAY IT: "sharpe_ratio is the annualised return above the risk-free rate, divided by the annualised volatility: the extra return earned for each unit of total risk."
    """Sharpe ratio:  (annualized return - rf) / annualized volatility"""
    rf = _check_rf(rf)  # >> Controlla e converte il tasso senza rischio.
    return (annualized_return(returns, freq) - rf) / volatility(returns, freq)  # >> Il chiamante riceve il rapporto: per esempio 10% di rendimento, 2% di rf e 16% di volatilità danno (0.10 - 0.02) / 0.16 = 0.5.


def sortino_ratio(returns, rf=0.0, freq="D"):  # >> FUNZIONE: calcola il Sortino ratio, come lo Sharpe ma dividendo per la downside deviation, cioè solo per la volatilità "cattiva" sotto rf, perché le sorprese positive non sono un rischio; oggi lo usano solo i test; nella dashboard non si vede. HOW TO SAY IT: "sortino_ratio is like the Sharpe ratio, but it divides only by the downside deviation, because upside surprises are not a risk."
    """Sortino ratio:  (annualized return - rf) / downside deviation below rf"""
    rf = _check_rf(rf)  # >> Controlla il tasso.
    return (annualized_return(returns, freq) - rf) / downside_deviation(returns, rf, freq)  # >> Il chiamante riceve (rendimento annualizzato - rf) diviso la downside deviation sotto rf.


def treynor_ratio(returns, benchmark, rf=0.0, freq="D"):  # >> FUNZIONE: calcola il Treynor ratio, (rendimento annualizzato - rf) / beta: il rendimento per unità di rischio sistematico, quello legato al mercato; oggi lo usano solo i test; nella dashboard non si vede. HOW TO SAY IT: "treynor_ratio divides the excess return by the beta, so it measures the return per unit of market risk."
    """Treynor ratio:  (annualized return - rf) / beta vs the benchmark"""
    rf = _check_rf(rf)  # >> Controlla il tasso.
    return (annualized_return(returns, freq) - rf) / beta(returns, benchmark)  # >> Il chiamante riceve il rapporto, con il beta calcolato rispetto all'indice.


def information_ratio(returns, benchmark, freq="D"):  # >> FUNZIONE: calcola l'Information ratio, (rendimento annualizzato del titolo - rendimento annualizzato dell'indice) / tracking error: quanto rendimento in più dell'indice per ogni unità di scostamento dall'indice, come dice la docstring; oggi lo usano solo i test; nella dashboard non si vede. HOW TO SAY IT: "information_ratio is the extra return over the benchmark divided by the tracking error, a typical measure for active fund managers."
    """
    Information ratio:
        (annualized return - benchmark annualized return) / tracking error
    How much extra return vs the benchmark, per unit of deviation from it.
    """
    excess = annualized_return(returns, freq) - annualized_return(benchmark, freq)  # >> Il rendimento in eccesso: annualizzato del titolo meno annualizzato dell'indice.
    return excess / tracking_error(returns, benchmark, freq)  # >> Il chiamante riceve l'eccesso diviso il tracking error.


def calmar_ratio(prices, freq="D"):  # >> FUNZIONE: calcola il Calmar ratio, rendimento annualizzato / valore assoluto del massimo drawdown; riceve i PREZZI e non i rendimenti, perché il drawdown si misura sui prezzi, come dice la docstring; oggi lo usano solo i test; nella dashboard non si vede. HOW TO SAY IT: "calmar_ratio divides the annualised return by the worst loss from a peak, so it measures the return per unit of maximum pain."
    """
    Calmar ratio:  annualized return / |max drawdown|

    Takes PRICES (not returns), because the drawdown is measured on prices.
    """
    returns = simple_returns(prices)  # >> Calcola i rendimenti semplici dai prezzi.
    return annualized_return(returns, freq) / abs(max_drawdown(prices))  # >> Il chiamante riceve il rendimento annualizzato diviso il drawdown massimo in valore assoluto (abs toglie il segno meno).


def capm_regression(returns, benchmark, rf=0.0, freq="D"):  # >> FUNZIONE: fa la regressione del CAPM, cioè cerca la retta che meglio spiega i rendimenti in eccesso del titolo con quelli dell'indice, (r - rf) = alpha + beta × (r indice - rf) + errore, e restituisce per ogni titolo alpha annualizzato, beta, le loro statistiche t, il p-value di alpha, l'R² e il numero di date, come elenca la docstring; oggi la usano solo i test; nella dashboard non si vede. HOW TO SAY IT: "capm_regression regresses the excess returns of the security on those of the market. Alpha is the return not explained by the market, beta its sensitivity, and the t-statistics tell whether they are statistically significant."
    """
    CAPM regression of excess returns on the benchmark's excess returns:

        (r - rf) = alpha + beta * (r_benchmark - rf) + error

    Returns, for each security:
        alpha          annualized alpha (Jensen's alpha): return not explained by the market
        beta           sensitivity to the market
        alpha_tstat    t-statistic of alpha (|t| > 2 -> roughly significant at 5%)
        alpha_pvalue   p-value of alpha
        beta_tstat     t-statistic of beta
        r_squared      share of the security's risk explained by the market (0 to 1)
        observations   number of dates used
    """
    periods = PERIODS_PER_YEAR[freq]  # >> Il numero di periodi in un anno, per annualizzare alpha.
    rf_per_period = annual_to_period_rate(_check_rf(rf), freq)  # >> Il tasso senza rischio di un singolo periodo, controllato e convertito dal tasso annuo.

    def one_regression(r):  # >> FUNZIONE: definita dentro capm_regression, fa la regressione per un solo titolo r e restituisce una Series con i risultati; la chiamano le righe in fondo, una volta o una per colonna. HOW TO SAY IT: "one_regression runs the CAPM regression for a single security and returns its alpha, beta and statistics."
        both = pd.concat([r, benchmark], axis=1).dropna()    # dates where both exist  # >> Affianca titolo e indice e tiene solo le date in cui ci sono entrambi, come dice il commento degli autori.
        y = both.iloc[:, 0] - rf_per_period                    # security excess return  # >> y: i rendimenti in eccesso del titolo, cioè meno il tasso senza rischio del periodo.
        x = both.iloc[:, 1] - rf_per_period                    # market excess return  # >> x: i rendimenti in eccesso del mercato.
        fit = scipy_stats.linregress(x, y)                           # ordinary least squares  # >> linregress calcola la retta dei minimi quadrati (ordinary least squares, come dice il commento degli autori): l'intercetta è alpha, la pendenza è beta, e dà anche gli errori standard e la correlazione.

        n = len(both)  # >> Il numero di date usate.
        with np.errstate(divide="ignore", invalid="ignore"):   # perfect fit -> stderr 0  # >> np.errstate(divide="ignore", invalid="ignore") spegne gli avvisi delle divisioni per zero dentro questo blocco: come dice il commento degli autori, con un adattamento perfetto l'errore standard è 0.
            alpha_t = fit.intercept / fit.intercept_stderr  # >> La statistica t di alpha: alpha diviso il suo errore standard; più è grande in valore assoluto, più alpha è "vero" e non un caso.
            beta_t = fit.slope / fit.stderr  # >> La statistica t di beta, allo stesso modo.
        alpha_p = 2 * scipy_stats.t.sf(abs(alpha_t), df=n - 2)       # two-sided p-value  # >> Il p-value di alpha a due code, come dice il commento degli autori: la probabilità di vedere un alpha così lontano da zero per puro caso; t.sf è la "funzione di sopravvivenza" della t con n - 2 gradi di libertà.
        return pd.Series({  # >> one_regression restituisce una Series con: ...
            "alpha": fit.intercept * periods,  # >> ... alpha annualizzato, l'intercetta per periodo moltiplicata per i periodi in un anno, ...
            "beta": fit.slope,  # >> ... beta, la pendenza, ...
            "alpha_tstat": alpha_t,  # >> ... la t di alpha, ...
            "alpha_pvalue": alpha_p,  # >> ... il p-value di alpha, ...
            "beta_tstat": beta_t,  # >> ... la t di beta, ...
            "r_squared": fit.rvalue ** 2,  # >> ... l'R², il quadrato della correlazione: la parte del rischio del titolo spiegata dal mercato, da 0 a 1, ...
            "observations": n,  # >> ... e il numero di osservazioni.
        })

    if isinstance(returns, pd.Series):  # >> Se i rendimenti sono una sola Series, ...
        return one_regression(returns)  # >> ... il chiamante riceve i risultati di quel titolo.
    # one row per security
    return pd.DataFrame({col: one_regression(returns[col]) for col in returns.columns}).T  # >> Altrimenti, come dice il commento degli autori, una riga per titolo: costruisce una tabella con una colonna per titolo e la ruota con .T (trasposta), così i titoli diventano le righe.
