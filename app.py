import os
import time
from datetime import datetime, date, time as dt_time

import streamlit as st
import pandas as pd
import requests
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import pydeck as pdk
from urllib.parse import quote_plus


st.set_page_config(
    page_title="Try Before You Die! – Explore the  World's Greatest Restaurants",
    page_icon="🍽️",
    layout="wide"
)

API_URL = "https://worlds-best-restaurants.p.rapidapi.com/list"
HEADERS = {
    "x-rapidapi-key": "6337294ba3msh93e7b2d005fc63fp1d3706jsne16c63011779",
    "x-rapidapi-host": "worlds-best-restaurants.p.rapidapi.com",
    "Content-Type": "application/x-www-form-urlencoded"
}

CACHE_DIR = "cache"
os.makedirs(CACHE_DIR, exist_ok=True)



def cache_path_for_year(year: int) -> str:
    return os.path.join(CACHE_DIR, f"restaurants_{year}.pkl")


def load_year_from_disk(year: int):
    """Return cached DataFrame for a year if it exists, else None."""
    path = cache_path_for_year(year)
    if os.path.exists(path):
        try:
            return pd.read_pickle(path)
        except Exception:
            return None
    return None


def save_year_to_disk(year: int, df: pd.DataFrame):

    try:
        path = cache_path_for_year(year)
        df.to_pickle(path)
    except Exception:
        pass


def parse_results(data):
    if isinstance(data, dict):
        if "result" in data and isinstance(data["result"], dict) and "data" in data["result"]:
            return data["result"]["data"]
        for k in ["data", "results", "restaurants", "items", "list"]:
            if k in data and isinstance(data[k], list):
                return data[k]
    elif isinstance(data, list):
        return data
    return []


