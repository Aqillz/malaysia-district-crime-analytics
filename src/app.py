"""Interactive dashboard for the committed district rate snapshots."""

import json
import math
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
LABELS = {"assault": "Violent (assault)", "property": "Property"}

st.set_page_config(page_title="Malaysia District Crime Atlas", page_icon="🗺️", layout="wide")


@st.cache_data
def load_data() -> tuple[pd.DataFrame, dict]:
    """Load local, versioned data without contacting external services."""
    rates = pd.read_parquet(DATA / "crime_rates.parquet")
    boundaries = json.loads((DATA / "districts.geojson").read_text(encoding="utf-8"))
    return rates, boundaries


def make_map(rows: pd.DataFrame, boundaries: dict, scope: str, state: str) -> go.Figure:
    """Draw matched administrative groups with unmatched districts in gray."""
    features = []
    for feature in boundaries["features"]:
        props = feature["properties"]
        district_state = props["state"]
        region = (
            "Sarawak" if district_state == "Sarawak" else
            "Sabah" if district_state == "Sabah" else
            "Labuan" if district_state == "W.P. Labuan" else "Peninsular Malaysia"
        )
        if (scope == "All regions" or scope == region) and (state == "All states" or state == district_state):
            features.append(feature)
    geo = {"type": "FeatureCollection", "features": features}
    expanded = rows.assign(admin_district=rows["admin_districts"].str.split("|")).explode("admin_district")
    expanded["location_id"] = expanded["state"] + "|" + expanded["admin_district"]
    ids = {feature["properties"]["location_id"] for feature in features}
    expanded = expanded[expanded["location_id"].isin(ids)]
    fig = go.Figure()
    fig.add_trace(go.Choroplethmap(
        geojson=geo, locations=list(ids), z=[0] * len(ids), featureidkey="properties.location_id",
        colorscale=[[0, "#dce3e8"], [1, "#dce3e8"]], showscale=False,
        marker={"line": {"color": "#ffffff", "width": 0.5}}, hoverinfo="skip",
    ))
    fig.add_trace(go.Choroplethmap(
        geojson=geo, locations=expanded["location_id"], z=expanded["crimes_per_10k"],
        featureidkey="properties.location_id", colorscale="Viridis",
        zmin=0, colorbar={"title": {"text": "Per 10,000"}, "thickness": 13},
        customdata=expanded[["district", "state", "crimes", "population", "police_districts"]].to_numpy(),
        hovertemplate=(
            "<b>%{customdata[0]}</b><br>%{customdata[1]}<br>"
            "Rate: %{z:.2f} per 10,000<br>Crimes: %{customdata[2]:,}<br>"
            "Population: %{customdata[3]:,}<br>Police districts: %{customdata[4]}<extra></extra>"
        ),
        marker={"line": {"color": "#ffffff", "width": 0.5}},
    ))
    bounds = [shape(feature["geometry"]).bounds for feature in features]
    if bounds:
        west, south = min(b[0] for b in bounds), min(b[1] for b in bounds)
        east, north = max(b[2] for b in bounds), max(b[3] for b in bounds)
        span = max(east - west, (north - south) * 1.6, 0.1)
        zoom = max(2.5, min(9.0, math.log2(360 / span) - 0.65))
        center = {"lon": (west + east) / 2, "lat": (south + north) / 2}
    else:
        zoom, center = 3.5, {"lon": 109, "lat": 4}
    fig.update_layout(
        map={"style": "white-bg", "center": center, "zoom": zoom},
        margin={"l": 0, "r": 0, "t": 0, "b": 0}, height=510,
        paper_bgcolor="#f4f7f9", uirevision=f"{scope}-{state}",
    )
    return fig


