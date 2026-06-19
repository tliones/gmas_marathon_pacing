from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from course_io import (
    HALF_AID_MILES,
    MARATHON_AID_MILES,
    RACE_OPTIONS,
    build_flat_course,
    course_has_lat_lon,
    default_aid_markers,
    extend_course_to_distance,
    format_duration,
    format_pace,
    load_markers_csv,
    prepare_course_for_race,
    read_course_csv,
    read_gpx,
    segment_course,
)
from fueling import (
    GEL_OPTIONS,
    build_fueling_plan,
    display_fueling_table,
    fueling_summary,
)
from pacing import (
    build_pacing_plan,
    display_plan_table,
    target_time_from_inputs,
)
from strategy_presets import (
    HILL_MODEL_PRESETS,
    PACING_STRATEGIES,
    PACING_STRATEGY_DESCRIPTIONS,
    carbs_for_race,
    get_hill_model,
    get_profile,
    hill_model_names,
    profile_names,
    threshold_percent_for_race,
)
from visualizer import DEFAULT_YOUTUBE_ID, load_video_sync_csv, render_video_visualizer

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
COURSE_CSV = DATA_DIR / "grandmas_course_points.csv"
MARKERS_CSV = DATA_DIR / "grandmas_course_markers.csv"
VIDEO_SYNC_CSV = DATA_DIR / "video_mile_sync_template.csv"

st.set_page_config(
    page_title="Grandma's Pacing Planner",
    page_icon="🏃",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(show_spinner=False)
def _load_packaged_course(path: str) -> pd.DataFrame:
    return read_course_csv(path)


@st.cache_data(show_spinner=False)
def _load_packaged_markers(path: str) -> pd.DataFrame:
    return load_markers_csv(path)


@st.cache_data(show_spinner=False)
def _load_packaged_sync(path: str) -> pd.DataFrame:
    return load_video_sync_csv(path)


def _markers_for_race(race_name: str) -> pd.DataFrame:
    race_key = "half" if "Half" in race_name else "marathon"
    if MARKERS_CSV.exists():
        try:
            markers = _load_packaged_markers(str(MARKERS_CSV))
            if "race" in markers.columns:
                filtered = markers[(markers["race"].str.lower().isin([race_key, "", "both", "all"]))].copy()
                if not filtered.empty:
                    return filtered.reset_index(drop=True)
            return markers
        except Exception as exc:
            st.sidebar.warning(f"Marker CSV could not be loaded: {exc}")
    return default_aid_markers(race_name)


def _load_course_from_ui(course_source: str, race_distance: float) -> tuple[pd.DataFrame, str, bool]:
    """Return course dataframe, label, and whether the app is using a placeholder."""
    placeholder = False
    if course_source == "Use packaged data folder":
        if COURSE_CSV.exists():
            return _load_packaged_course(str(COURSE_CSV)), f"Packaged course CSV: {COURSE_CSV.name}", False
        st.sidebar.warning("No data/grandmas_course_points.csv found, so the app is using a flat placeholder.")
        placeholder = True
        return build_flat_course(race_distance), "Flat placeholder course", placeholder

    if course_source == "Upload GPX":
        upload = st.sidebar.file_uploader("Upload course GPX", type=["gpx"], key="course_gpx")
        if upload is not None:
            return read_gpx(upload), f"Uploaded GPX: {upload.name}", False
        placeholder = True
        return build_flat_course(race_distance), "Flat placeholder until GPX is uploaded", placeholder

    if course_source == "Upload course CSV":
        upload = st.sidebar.file_uploader(
            "Upload course CSV",
            type=["csv"],
            key="course_csv",
            help="Recommended columns: mile, lat, lon, elevation_smooth_ft. The app can also infer distance from lat/lon.",
        )
        if upload is not None:
            return read_course_csv(upload), f"Uploaded CSV: {upload.name}", False
        placeholder = True
        return build_flat_course(race_distance), "Flat placeholder until CSV is uploaded", placeholder

    placeholder = True
    return build_flat_course(race_distance), "Flat placeholder course", placeholder


def pace_axis(fig: go.Figure, values: pd.Series) -> go.Figure:
    vals = pd.to_numeric(values, errors="coerce").dropna()
    if vals.empty:
        return fig
    lo, hi = float(vals.min()), float(vals.max())
    if np.isclose(lo, hi):
        ticks = [lo]
    else:
        ticks = np.linspace(lo, hi, 5)
    fig.update_yaxes(tickvals=ticks, ticktext=[format_pace(v).replace(" /mi", "") for v in ticks])
    return fig


def make_pace_chart(plan: pd.DataFrame) -> go.Figure:
    hover = [
        f"Mile {r.mile_start:.1f}–{r.mile_end:.1f}<br>Target {r.target_pace}<br>Gain {r.gain_ft:.0f} ft / Loss {r.loss_ft:.0f} ft<br>{r.effort_cue}"
        for r in plan.itertuples()
    ]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=plan["mile_end"],
        y=plan["target_pace_sec_per_mile"],
        mode="lines+markers",
        text=hover,
        hovertemplate="%{text}<extra></extra>",
        name="Target pace",
    ))
    fig.update_layout(
        title="Hill-adjusted target pace by mile",
        xaxis_title="Mile",
        yaxis_title="Pace per mile",
        margin=dict(l=10, r=10, t=55, b=10),
        height=390,
    )
    pace_axis(fig, plan["target_pace_sec_per_mile"])
    return fig


