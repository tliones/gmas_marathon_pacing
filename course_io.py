from __future__ import annotations

from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import BinaryIO, Iterable, Optional

import numpy as np
import pandas as pd

try:
    import gpxpy
except Exception:  # pragma: no cover - app gives a friendly error if missing
    gpxpy = None

EARTH_RADIUS_MI = 3958.7613
MARATHON_DISTANCE_MI = 26.21875  # 42.195 km in miles
HALF_MARATHON_DISTANCE_MI = 13.109375

RACE_OPTIONS = {
    "Grandma's Marathon": MARATHON_DISTANCE_MI,
    "Garry Bjorklund Half Marathon": HALF_MARATHON_DISTANCE_MI,
}

MARATHON_AID_MILES = [3, 5, 7, 9, 11, 13, 15, 17, 19, 20, 21, 22, 23, 24, 25]
HALF_AID_MILES = [2, 4, 6, 7, 8, 9, 10, 11, 12]


def parse_time_to_seconds(value: object) -> float:
    """Parse H:MM:SS, MM:SS, or raw seconds into seconds."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return float("nan")

    s = str(value).strip()
    if not s:
        return float("nan")

    try:
        return float(s)
    except ValueError:
        pass

    parts = s.split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return float("nan")

    if len(nums) == 2:
        minutes, seconds = nums
        return minutes * 60 + seconds
    if len(nums) == 3:
        hours, minutes, seconds = nums
        return hours * 3600 + minutes * 60 + seconds
    return float("nan")


def format_duration(seconds: float, force_hours: bool = False) -> str:
    if seconds is None or not np.isfinite(seconds):
        return "--"
    total = int(round(float(seconds)))
    sign = "-" if total < 0 else ""
    total = abs(total)
    hours = total // 3600
    minutes = (total % 3600) // 60
    secs = total % 60
    if force_hours or hours > 0:
        return f"{sign}{hours}:{minutes:02d}:{secs:02d}"
    return f"{sign}{minutes}:{secs:02d}"


def format_pace(seconds_per_mile: float) -> str:
    return format_duration(seconds_per_mile, force_hours=False) + " /mi"


def haversine_miles(lat1, lon1, lat2, lon2) -> np.ndarray:
    lat1 = np.radians(np.asarray(lat1, dtype=float))
    lon1 = np.radians(np.asarray(lon1, dtype=float))
    lat2 = np.radians(np.asarray(lat2, dtype=float))
    lon2 = np.radians(np.asarray(lon2, dtype=float))

    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2.0) ** 2
    c = 2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
    return EARTH_RADIUS_MI * c


def _read_text(file_or_path) -> str:
    if isinstance(file_or_path, (str, Path)):
        return Path(file_or_path).read_text(encoding="utf-8")
    if hasattr(file_or_path, "getvalue"):
        raw = file_or_path.getvalue()
    else:
        raw = file_or_path.read()
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="ignore")
    return str(raw)


def clean_numeric_columns(df: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    out = df.copy()
    for col in columns:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce").astype("float64")
    return out


def add_elevation_derivatives(course: pd.DataFrame, window_miles: float = 0.15) -> pd.DataFrame:
    """Add smoothed elevation, grade, and keep a stable course schema."""
    if course.empty:
        raise ValueError("Course data is empty.")

    df = course.copy()
    df = df.rename(columns={
        "latitude": "lat",
        "longitude": "lon",
        "distance_miles": "mile",
        "distance_mi": "mile",
        "elevation": "elevation_ft",
        "ele": "elevation_m",
    })

    if "mile" not in df.columns:
        if {"lat", "lon"}.issubset(df.columns):
            tmp = clean_numeric_columns(df, ["lat", "lon"])
            lat = tmp["lat"].to_numpy(dtype=float)
            lon = tmp["lon"].to_numpy(dtype=float)
            d = np.r_[0.0, haversine_miles(lat[:-1], lon[:-1], lat[1:], lon[1:])]
            df["mile"] = np.cumsum(d)
        else:
            raise ValueError("Course needs a 'mile' column or lat/lon columns so distance can be computed.")

    if "elevation_smooth_ft" not in df.columns:
        if "elevation_ft" in df.columns:
            df["elevation_smooth_ft"] = pd.to_numeric(df["elevation_ft"], errors="coerce")
        elif "elevation_m" in df.columns:
            df["elevation_smooth_ft"] = pd.to_numeric(df["elevation_m"], errors="coerce") * 3.28084
        elif "altitude" in df.columns:
            df["elevation_smooth_ft"] = pd.to_numeric(df["altitude"], errors="coerce") * 3.28084
        else:
            # Flat fallback. The hill-adjustment will become zero, but the app remains usable.
            df["elevation_smooth_ft"] = 0.0

    numeric = ["mile", "lat", "lon", "elevation_smooth_ft", "grade_smooth_percent", "grade_course_percent"]
    df = clean_numeric_columns(df, numeric)
    df = df.dropna(subset=["mile"]).sort_values("mile").drop_duplicates(subset=["mile"]).reset_index(drop=True)

    if len(df) < 2:
        raise ValueError("Course needs at least two distance points.")

    # Light rolling smoothing; distance-window grade is handled below.
    elev = df["elevation_smooth_ft"].interpolate(limit_direction="both").fillna(0).to_numpy(dtype=float)
    if len(elev) >= 7:
        df["elevation_smooth_ft"] = (
            pd.Series(elev)
            .rolling(window=11, center=True, min_periods=1)
            .median()
            .rolling(window=9, center=True, min_periods=1)
            .mean()
            .astype("float64")
        )
    else:
        df["elevation_smooth_ft"] = elev

    miles = df["mile"].to_numpy(dtype=float)
    elev = df["elevation_smooth_ft"].to_numpy(dtype=float)
    half_window = max(window_miles / 2.0, 0.001)
    grades = np.zeros(len(df), dtype=float)

    for i, m in enumerate(miles):
        left = max(miles[0], m - half_window)
        right = min(miles[-1], m + half_window)
        left_elev = np.interp(left, miles, elev)
        right_elev = np.interp(right, miles, elev)
        distance_ft = max((right - left) * 5280.0, 1.0)
        grades[i] = ((right_elev - left_elev) / distance_ft) * 100.0

    df["grade_smooth_percent"] = (
        pd.Series(grades)
        .rolling(window=21, center=True, min_periods=1)
        .mean()
        .clip(lower=-12.0, upper=12.0)
        .astype("float64")
    )
    df["grade_course_percent"] = df["grade_smooth_percent"]
    return df


def read_course_csv(file_or_path) -> pd.DataFrame:
    """Read a course CSV. Recommended columns: mile, lat, lon, elevation_smooth_ft."""
    if isinstance(file_or_path, (str, Path)):
        df = pd.read_csv(file_or_path)
    else:
        df = pd.read_csv(file_or_path)
    return add_elevation_derivatives(df)


def read_gpx(file_or_path) -> pd.DataFrame:
    if gpxpy is None:
        raise ImportError("gpxpy is not installed. Add gpxpy to requirements.txt.")

    text = _read_text(file_or_path)
    gpx = gpxpy.parse(text)

    rows = []
    # Track points
    for track in gpx.tracks:
        for segment in track.segments:
            for p in segment.points:
                rows.append({"lat": p.latitude, "lon": p.longitude, "elevation_m": p.elevation})

    # Route points fallback
    if not rows:
        for route in gpx.routes:
            for p in route.points:
                rows.append({"lat": p.latitude, "lon": p.longitude, "elevation_m": p.elevation})

    if len(rows) < 2:
        raise ValueError("GPX file did not contain enough track or route points.")

    df = pd.DataFrame(rows)
    df = clean_numeric_columns(df, ["lat", "lon", "elevation_m"])
    df = df.dropna(subset=["lat", "lon"]).reset_index(drop=True)
    lat = df["lat"].to_numpy(dtype=float)
    lon = df["lon"].to_numpy(dtype=float)
    distance_increments = np.r_[0.0, haversine_miles(lat[:-1], lon[:-1], lat[1:], lon[1:])]
    df["mile"] = np.cumsum(distance_increments)
    return add_elevation_derivatives(df)


def build_flat_course(distance_miles: float, step_miles: float = 0.05, elevation_ft: float = 600.0) -> pd.DataFrame:
    miles = np.arange(0, distance_miles + step_miles, step_miles)
    if miles[-1] < distance_miles:
        miles = np.r_[miles, distance_miles]
    df = pd.DataFrame({
        "mile": np.clip(miles, 0, distance_miles),
        "elevation_smooth_ft": elevation_ft,
        "lat": np.nan,
        "lon": np.nan,
    }).drop_duplicates(subset=["mile"])
    return add_elevation_derivatives(df)


def interpolate_course_at_mile(course: pd.DataFrame, mile: float) -> dict:
    df = course.sort_values("mile").reset_index(drop=True)
    miles = df["mile"].to_numpy(dtype=float)
    out = {"mile": float(mile)}
    for col in df.columns:
        if col == "mile":
            continue
        if pd.api.types.is_numeric_dtype(df[col]):
            series = df[col].interpolate(limit_direction="both")
            values = series.to_numpy(dtype=float)
            if np.isfinite(values).any():
                out[col] = float(np.interp(mile, miles, values))
            else:
                out[col] = np.nan
    return out


def trim_course(course: pd.DataFrame, start_mile: float, end_mile: float, normalize: bool = True) -> pd.DataFrame:
    if end_mile <= start_mile:
        raise ValueError("end_mile must be greater than start_mile.")

    df = course.sort_values("mile").reset_index(drop=True).copy()
    max_mile = float(df["mile"].max())
    min_mile = float(df["mile"].min())
    start_mile = max(start_mile, min_mile)
    end_mile = min(end_mile, max_mile)

    rows = [interpolate_course_at_mile(df, start_mile)]
    middle = df[(df["mile"] > start_mile) & (df["mile"] < end_mile)].copy()
    rows.extend(middle.to_dict(orient="records"))
    rows.append(interpolate_course_at_mile(df, end_mile))
    out = pd.DataFrame(rows).sort_values("mile").drop_duplicates(subset=["mile"]).reset_index(drop=True)

    if normalize:
        out["original_course_mile"] = out["mile"]
        out["mile"] = out["mile"] - start_mile
    return add_elevation_derivatives(out)


def prepare_course_for_race(
    course: pd.DataFrame,
    race_name: str,
    half_from_marathon_finish: bool = True,
) -> pd.DataFrame:
    race_distance = RACE_OPTIONS[race_name]
    df = course.sort_values("mile").reset_index(drop=True)
    max_mile = float(df["mile"].max())

    if race_name == "Garry Bjorklund Half Marathon" and half_from_marathon_finish and max_mile > 20:
        start = max_mile - race_distance
        return trim_course(df, start, max_mile, normalize=True)

    if max_mile >= race_distance:
        return trim_course(df, 0.0, race_distance, normalize=True)

    # If the supplied course is shorter, keep it and let the app warn the user.
    return add_elevation_derivatives(df)


def course_has_lat_lon(course: pd.DataFrame) -> bool:
    return {"lat", "lon"}.issubset(course.columns) and course[["lat", "lon"]].dropna().shape[0] >= 2


def segment_course(course: pd.DataFrame, race_distance: float) -> pd.DataFrame:
    df = course.sort_values("mile").reset_index(drop=True).copy()
    max_mile = float(df["mile"].max())
    effective_distance = min(race_distance, max_mile)
    if effective_distance <= 0:
        raise ValueError("Course distance must be greater than zero.")

    whole = int(np.floor(effective_distance))
    edges = list(np.arange(0.0, whole + 1, 1.0))
    if not np.isclose(edges[-1], effective_distance):
        edges.append(effective_distance)
    if len(edges) < 2:
        edges = [0.0, effective_distance]

    rows = []
    for idx, (start, end) in enumerate(zip(edges[:-1], edges[1:]), start=1):
        if end <= start:
            continue
        start_row = interpolate_course_at_mile(df, start)
        end_row = interpolate_course_at_mile(df, end)
        inner = df[(df["mile"] > start) & (df["mile"] < end)].copy()
        seg = pd.DataFrame([start_row, *inner.to_dict(orient="records"), end_row])
        seg = seg.sort_values("mile").drop_duplicates(subset=["mile"]).reset_index(drop=True)

        elev = seg["elevation_smooth_ft"].interpolate(limit_direction="both").to_numpy(dtype=float)
        diffs = np.diff(elev)
        gain = float(np.clip(diffs, 0, None).sum()) if len(diffs) else 0.0
        loss = float(np.clip(-diffs, 0, None).sum()) if len(diffs) else 0.0
        net = float(elev[-1] - elev[0]) if len(elev) else 0.0
        distance = float(end - start)
        avg_grade = (net / max(distance * 5280.0, 1.0)) * 100.0

        grade_series = seg.get("grade_smooth_percent", pd.Series([0.0]))
        max_grade = float(pd.to_numeric(grade_series, errors="coerce").max())
        min_grade = float(pd.to_numeric(grade_series, errors="coerce").min())

        rows.append({
            "split": idx,
            "mile_start": float(start),
            "mile_end": float(end),
            "distance_mi": distance,
            "elev_start_ft": float(elev[0]),
            "elev_end_ft": float(elev[-1]),
            "gain_ft": gain,
            "loss_ft": loss,
            "net_ft": net,
            "avg_grade_percent": avg_grade,
            "max_grade_percent": max_grade,
            "min_grade_percent": min_grade,
        })

    return pd.DataFrame(rows)


def load_markers_csv(path_or_file) -> pd.DataFrame:
    df = pd.read_csv(path_or_file)
    if "marker_type" not in df.columns:
        if "type" in df.columns:
            df = df.rename(columns={"type": "marker_type"})
        else:
            df["marker_type"] = "marker"
    for col in ["mile", "marker_type", "name", "items", "notes", "race"]:
        if col not in df.columns:
            df[col] = ""
    df["mile"] = pd.to_numeric(df["mile"], errors="coerce")
    df = df.dropna(subset=["mile"]).copy()
    for col in ["marker_type", "name", "items", "notes", "race"]:
        df[col] = df[col].fillna("").astype(str).str.strip()
    return df.sort_values(["mile", "marker_type", "name"]).reset_index(drop=True)


def default_aid_markers(race_name: str) -> pd.DataFrame:
    if race_name == "Garry Bjorklund Half Marathon":
        miles = HALF_AID_MILES
        race = "half"
    else:
        miles = MARATHON_AID_MILES
        race = "marathon"

    rows = []
    for m in miles:
        items = "Water; Powerade Ion4; toilets; first aid"
        notes = ""
        if race == "marathon" and m in [9, 25]:
            notes = "Reusable cup station in recent race materials. Verify current year details."
        if race == "marathon" and m == 17:
            items += "; on-course fuel historically near this station"
        if race == "marathon" and m in [19, 23]:
            items += "; fresh fruit nearby"
        if race == "half" and m in [6, 10]:
            items += "; fresh fruit nearby"
        rows.append({
            "race": race,
            "mile": float(m),
            "marker_type": "aid_station",
            "name": f"Aid Station Mile {m:g}",
            "items": items,
            "notes": notes,
        })
    return pd.DataFrame(rows)


def extend_course_to_distance(course: pd.DataFrame, distance_miles: float, step_miles: float = 0.05) -> pd.DataFrame:
    """Extend a short course with a flat tail so split tables still cover the selected race distance."""
    df = course.sort_values("mile").reset_index(drop=True).copy()
    max_mile = float(df["mile"].max())
    if max_mile >= distance_miles:
        return trim_course(df, 0.0, distance_miles, normalize=True)

    last = df.iloc[-1].to_dict()
    new_miles = np.arange(max_mile + step_miles, distance_miles + step_miles, step_miles)
    if len(new_miles) == 0 or new_miles[-1] < distance_miles:
        new_miles = np.r_[new_miles, distance_miles]
    rows = []
    for m in new_miles:
        row = last.copy()
        row["mile"] = float(min(m, distance_miles))
        if "lat" in row:
            row["lat"] = np.nan
        if "lon" in row:
            row["lon"] = np.nan
        row["elevation_smooth_ft"] = float(last.get("elevation_smooth_ft", 0.0) or 0.0)
        rows.append(row)
    out = pd.concat([df, pd.DataFrame(rows)], ignore_index=True)
    out = out.drop_duplicates(subset=["mile"]).sort_values("mile").reset_index(drop=True)
    return add_elevation_derivatives(out)
