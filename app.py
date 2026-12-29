"""The Streamlit page. It only handles input and display: data.py and
calculations.py do the work. Run it with: streamlit run app.py"""

import altair as alt
import streamlit as st

import calculations as calc
import data

DEFAULT_TICKERS = "TSM, ASML, NVDA, MU, AMAT, KO, GLD"
# About six months, counted in rows of the changes table.
ROLLING_WINDOW = {"Weekly": 26, "Daily": 126}


@st.cache_data(ttl=600, show_spinner="Downloading prices...")
def load_prices(tickers, years):
    """Remember a download for 10 minutes, so each click does not repeat it."""
    return data.download_prices(tickers, years)


def draw_heatmap(correlations):
    """Red = move together, blue = move in opposite directions, grey = unrelated."""
    order = list(correlations.columns)
    # Altair needs one row per cell, not a square table.
    cells = (
        correlations.rename_axis(index="Stock 1", columns=None)
        .reset_index()
        .melt(id_vars="Stock 1", var_name="Stock 2", value_name="Correlation")
    )
    base = alt.Chart(cells).encode(
        x=alt.X("Stock 2:N", sort=order, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Stock 1:N", sort=order, title=None),
        tooltip=["Stock 1", "Stock 2", alt.Tooltip("Correlation", format=".2f")],
    )
    squares = base.mark_rect(stroke="white", strokeWidth=2).encode(
        color=alt.Color(
            "Correlation:Q",
            # Fixed from -1 to 1, so colours mean the same thing on every run.
            scale=alt.Scale(domain=[-1, 0, 1], range=["#1f5fbf", "#efefef", "#c93434"]),
        )
    )
    numbers = base.mark_text(fontSize=14).encode(
        text=alt.Text("Correlation:Q", format=".2f"),
        color=alt.condition(
            "abs(datum.Correlation) > 0.85", alt.value("white"), alt.value("black")
        ),
    )
    return (squares + numbers).properties(height=80 + 45 * len(order))


def draw_rolling(rolling, label):
    """Line chart of one pair's correlation over time."""
    points = rolling.rename("Correlation").rename_axis("Date").reset_index()
    line = (
        alt.Chart(points)
        .mark_line(strokeWidth=2, color="#2a78d6")
        .encode(
            x=alt.X("Date:T", title=None),
            y=alt.Y("Correlation:Q", scale=alt.Scale(domain=[-1, 1]), title=label),
            tooltip=["Date:T", alt.Tooltip("Correlation", format=".2f")],
        )
    )
    zero = alt.Chart().mark_rule(color="#888888", strokeDash=[4, 4]).encode(y=alt.datum(0))
    return zero + line


st.set_page_config(page_title="Stock Correlation Explorer", layout="wide")
st.title("Stock Correlation Explorer")
st.write(
    "If I own several stocks, am I really spreading my risk, "
    "or making the same bet several times?"
)
st.caption(
    "This page describes past prices only. It does not predict prices or "
    "recommend buying or selling."
)

# --- Inputs. A form waits for the button, so typing does not trigger downloads. ---
with st.sidebar.form("inputs"):
    ticker_text = st.text_input("Tickers, separated by commas", DEFAULT_TICKERS)
    years = st.selectbox("Years of history", [2, 3, 5, 10], index=2)
    frequency = st.radio(
        "Price changes",
        ["Weekly", "Daily"],
        help="Weekly is safer when stocks trade in different countries, because "
        "those markets close at different times of day.",
    )
    st.form_submit_button("Update")

tickers = data.parse_tickers(ticker_text)
if len(tickers) < 2:
    st.error("Enter at least two different tickers.")
    st.stop()

# --- Download ---
try:
    prices, failed = load_prices(tickers, years)
except data.DownloadError as error:
    st.error(str(error))
    st.stop()

if failed:
    st.warning(
        "Left out, because Yahoo Finance returned no prices: "
        + ", ".join(failed)
        + ". The ticker may be wrong, or the download may have failed."
    )

# --- Prepare the changes ---
minimum = calc.MIN_CHANGES[frequency]
changes = calc.price_changes(prices, frequency)

short = calc.find_short_histories(changes, minimum)
if short:
    st.warning(
        f"Left out, because they have fewer than {minimum} {frequency.lower()} changes "
        "(about one year): " + ", ".join(short)
    )
    changes = changes.drop(columns=short)

if changes.shape[1] < 2:
    st.error("Fewer than two stocks have enough data, so there is nothing to compare.")
    st.stop()

changes = calc.keep_shared_dates(changes)
if len(changes) < minimum:
    st.error(
        f"These stocks share only {len(changes)} {frequency.lower()} changes and at "
        f"least {minimum} are needed. Remove the stock with the shortest history."
    )
    st.stop()

st.caption(
    f"Based on {len(changes)} {frequency.lower()} % changes that all stocks share, from "
    f"{changes.index[0]:%d %b %Y} to {changes.index[-1]:%d %b %Y}. Prices are in each "
    "stock's own currency and adjusted for dividends and splits. Source: Yahoo Finance."
)
if frequency == "Daily":
    st.info(
        "Daily changes can make stocks from different countries look less similar "
        "than they are, because their markets close at different times."
    )

# --- Results ---
correlations = changes.corr()

st.header("How similarly do the stocks move?")
st.write("1 means they move together, 0 means no clear link, -1 means opposite directions.")
st.altair_chart(draw_heatmap(correlations), width="stretch")

pairs = calc.rank_pairs(correlations)
number_format = {"Correlation": st.column_config.NumberColumn(format="%.2f")}
left, right = st.columns(2)
left.subheader("Most similar pairs")
left.dataframe(pairs.head(3), hide_index=True, column_config=number_format)
right.subheader("Least similar pairs")
right.dataframe(
    pairs.tail(3).iloc[::-1], hide_index=True, column_config=number_format
)

st.header("One pair over time")
names = list(changes.columns)
left, right = st.columns(2)
first = left.selectbox("First stock", names)
second = right.selectbox("Second stock", [name for name in names if name != first])
window = ROLLING_WINDOW[frequency]
rolling = calc.rolling_correlation(changes, first, second, window)
st.altair_chart(draw_rolling(rolling, f"{first} and {second}"), width="stretch")
st.caption(
    f"Each point uses the {window} {frequency.lower()} changes up to that date "
    "(about six months)."
)