def make_elevation_chart(course: pd.DataFrame, plan: pd.DataFrame, markers: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=course["mile"],
        y=course["elevation_smooth_ft"],
        mode="lines",
        name="Elevation",
        hovertemplate="Mile %{x:.2f}<br>%{y:.0f} ft<extra></extra>",
    ))
    if markers is not None and not markers.empty:
        visible = markers[(markers["mile"] >= 0) & (markers["mile"] <= float(plan["mile_end"].max()))].copy()
        if not visible.empty:
            course_miles = course["mile"].to_numpy(dtype=float)
            elev = course["elevation_smooth_ft"].to_numpy(dtype=float)
            visible["elev"] = np.interp(visible["mile"], course_miles, elev)
            fig.add_trace(go.Scatter(
                x=visible["mile"],
                y=visible["elev"],
                mode="markers+text",
                text=visible["mile"].apply(lambda m: f"Aid {m:g}"),
                textposition="top center",
                name="Aid/markers",
                hovertext=visible.apply(lambda r: f"Mile {r['mile']:g}: {r.get('name','')}<br>{r.get('items','')}", axis=1),
                hovertemplate="%{hovertext}<extra></extra>",
            ))
    fig.update_layout(
        title="Course elevation profile",
        xaxis_title="Mile",
        yaxis_title="Elevation, ft",
        margin=dict(l=10, r=10, t=55, b=10),
        height=390,
    )
    return fig


def make_gain_chart(plan: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Bar(x=plan["mile_end"], y=plan["gain_ft"], name="Gain ft"))
    fig.add_trace(go.Bar(x=plan["mile_end"], y=-plan["loss_ft"], name="Loss ft"))
    fig.update_layout(
        title="Gain and loss by split",
        xaxis_title="Mile",
        yaxis_title="Feet per split",
        barmode="relative",
        margin=dict(l=10, r=10, t=55, b=10),
        height=340,
    )
    return fig


def dataframe_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def slugify_race_name(name: str) -> str:
    return name.lower().replace(" ", "_").replace("\'", "").replace("’", "")


