"""The maths. Nothing here uses the internet or Streamlit, so it is easy to test."""

import pandas as pd

# Roughly one year of data, with a little room for holidays. With much less, a
# correlation is mostly noise.
MIN_CHANGES = {"Weekly": 50, "Daily": 240}


def price_changes(prices, frequency="Weekly"):
    """Turn daily prices into % changes, as fractions (0.02 means +2%)."""
    if frequency == "Weekly":
        last_day = prices.index[-1]
        # Take the last price of each week. Weeks end on Friday.
        prices = prices.resample("W-FRI").last()
        # Drop the current week if it has not finished yet.
        prices = prices[prices.index <= last_day]
    # fill_method=None: a missing price stays missing instead of being guessed.
    return prices.pct_change(fill_method=None).iloc[1:]


def find_short_histories(changes, minimum):
    """Return the tickers that have fewer than `minimum` price changes."""
    counts = changes.count()
    return list(counts[counts < minimum].index)


def keep_shared_dates(changes):
    """Keep only dates where every stock has a change, so all pairs are comparable."""
    return changes.dropna()


def rank_pairs(correlations):
    """List every pair of stocks once, from most to least similar."""
    tickers = list(correlations.columns)
    rows = []
    for i, first in enumerate(tickers):
        for second in tickers[i + 1:]:
            rows.append(
                {
                    "Stock 1": first,
                    "Stock 2": second,
                    "Correlation": correlations.loc[first, second],
                }
            )
    pairs = pd.DataFrame(rows)
    return pairs.sort_values("Correlation", ascending=False, ignore_index=True)


def rolling_correlation(changes, first, second, window):
    """Correlation of one pair, recalculated over a moving window of `window` rows."""
    return changes[first].rolling(window).corr(changes[second]).dropna()
