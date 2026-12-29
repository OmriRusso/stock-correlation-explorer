"""Download prices from Yahoo Finance. This is the only file that uses the internet."""

import pandas as pd
import yfinance as yf


class DownloadError(Exception):
    """Raised when no prices at all could be downloaded."""


def parse_tickers(text):
    """Turn 'tsm, KO tsm' into ['TSM', 'KO']: capital letters, no repeats."""
    tickers = text.upper().replace(",", " ").split()
    return list(dict.fromkeys(tickers))  # a dict keeps the order and drops repeats


def download_prices(tickers, years):
    """Download daily closing prices.

    Returns two things:
    - a table with one row per day and one column per ticker that worked
    - a list of the tickers that returned no prices

    Prices are in each stock's own currency. They are adjusted for dividends
    and splits, so a 2-for-1 split does not look like a 50% fall.
    """
    try:
        raw = yf.download(
            tickers,
            start=pd.Timestamp.today().normalize() - pd.DateOffset(years=years),
            auto_adjust=True,
            progress=False,
        )
    except Exception as error:
        raise DownloadError(f"The download from Yahoo Finance failed: {error}") from error

    if raw is None or raw.empty or "Close" not in raw:
        raise DownloadError(
            "Yahoo Finance returned no prices. Check the tickers and your internet "
            "connection, then try again."
        )

    # reindex keeps the user's order and adds an empty column for a missing ticker.
    closes = raw["Close"].reindex(columns=tickers)
    failed = [ticker for ticker in tickers if closes[ticker].isna().all()]
    prices = closes.drop(columns=failed).dropna(how="all")

    if prices.empty:
        raise DownloadError(
            "Yahoo Finance returned no prices for: " + ", ".join(failed) + ". Check the "
            "tickers and your internet connection, then try again."
        )
    return prices, failed