def research_markdown() -> str:
    return """
### Pacing model used in this app

The default recommendation is **even effort with early restraint**, not blind even pace. For a hilly course, that means uphill miles may be slower and downhill miles may be slightly faster while the runner avoids over-spending early. The app then recenters all mile adjustments so the projected finish time still equals the selected goal.

**Why this model:** marathon pacing research generally supports steadier pacing patterns and warns against aggressive early surges. The hill adjustment is intentionally conservative: it is inspired by slope-energy-cost research showing that running cost changes with grade, but it uses a capped gain/loss model so downhill miles do not become unrealistically fast.

### Fueling model used in this app

The fueling planner uses a **grams of carbohydrate per hour** target and converts that into gel timing using the projected pacing plan. The presets use lower targets for newer runners and higher targets only for runners who have practiced higher intake in training.

**Default ranges:** 30–45 g/hr for first-timer/recreational plans, 50–60 g/hr for most trained goal-time runners, and 60–75 g/hr for high-carb trained runners. Higher intakes can work, but they should be practiced because GI tolerance is individual.

### In-app reference list

- [Sha et al., 2024, *Pacing strategies in marathons: A systematic review*](https://pmc.ncbi.nlm.nih.gov/articles/PMC11400961/).
- [Cuk et al., 2024, *Running Variability in Marathon—Evaluation of the Pacing Strategy*](https://pmc.ncbi.nlm.nih.gov/articles/PMC10890654/).
- [Suter et al., 2020, *Even pacing is associated with faster finishing times in ultramarathon distance trail running*](https://pmc.ncbi.nlm.nih.gov/articles/PMC7578994/).
- [Minetti et al., 2002, *Energy cost of walking and running at extreme uphill and downhill slopes*](https://pubmed.ncbi.nlm.nih.gov/12183501/).
- [Jeukendrup, 2014, *Carbohydrate intake during exercise*](https://pmc.ncbi.nlm.nih.gov/articles/PMC4008807/).
- [Kerksick et al., 2017, *International Society of Sports Nutrition position stand: nutrient timing*](https://pmc.ncbi.nlm.nih.gov/articles/PMC5596471/).
- [Maurten Gel 100 product information](https://www.maurten.com/products/us/gel-100-box-us) and [Maurten Gel 160 product information](https://www.maurten.com/products/us/gel-160-us-ca).
""".strip()


st.title("Grandma’s Marathon + Half Marathon Pacing Planner")
st.caption(
    "Pick a runner type, enter a goal, and get a mile-by-mile plan that accounts for course hills plus a practical gel schedule. "
    "Advanced assumptions are still editable, but hidden by default."
)