def normalize_df(rows):
    df = pd.json_normalize(rows)
    df = df.rename(
        columns={
            "lat": "latitude",
            "lng": "longitude",
            "restaurant": "name",
            "location": "city",
        }
    )
    for col in ["year", "rank", "latitude", "longitude"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df



def fetch_year_resilient(year: int):
    cached = load_year_from_disk(year)
    if cached is not None and not cached.empty:
        return cached

    last_exc = None
    for attempt in range(1, 4):
        try:
            resp = requests.post(API_URL, headers=HEADERS, data={"year": str(year)}, timeout=25)
            resp.raise_for_status()
            rows = parse_results(resp.json())
            df_year = normalize_df(rows)
            if not df_year.empty:
                save_year_to_disk(year, df_year)
            return df_year
        except Exception as e:
            last_exc = e
            time.sleep(1.2)

    raise last_exc


def fetch_year_list(years):

    frames = []
    errs = []
    for y in sorted(years):
        try:
            df_year = fetch_year_resilient(y)
            if not df_year.empty:
                frames.append(df_year)
        except Exception as e:
            errs.append((y, str(e)))
    if frames:
        df_all = pd.concat(frames, ignore_index=True)
    else:
        df_all = pd.DataFrame()
    return df_all, errs


def make_contact_url(name, city, country):
    """Build a Google search link for reservations."""
    q = " ".join([str(x) for x in [name, city, country, "restaurant reservation"] if str(x).strip()])
    return f"https://www.google.com/search?q={quote_plus(q)}"



if "started" not in st.session_state:
    st.session_state.started = False

if "searched" not in st.session_state:
    st.session_state.searched = False

if "selected_years" not in st.session_state:
    st.session_state.selected_years = []

if "rank_range" not in st.session_state:
    st.session_state.rank_range = (1, 50)

if "bucket_list" not in st.session_state:
    st.session_state.bucket_list = pd.DataFrame(
        columns=["name", "city", "country", "eaten", "rating", "review", "contact_url", "reservation"]
    )

if "failed_years" not in st.session_state:
    st.session_state.failed_years = []


# --------------------------------------------------------
# Landing Page
# --------------------------------------------------------
if not st.session_state.started:
    st.title("🍽️ Try Before You Die!")
    st.subheader("Explore the World’s Greatest Restaurants & Build Your Own Fine Dining Bucket List!")

    st.markdown(
        """
## Welcome!
#### In 2002, the "World's 50 Best Restaurants" rankings was established and has become a world renown competition highlighting the greatest culinary institutions in the world.  Since its inception, over 1000 culinary professionals have collaborated annually to choose the 50 greatest restaurants in the world each year.  To be chosen is an incredible honor and cements a restaurant as a truly exceptional culinary experience.  This app is here to help nomadic foodies find the best of the best and put the food to the test!         

## This app helps you:

##### - Explore the yearly winners of **Top 50 Restaurants** (feel free to select multiple years and only the highest of rankings or take advantage of our "Cream of the Crop" tailored presets that highlights the highest rankings!)  **please note current version only shows winners up to 2023**
##### - See all selected restaurant locations on an interactive world map
##### - Use the search function to create of list of restaurants tailored to you and build your own personalized **restaurant bucket list**.   
##### - Track where you’ve eaten, give **star ratings**, write reviews, and get connected to restaurants direclty for reservations and more info (or some might be closed now!).  You are able to remove restaurants from your bucket list if needed. 
##### - Log **upcoming reservations** once confirmed directly with the restaurant

##### Click below to begin your culinary journey 🍷🍜
"""
    )

    if st.button("👉 Let’s Get Started"):
        st.session_state.started = True
        st.rerun()

    st.stop()




st.sidebar.header("Custom Filters")

years_available = list(range(2002, 2023 + 1))
selected_years = st.sidebar.multiselect("Select Year(s)", years_available, default=[])

rank_range = st.sidebar.slider("Select Rank Range", 1, 50, (1, 50))

if st.sidebar.button("🔎 Begin/Update Search"):
    if not selected_years:
        st.session_state.searched = False
        st.error("Please select at least one year before searching.")
    else:
        st.session_state.selected_years = selected_years
        st.session_state.rank_range = rank_range

        # store active filters
        st.session_state.last_years = selected_years.copy()
        st.session_state.last_rank = rank_range

        st.session_state.searched = True
        st.rerun()
    filters_changed = (
            st.session_state.searched and
            (
                    selected_years != st.session_state.last_years or
                    rank_range != st.session_state.last_rank
            )
    )

    if filters_changed:
        st.sidebar.warning("Filters changed since last search.")

        if st.sidebar.button("🔄 Update Search"):
            st.session_state.selected_years = selected_years
            st.session_state.rank_range = rank_range
            st.session_state.last_years = selected_years.copy()
            st.session_state.last_rank = rank_range
            st.session_state.searched = True
            st.rerun()

    if not selected_years:
        st.session_state.searched = False
        st.error("Please select at least one year before searching.")
    else:

        st.session_state.selected_years = selected_years
        st.session_state.rank_range = rank_range
        st.session_state.searched = True
        st.session_state.failed_years = []
        if "last_years" not in st.session_state:
            st.session_state.last_years = []

        if "last_rank" not in st.session_state:
            st.session_state.last_rank = (1, 50)


st.sidebar.markdown("---")
st.sidebar.subheader("🥇 Cream of the Crop Search Presets")

if st.sidebar.button("🏆 Show All Rank #1 Restaurants From Every Year"):
    st.session_state.selected_years = list(range(2002, 2024))
    st.session_state.rank_range = (1, 1)
    st.session_state.searched = True
    st.rerun()

if st.sidebar.button("⭐ Top 10 Restaurants From Every Year"):
    st.session_state.selected_years = list(range(2002, 2024))
    st.session_state.rank_range = (1, 10)
    st.session_state.searched = True
    st.rerun()


st.title("🍽️ Try Before You Die! – Explore the World's Greatest Restaurants")

df = pd.DataFrame()
errs = []

if st.session_state.searched:
    years_to_fetch = st.session_state.selected_years
    rank_range_used = st.session_state.rank_range

    with st.spinner(f"Fetching restaurants for years: {', '.join(map(str, sorted(years_to_fetch)))}"):
        df, errs = fetch_year_list(years_to_fetch)

    st.session_state.failed_years = [y for y, _ in errs]



    # filter by rank
    if not df.empty and "rank" in df.columns:
        df = df[(df["rank"] >= rank_range_used[0]) & (df["rank"] <= rank_range_used[1])]
    min_rank, max_rank = st.session_state.rank_range
    rank_text = f"{min_rank}–{max_rank}" if min_rank != max_rank else f"{min_rank}"

    year_list = ", ".join(str(y) for y in sorted(st.session_state.selected_years))
    if df.empty:
        st.warning("No restaurants found for this selection.")
        st.stop()

    st.success(
        f"Loaded {len(df)} restaurants across {df['year'].nunique()} selected year(s). "
        f"Showing rankings {rank_text} from the years {year_list}."
    )

    st.markdown("---")

    # Build year label
    year_list = ", ".join(str(y) for y in sorted(st.session_state.selected_years))


    counts = df["country"].value_counts().sort_values(ascending=True).reset_index()
    counts.columns = ["Country", "Count"]

    # Auto-size chart height based on number of countries
    fig_height = max(6, len(counts) * 0.35)
    fig, ax = plt.subplots(figsize=(12, fig_height))

    ax.barh(counts["Country"], counts["Count"])
    ax.set_xlabel("Restaurants")
    ax.set_ylabel("Country")
    ax.set_title(f"Total Ranked Restaurants per Country ({year_list})")
    ax.xaxis.set_major_locator(ticker.MaxNLocator(integer=True))

    plt.tight_layout()
    st.pyplot(fig)

    #map
    st.markdown("---")
    st.subheader("Map of Restaurant Locations")

    map_df = df.dropna(subset=["latitude", "longitude"])[
        ["latitude", "longitude", "name", "rank", "year", "country", "city"]
    ]

    if not map_df.empty:
        view_state = pdk.ViewState(
            latitude=map_df["latitude"].mean(),
            longitude=map_df["longitude"].mean(),
            zoom=2
        )

        layer = pdk.Layer(
            "ScatterplotLayer",
            data=map_df,
            get_position='[longitude, latitude]',
            get_radius=50000,
            get_color='[200, 60, 60, 200]',
            pickable=True,
        )

        tooltip = {
            "html": "<b>{name}</b><br/>Rank: {rank}<br/>Year: {year}<br/>{city}, {country}",
            "style": {"backgroundColor": "steelblue", "color": "white"},
        }

        st.pydeck_chart(pdk.Deck(initial_view_state=view_state, layers=[layer], tooltip=tooltip))
    else:
        st.info("No map coordinates available for this selection.")

    #search results for bucket list creation
    st.markdown("---")
    st.subheader("Create Bucket List")

    base_cols = ["year", "rank", "name", "city", "country"]
    select_df = df[base_cols].reset_index(drop=True)

    select_df.insert(0, "Select", False)

    st.caption("Place a check on restaurants you want for your bucket list.  Click any column to sort by that parameter if needed to organize by certain types.  Once you have made your selections please scorll down to add your selections to your bucket list.")

    edited_select = st.data_editor(
        select_df,
        use_container_width=True,
        hide_index=True,
        disabled=["year", "rank", "name", "city", "country"],
        column_config={"Select": st.column_config.CheckboxColumn("Select")},
        key="selector_table",
    )

    st.markdown("---")
    st.subheader("Your Bucket List")

    if st.button("🪣 Add Selections to Bucket List"):
        to_add = edited_select[edited_select["Select"] == True][["name", "city", "country"]]

        if not to_add.empty:
            to_add = to_add.assign(
                eaten=False,
                rating="",     # blank until chosen
                review="",
                reservation="",
                contact_url=to_add.apply(
                    lambda r: make_contact_url(r["name"], r["city"], r["country"]),
                    axis=1,
                )
            )

            current = st.session_state.bucket_list
            merged = pd.concat([current, to_add]).drop_duplicates(subset=["name", "city", "country"])
            st.session_state.bucket_list = merged.reset_index(drop=True)

            st.success(f"Added {len(to_add)} restaurants.")
        else:
            st.info("No restaurants selected.")

    #personalized bucket list
    if st.session_state.bucket_list.empty:
        st.info("Your bucket list is empty.")
    else:
        bucket = st.session_state.bucket_list.copy()
        bucket.insert(0, "Remove", False)

        star_options = ["", "⭐", "⭐⭐", "⭐⭐⭐", "⭐⭐⭐⭐", "⭐⭐⭐⭐⭐"]

        col_config = {
            "name": "Restaurant",
            "city": "City",
            "country": "Country",
            "contact_url": st.column_config.LinkColumn(
                "Check Availability",
                display_text="Contact Restaurant",
                help="Opens Google search for restaurant information."
            ),
            "eaten": st.column_config.CheckboxColumn("Eaten"),
            "rating": st.column_config.SelectboxColumn(
                "Rating (⭐)",
                options=star_options,
                help="Please rate from 1 to 5 starts.  5 starts being EXCELLENT."
            ),
            "review": st.column_config.TextColumn("Review"),
            "reservation": st.column_config.TextColumn(
                "Upcoming Reservation",
                help="Set using the controls below."
            )
        }

        edited_bucket = st.data_editor(
            bucket,
            use_container_width=True,
            hide_index=True,
            column_config={**col_config, "Remove": st.column_config.CheckboxColumn("Remove")},
            disabled=["name", "city", "country", "contact_url", "reservation"],
            key="bucket_editor"
        )



        # ---- Apply remove/save edits ----
        if st.button("Remove selected"):
            keep_mask = edited_bucket["Remove"] != True
            new_bucket = edited_bucket.loc[
                keep_mask,
                ["name", "city", "country", "eaten", "rating", "review", "contact_url", "reservation"]
            ].reset_index(drop=True)
            st.session_state.bucket_list = new_bucket
            st.success("Removed selected restaurants.")
        else:
            st.session_state.bucket_list = edited_bucket.loc[
                :, ["name", "city", "country", "eaten", "rating", "review", "contact_url", "reservation"]
            ]

        #reservation logger
        st.markdown("---")
        st.subheader("Please add all reservation info once you have contacted the restaurant directly")

        current_bucket = st.session_state.bucket_list
        if not current_bucket.empty:
            options = [
                f"{i+1}. {row['name']} ({row['city']}, {row['country']})"
                for i, row in current_bucket.iterrows()
            ]
            indices = list(current_bucket.index)

            reservation_options = [""] + options  # blank option first

            selected_label = st.selectbox(
                "Choose a restaurant from your bucket list to record your upcoming reservations.:",
                reservation_options,
                index=0
            )

            if selected_label:
                idx = indices[options.index(selected_label)]
                today = date.today()

                res_date = st.date_input(
                    "Reservation Date",
                    min_value=today,
                    value=today
                )

                res_time = st.time_input(
                    "Reservation Time",
                    value=dt_time(hour=19, minute=0)
                )

                if st.button("💾 Save Reservation"):
                    dt_text = f"{res_date} {res_time.strftime('%H:%M')}"
                    st.session_state.bucket_list.at[idx, "reservation"] = dt_text
                    st.success(f"Reservation saved for {current_bucket.loc[idx, 'name']}: {dt_text}")
                    st.rerun()

else:
    st.info("No data loaded. Select at least one year and click **Begin Search** in the sidebar.")