def make_ranking(rows: pd.DataFrame) -> go.Figure:
    """Show the ten highest estimated rates in the current selection."""
    top = rows.nlargest(10, "crimes_per_10k").sort_values("crimes_per_10k")
    labels = top["district"] + ", " + top["state"]
    fig = go.Figure(go.Bar(
        x=top["crimes_per_10k"], y=labels, orientation="h",
        marker_color="#258a86", text=top["crimes_per_10k"].map(lambda x: f"{x:.2f}"),
        textposition="outside", cliponaxis=False,
        hovertemplate="%{y}<br>%{x:.2f} per 10,000<extra></extra>",
    ))
    fig.update_layout(
        height=510, margin={"l": 5, "r": 35, "t": 15, "b": 25},
        xaxis={"title": "Crimes per 10,000 residents", "rangemode": "tozero", "gridcolor": "#e5ebef"},
        yaxis={"automargin": True}, showlegend=False, paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


rates, boundaries = load_data()
st.markdown(
    """<style>
    .atlas-kicker {color:#16766f;font-size:0.76rem;font-weight:700;letter-spacing:0.16em}
    .atlas-title {font-size:2.5rem;line-height:1.12;font-weight:750;margin:0.3rem 0;color:inherit}
    .atlas-sub {font-size:1.05rem;color:inherit;opacity:0.78;margin:0.4rem 0 1.3rem}
    [data-testid="stMetric"] {border:1px solid #91a9b34d;border-radius:12px;padding:14px 16px}
    </style>""",
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="atlas-kicker">PUBLIC DATA ATLAS</div>'
    '<div class="atlas-title">Malaysia District Crime Atlas</div>'
    '<div class="atlas-sub">Population-adjusted estimates from PDRM and DOSM district data</div>',
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Explore data")
    year = st.selectbox("Year", sorted(rates["year"].unique(), reverse=True))
    category = st.radio("Crime category", list(LABELS), format_func=LABELS.get)
    scope = st.selectbox("Region", ["All regions", "Sarawak", "Peninsular Malaysia", "Sabah", "Labuan"])
    state_options = rates if scope == "All regions" else rates[rates["region"] == scope]
    state = st.selectbox("State or territory", ["All states", *sorted(state_options["state"].unique())])
    st.divider()
    st.caption("Source snapshots: crime 2016 to 2023, population 2020 to 2026. Rates use overlapping years only.")

selected = rates[(rates["year"] == year) & (rates["category"] == category)]
if scope != "All regions":
    selected = selected[selected["region"] == scope]
if state != "All states":
    selected = selected[selected["state"] == state]

if selected.empty:
    st.info("No matched district groups are available for this selection.")
    st.stop()

crimes = int(selected["crimes"].sum())
population = int(selected["population"].sum())
metric1, metric2, metric3, metric4 = st.columns(4)
metric1.metric("Recorded crimes", f"{crimes:,}")
metric2.metric("Mapped population", f"{population:,}")
metric3.metric("Estimated rate per 10,000", f"{crimes / population * 10000:.2f}")
metric4.metric("Mapped groups", f"{len(selected):,}")

map_column, rank_column = st.columns([1.35, 1], gap="large")
with map_column:
    st.subheader("District map")
    st.caption("Gray areas have no mapped estimate. Hover over a colored district for details.")
    st.plotly_chart(make_map(selected, boundaries, scope, state), use_container_width=True, config={"displayModeBar": False})
with rank_column:
    st.subheader("Highest estimated rates")
    st.caption("Up to 10 mapped groups in the current selection.")
    st.plotly_chart(make_ranking(selected), use_container_width=True, config={"displayModeBar": False})

with st.expander("How to read these estimates"):
    st.write(
        "PDRM police districts and DOSM administrative districts have different boundaries. "
        "The crosswalk combines selected police districts into administrative groups. "
        "Name matches and provisional assignments are approximations. A rate shown on a group "
        "with multiple administrative districts applies to the combined population."
    )
    st.write(
        "OpenDOSM defines these crime counts as actual crimes where a conviction was secured. "
        "Unreported crimes are absent. Rates describe the data and cannot establish individual risk."
    )
    st.markdown(
        "[Crime source](https://open.dosm.gov.my/data-catalogue/crime_district) · "
        "[Population source](https://open.dosm.gov.my/data-catalogue/population_district) · "
        "[Boundary source](https://github.com/dosm-malaysia/data-open/tree/main/datasets/geodata)"
    )

st.subheader("District data")
display = selected[["district", "state", "police_districts", "crimes", "population", "crimes_per_10k",
                    "has_provisional_mapping"]].sort_values("crimes_per_10k", ascending=False)
st.dataframe(
    display, hide_index=True, use_container_width=True,
    column_config={"crimes_per_10k": st.column_config.NumberColumn("Crimes per 10,000", format="%.2f")},
)
st.download_button(
    "Download selected data", display.to_csv(index=False).encode("utf-8"),
    file_name=f"malaysia_crime_{year}_{category}.csv", mime="text/csv",
)
st.caption("Crime and population: PDRM and DOSM via OpenDOSM, CC BY 4.0. Boundaries: DOSM Open Data License.")