with st.sidebar:
    st.header("Race setup")
    race_name = st.selectbox("Race", list(RACE_OPTIONS.keys()), index=0)
    race_distance = RACE_OPTIONS[race_name]

    packaged_exists = COURSE_CSV.exists()
    source_options = ["Use packaged data folder", "Upload GPX", "Upload course CSV", "Flat placeholder course"]
    default_source_index = 0 if packaged_exists else 3
    course_source = st.radio("Course data", source_options, index=default_source_index)
    half_from_marathon = False
    if race_name == "Garry Bjorklund Half Marathon":
        half_from_marathon = st.checkbox(
            "If the uploaded file is the full marathon route, use the final 13.1 miles for the half",
            value=True,
        )

    st.divider()
    st.header("Runner type")
    runner_type = st.selectbox(
        "Choose the closest profile",
        profile_names(),
        index=2,
        help="The profile sets practical defaults for pacing risk, hill response, and carbohydrate target.",
    )
    runner_profile = get_profile(runner_type)
    st.caption(runner_profile.description)

    recommended_threshold_percent = threshold_percent_for_race(runner_profile, race_name)
    recommended_target_carbs = carbs_for_race(runner_profile, race_name)

    st.divider()
    st.header("Target")
    target_mode = st.radio("Input method", ["Goal finish time", "Goal pace per mile", "Threshold pace"])
    goal_time_text = "3:30:00" if race_name == "Grandma's Marathon" else "1:45:00"
    goal_pace_text = "8:00"
    threshold_pace_text = "7:15"
    threshold_percent = recommended_threshold_percent

    if target_mode == "Goal finish time":
        goal_time_text = st.text_input("Goal finish time", value=goal_time_text, help="Examples: 3:30:00, 1:45:00")
    elif target_mode == "Goal pace per mile":
        goal_pace_text = st.text_input("Goal pace per mile", value=goal_pace_text, help="Examples: 8:00, 6:45")
    else:
        threshold_pace_text = st.text_input("Threshold pace per mile", value=threshold_pace_text, help="Usually close to one-hour race pace.")
        st.caption(f"Using {threshold_percent:.0f}% of threshold speed for this runner profile.")
        with st.expander("Optional threshold tuning"):
            threshold_percent = st.slider(
                "Target as % of threshold speed",
                min_value=80.0,
                max_value=102.0,
                value=float(threshold_percent),
                step=1.0,
                help="Pace is computed from speed. Marathon defaults are lower than half-marathon defaults.",
            )

    st.divider()
    st.header("Recommended plan")
    strategy = runner_profile.pacing_strategy
    hill_choice = runner_profile.hill_model
    target_carbs = recommended_target_carbs
    gel_choice = runner_profile.gel_choice
    first_gel_min = runner_profile.first_gel_min
    use_caffeine_late = runner_profile.use_caffeine_late

    st.markdown(
        f"**Pacing:** {strategy}  \n"
        f"**Hills:** {get_hill_model(hill_choice).short_label}  \n"
        f"**Fueling:** {target_carbs} g/hr"
    )

    with st.expander("Optional strategy overrides"):
        strategy = st.selectbox(
            "Overall pacing strategy",
            PACING_STRATEGIES,
            index=PACING_STRATEGIES.index(strategy),
            help="Use the profile recommendation unless you have a clear reason to change it.",
        )
        hill_choice = st.selectbox(
            "Hill response",
            hill_model_names(),
            index=hill_model_names().index(hill_choice),
            help="A simple choice that controls how much pace changes on climbs and descents.",
        )
        target_carbs = st.slider(
            "Target carbs per hour",
            min_value=30,
            max_value=90,
            value=int(target_carbs),
            step=5,
            help="Most marathon plans land between 30 and 90 g/hr. Higher targets require practice.",
        )
        gel_choice = st.selectbox(
            "Gel / carb unit",
            list(GEL_OPTIONS.keys()),
            index=list(GEL_OPTIONS.keys()).index(gel_choice) if gel_choice in GEL_OPTIONS else 0,
        )
        first_gel_min = st.slider("First gel at minute", 10, 45, int(first_gel_min), 5)
        use_caffeine_late = st.checkbox("Flag late gels as caffeine-optional", value=bool(use_caffeine_late))

    if gel_choice == "Custom gel amount":
        with st.expander("Custom gel amount"):
            gel_carbs = st.number_input("Carbs per gel/unit", min_value=5.0, max_value=100.0, value=25.0, step=1.0)
    else:
        gel_carbs = float(GEL_OPTIONS[gel_choice])

    hill_settings = get_hill_model(hill_choice)
    uphill_cost = hill_settings.uphill_cost_sec_per_100ft
    downhill_credit = hill_settings.downhill_credit_sec_per_100ft
    max_downhill_credit = hill_settings.max_downhill_credit_sec_per_mile
    max_pace_swing = hill_settings.max_pace_swing_sec_per_mile

    with st.expander("Advanced model tuning"):
        st.caption("These are intentionally hidden for most users. Edit only if you want to tune the hill model.")
        uphill_cost = st.slider("Uphill cost, sec per 100 ft gain", 5.0, 45.0, float(uphill_cost), 1.0)
        downhill_credit = st.slider("Downhill credit, sec per 100 ft loss", 0.0, 25.0, float(downhill_credit), 1.0)
        max_downhill_credit = st.slider("Max downhill credit, sec/mi", 0.0, 30.0, float(max_downhill_credit), 1.0)
        max_pace_swing = st.slider("Max pace swing from goal, sec/mi", 5.0, 75.0, float(max_pace_swing), 1.0)

