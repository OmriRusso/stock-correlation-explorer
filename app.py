"""The Streamlit page. It only handles input and display: data.py and
calculations.py do the work. Run it with: streamlit run app.py"""

from pathlib import Path

import altair as alt
import streamlit as st

import calculations as calc
import data

DEFAULT_TICKERS = ["TSM", "ASML", "NVDA", "MU", "AMAT", "KO", "GLD"]
# About six months, counted in rows of the changes table.
ROLLING_WINDOW = {"Weekly": 26, "Daily": 126}


@st.cache_data(ttl=600, show_spinner="Downloading prices...")
def load_prices(tickers, years):
    """Remember a download for 10 minutes, so each click does not repeat it."""
    return data.download_prices(tickers, years)


def add_ticker_box(text=""):
    """Add one ticker box. Each box has its own number, so removing one box
    does not mix up the text in the others."""
    number = st.session_state.next_box
    st.session_state.next_box += 1
    st.session_state.boxes.append(number)
    st.session_state[f"ticker_{number}"] = text


def remove_ticker_box(number):
    st.session_state.boxes.remove(number)


def show_ticker_boxes():
    """Draw one small box per ticker and return the tickers typed into them."""
    # session_state is Streamlit's memory: the script reruns on every click.
    if "boxes" not in st.session_state:
        st.session_state.boxes = []
        st.session_state.next_box = 0
        for ticker in DEFAULT_TICKERS:
            add_ticker_box(ticker)

    typed = []
    # A horizontal container moves boxes to a new line when the row is full.
    with st.container(horizontal=True, gap="small", key="tickers"):
        for number in st.session_state.boxes:
            with st.container(horizontal=True, gap=None, width=132):
                typed.append(
                    st.text_input(
                        "Ticker",
                        key=f"ticker_{number}",
                        placeholder="Ticker",
                        label_visibility="collapsed",
                        width=105,
                    )
                )
                st.button(
                    "",
                    icon=":material/close:",
                    key=f"remove_{number}",
                    help="Remove this ticker",
                    type="tertiary",
                    on_click=remove_ticker_box,
                    args=(number,),
                )
        st.button("Add ticker", icon=":material/add:", on_click=add_ticker_box)
    return data.parse_tickers(" ".join(typed))


def show_pairs(pairs):
    """Show each pair as a small card with its correlation."""
    for column, pair in zip(st.columns(3), pairs.to_dict("records")):
        name = f"{pair['Stock 1']} and {pair['Stock 2']}"
        column.metric(name, f"{pair['Correlation']:.2f}", border=True)


def draw_heatmap(correlations):
    """Orange = move together, blue = opposite directions, dark grey = unrelated."""
    order = list(correlations.columns)
    # Shrink the text on narrow screens so it always fits inside its square.
    text_size = alt.expr(f"min(14, 0.36 * width / {len(order)})")
    # Altair needs one row per cell, not a square table.
    cells = (
        correlations.rename_axis(index="Stock 1", columns=None)
        .reset_index()
        .melt(id_vars="Stock 1", var_name="Stock 2", value_name="Correlation")
    )
    base = alt.Chart(cells).encode(
        x=alt.X(
            "Stock 2:N",
            sort=order,
            title=None,
            # Show every ticker, centred under its column.
            axis=alt.Axis(
                labelAngle=0, labelOverlap=False, labelFlush=False, labelFontSize=text_size
            ),
        ),
        y=alt.Y("Stock 1:N", sort=order, title=None, axis=alt.Axis(labelFlush=False)),
        tooltip=["Stock 1", "Stock 2", alt.Tooltip("Correlation", format=".2f")],
    )
    squares = base.mark_rect(stroke="black", strokeWidth=3, cornerRadius=6).encode(
        color=alt.Color(
            "Correlation:Q",
            # Fixed from -1 to 1, so colours mean the same thing on every run.
            scale=alt.Scale(
                domain=[-1, 0, 1],
                range=["#3987e5", "#2a2a2e", "#f0653a"],
                interpolate="rgb",
            ),
            legend=alt.Legend(orient="bottom", title=None),
        )
    )
    numbers = base.mark_text(fontSize=text_size).encode(
        text=alt.Text("Correlation:Q", format=".2f"),
        color=alt.condition(
            "abs(datum.Correlation) > 0.85", alt.value("black"), alt.value("white")
        ),
    )
    return (squares + numbers).properties(height=120 + 45 * len(order))


def draw_rolling(rolling, label):
    """Line chart of one pair's correlation over time."""
    points = rolling.rename("Correlation").rename_axis("Date").reset_index()
    line = (
        alt.Chart(points)
        .mark_line(strokeWidth=2, color="#9be15d")
        .encode(
            x=alt.X("Date:T", title=None),
            y=alt.Y("Correlation:Q", scale=alt.Scale(domain=[-1, 1]), title=label),
            tooltip=["Date:T", alt.Tooltip("Correlation", format=".2f")],
        )
    )
    zero = alt.Chart().mark_rule(color="#888888", strokeDash=[4, 4]).encode(y=alt.datum(0))
    return zero + line


st.set_page_config(page_title="Stock Correlation Explorer", layout="wide")
st.html(Path(__file__).parent / "style.css")

with st.container(key="hero"):
    st.title("Stock Correlation Explorer", anchor=False)
    st.write(
        "If I own several stocks, am I really spreading my risk, "
        "or making the same bet several times?"
    )

# --- Inputs. The page updates as soon as one of them changes. ---
with st.container(border=True, key="controls"):
    tickers = show_ticker_boxes()
    with st.container(horizontal=True, gap="large"):
        years = st.segmented_control(
            "Years of history", [2, 3, 5, 10], default=5, required=True
        )
        frequency = st.segmented_control(
            "Price changes",
            ["Weekly", "Daily"],
            default="Weekly",
            required=True,
            help="Weekly is safer when stocks trade in different countries, because "
            "those markets close at different times of day.",
        )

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
st.subheader("Most similar pairs")
show_pairs(pairs.head(3))
st.subheader("Least similar pairs")
show_pairs(pairs.tail(3).iloc[::-1])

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

st.divider()
st.caption(
    "This page describes past prices only. It does not predict prices or "
    "recommend buying or selling."
)