try:
    raw_course, course_label, using_placeholder = _load_course_from_ui(course_source, race_distance)
    race_course = prepare_course_for_race(raw_course, race_name, half_from_marathon_finish=half_from_marathon)
    course_max_before_extend = float(race_course["mile"].max())
    race_course = extend_course_to_distance(race_course, race_distance)
    markers = _markers_for_race(race_name)

    target_time_sec, avg_pace_sec, target_label = target_time_from_inputs(
        target_mode,
        race_distance,
        goal_time_text=goal_time_text,
        goal_pace_text=goal_pace_text,
        threshold_pace_text=threshold_pace_text,
        threshold_speed_percent=threshold_percent,
    )

    segments = segment_course(race_course, race_distance)
    pacing_plan = build_pacing_plan(
        segments,
        target_time_sec=target_time_sec,
        race_distance_mi=race_distance,
        uphill_cost_sec_per_100ft=uphill_cost,
        downhill_credit_sec_per_100ft=downhill_credit,
        max_downhill_credit_sec_per_mile=max_downhill_credit,
        max_pace_swing_sec_per_mile=max_pace_swing,
        strategy=strategy,
    )

    aid_miles = HALF_AID_MILES if "Half" in race_name else MARATHON_AID_MILES
    fueling = build_fueling_plan(
        pacing_plan,
        aid_miles=aid_miles,
        target_carbs_g_per_hour=target_carbs,
        gel_carbs_g=gel_carbs,
        first_gel_min=first_gel_min,
        use_caffeine_late=use_caffeine_late,
    )
    fuel_summary = fueling_summary(pacing_plan, fueling, target_carbs, gel_carbs)

except Exception as exc:
    st.error(f"Could not build plan: {exc}")
    st.stop()

summary_cols = st.columns(6)
summary_cols[0].metric("Race", race_name.replace("Garry Bjorklund ", ""))
summary_cols[1].metric("Runner type", runner_profile.short_label)
summary_cols[2].metric("Target time", format_duration(target_time_sec, force_hours=True))
summary_cols[3].metric("Average pace", format_pace(avg_pace_sec))
summary_cols[4].metric("Course gain", f"{pacing_plan['gain_ft'].sum():.0f} ft")
summary_cols[5].metric("Fuel target", f"{target_carbs}g/hr")

st.caption(
    f"Course source: {course_label} • Target: {target_label} • Strategy: {strategy} • Hill response: {hill_choice}"
)
if using_placeholder:
    st.warning("This is using a flat placeholder course. Upload the Grandma’s/Garry Bjorklund GPX or add data/grandmas_course_points.csv for hill-adjusted pacing.")
elif course_max_before_extend < race_distance - 0.25:
    st.warning(
        f"The supplied course only covered {course_max_before_extend:.1f} miles, so the remaining distance was extended as flat. "
        "Use a complete GPX/CSV for best results."
    )

pacing_tab, fueling_tab, research_tab, visualizer_tab, setup_tab = st.tabs([
    "Pacing plan",
    "Fueling plan",
    "Research model",
    "Visualizer",
    "Setup / export",
])

with pacing_tab:
    st.subheader("Recommended pacing strategy")
    col_a, col_b, col_c = st.columns(3)
    col_a.info(f"**Runner profile**\n\n{runner_profile.rationale}")
    col_b.info(f"**Pacing model**\n\n{PACING_STRATEGY_DESCRIPTIONS.get(strategy, 'Steady effort strategy.')}" )
    col_c.info(f"**Hill response**\n\n{hill_settings.description}")

    left, right = st.columns([1.05, 0.95])
    with left:
        st.plotly_chart(make_pace_chart(pacing_plan), use_container_width=True)
    with right:
        st.plotly_chart(make_elevation_chart(race_course, pacing_plan, markers), use_container_width=True)

    st.plotly_chart(make_gain_chart(pacing_plan), use_container_width=True)

    st.subheader("Mile-by-mile plan")
    plan_display = display_plan_table(pacing_plan, include_adjustments=False)
    st.dataframe(plan_display, use_container_width=True, hide_index=True)
    with st.expander("Show technical pacing adjustment columns"):
        st.dataframe(display_plan_table(pacing_plan, include_adjustments=True), use_container_width=True, hide_index=True)
    st.download_button(
        "Download pacing plan CSV",
        data=dataframe_csv_bytes(plan_display),
        file_name=f"{slugify_race_name(race_name)}_pacing_plan.csv",
        mime="text/csv",
    )

with fueling_tab:
    st.subheader("Gel schedule")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Target carbs/hr", f"{target_carbs}g")
    c2.metric("Planned carbs/hr", f"{fuel_summary['planned_carbs_per_hour']:.0f}g")
    c3.metric("Total race carbs", f"{fuel_summary['planned_race_carbs_g']:.0f}g")
    c4.metric("Carbs per gel", f"{gel_carbs:.0f}g")

    if target_carbs >= 70:
        st.warning("This is a high-carb strategy. It is best for runners who have practiced similar intake in long runs or workouts.")
    elif target_carbs <= 40 and race_name == "Grandma's Marathon":
        st.info("This is a conservative fueling target. It may be easier on the stomach, but faster runners often benefit from practicing a higher intake.")

    fuel_display = display_fueling_table(fueling)
    st.dataframe(fuel_display, use_container_width=True, hide_index=True)
    st.download_button(
        "Download fueling plan CSV",
        data=dataframe_csv_bytes(fuel_display),
        file_name=f"{slugify_race_name(race_name)}_fueling_plan.csv",
        mime="text/csv",
    )

    st.markdown(
        "**Race-week note:** treat Powerade or other on-course carbohydrate as a bonus unless you know exactly how much you drink. "
        "Practice this schedule during long runs, and take gels with water when possible."
    )

with research_tab:
    st.markdown(research_markdown())
    st.markdown("#### Active settings from this plan")
    settings_df = pd.DataFrame([
        {"Setting": "Runner type", "Value": runner_type},
        {"Setting": "Pacing strategy", "Value": strategy},
        {"Setting": "Hill response", "Value": hill_choice},
        {"Setting": "Uphill model", "Value": f"+{uphill_cost:.0f} sec per 100 ft gain"},
        {"Setting": "Downhill model", "Value": f"-{downhill_credit:.0f} sec per 100 ft loss, capped at {max_downhill_credit:.0f} sec/mi"},
        {"Setting": "Fueling target", "Value": f"{target_carbs} g carbohydrate/hour"},
        {"Setting": "Gel unit", "Value": f"{gel_choice} ({gel_carbs:.0f} g carbs)"},
    ])
    st.dataframe(settings_df, use_container_width=True, hide_index=True)

with visualizer_tab:
    st.subheader("Course visualizer")
    if course_has_lat_lon(race_course):
        st.map(race_course[["lat", "lon"]].dropna(), latitude="lat", longitude="lon", size=8)
    else:
        st.info("The current course does not include lat/lon. Upload GPX or a CSV with lat/lon to enable the map.")

    st.markdown("#### Video-synced visualizer")
    vcol1, vcol2 = st.columns([1, 1])
    with vcol1:
        youtube_id = st.text_input("YouTube video ID", value=DEFAULT_YOUTUBE_ID)
    with vcol2:
        sync_upload = st.file_uploader("Optional video sync CSV", type=["csv"], key="sync_upload")

    sync_df = None
    try:
        if sync_upload is not None:
            sync_df = load_video_sync_csv(sync_upload)
        elif VIDEO_SYNC_CSV.exists():
            sync_df = _load_packaged_sync(str(VIDEO_SYNC_CSV))
    except Exception as exc:
        st.warning(f"Video sync data could not be loaded: {exc}")

    render_video_visualizer(race_course, markers, sync_df, youtube_id=youtube_id)

with setup_tab:
    st.subheader("GitHub / Streamlit setup")
    st.markdown(
        "1. Put these files in a GitHub repo.\n"
        "2. Add a real course file at `data/grandmas_course_points.csv`, or use the in-app GPX uploader.\n"
        "3. In Streamlit Community Cloud, set the main file path to `app.py`.\n"
        "4. Recommended course CSV columns: `mile`, `lat`, `lon`, `elevation_smooth_ft`. If you upload GPX, the app computes distance, smoothed elevation, and grade.\n"
        "5. Optional video sync CSV columns: `mile`, `video_second` or `time_mmss`, and `landmark_or_note`."
    )

    st.download_button(
        "Download normalized course CSV from current app state",
        data=dataframe_csv_bytes(race_course),
        file_name="normalized_course_points.csv",
        mime="text/csv",
    )

    with st.expander("Pacing model details"):
        st.markdown(
            "The hill adjustment is transparent but hidden from the main user flow: uphill gain adds seconds, downhill loss subtracts a capped amount, "
            "then the app recenters the split adjustments so the final predicted time equals the target. The runner-type presets choose these settings automatically. "
            "This is a planning tool, not a physiological guarantee."
        )
