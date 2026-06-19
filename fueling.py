from __future__ import annotations

import math
from typing import Iterable, Optional

import numpy as np
import pandas as pd

from course_io import format_duration

GEL_OPTIONS = {
    "Maurten Gel 100 / Gel 100 CAF 100 — 25g carbs": 25,
    "Maurten Gel 160 — 40g carbs": 40,
    "Custom gel amount": 25,
}


def mile_at_elapsed_time(plan: pd.DataFrame, elapsed_sec: float) -> float:
    if plan.empty:
        return float("nan")
    starts = plan["mile_start"].to_numpy(dtype=float)
    ends = plan["mile_end"].to_numpy(dtype=float)
    cum = plan["cumulative_time_sec"].to_numpy(dtype=float)
    split = plan["split_time_sec"].to_numpy(dtype=float)
    prev_cum = cum - split

    if elapsed_sec <= 0:
        return float(starts[0])
    if elapsed_sec >= cum[-1]:
        return float(ends[-1])

    idx = int(np.searchsorted(cum, elapsed_sec, side="left"))
    denom = max(split[idx], 1.0)
    frac = np.clip((elapsed_sec - prev_cum[idx]) / denom, 0, 1)
    return float(starts[idx] + frac * (ends[idx] - starts[idx]))


def _aid_instruction(planned_mile: float, aid_miles: Iterable[float]) -> tuple[str, float | None]:
    aid = sorted(float(x) for x in aid_miles)
    if not aid or not np.isfinite(planned_mile):
        return "Carry water or use the next available aid station.", None

    future = [m for m in aid if m >= planned_mile - 0.15]
    nearest = min(aid, key=lambda m: abs(m - planned_mile))
    next_aid = future[0] if future else nearest

    if abs(nearest - planned_mile) <= 0.25:
        return f"Take with water at/near Mile {nearest:g} aid.", nearest
    if 0 <= next_aid - planned_mile <= 0.85:
        return f"Take gel ~0.2–0.4 mi before Mile {next_aid:g} aid, then drink water.", next_aid
    return f"No aid station immediately nearby; nearest aid is Mile {nearest:g}.", nearest


def build_fueling_plan(
    pacing_plan: pd.DataFrame,
    aid_miles: Iterable[float],
    target_carbs_g_per_hour: float = 60.0,
    gel_carbs_g: float = 25.0,
    first_gel_min: float = 25.0,
    stop_within_finish_min: float = 8.0,
    use_caffeine_late: bool = True,
) -> pd.DataFrame:
    if pacing_plan.empty:
        raise ValueError("Pacing plan is required before building a fueling plan.")

    finish_sec = float(pacing_plan["cumulative_time_sec"].iloc[-1])
    finish_hr = finish_sec / 3600.0
    target_carbs_g_per_hour = max(float(target_carbs_g_per_hour), 1.0)
    gel_carbs_g = max(float(gel_carbs_g), 1.0)
    first_sec = max(float(first_gel_min), 0.0) * 60.0
    interval_sec = (gel_carbs_g / target_carbs_g_per_hour) * 3600.0

    # Create a schedule that hits the requested grams/hour as closely as possible.
    latest_sec = max(finish_sec - float(stop_within_finish_min) * 60.0, first_sec)
    if first_sec > finish_sec:
        times = []
    else:
        times = []
        t = first_sec
        while t <= latest_sec + 1:
            times.append(t)
            t += interval_sec

    # If the time loop under-fuels relative to requested carbs/hour, add one more early-enough gel.
    target_race_carbs = target_carbs_g_per_hour * finish_hr
    if times and len(times) * gel_carbs_g < target_race_carbs * 0.85:
        candidate = times[-1] + interval_sec
        if candidate < finish_sec - 3 * 60:
            times.append(candidate)

    rows = []
    for i, sec in enumerate(times, start=1):
        mile = mile_at_elapsed_time(pacing_plan, sec)
        instruction, aid = _aid_instruction(mile, aid_miles)
        caffeinated = False
        if use_caffeine_late and i >= max(1, math.ceil(len(times) * 0.65)):
            caffeinated = True
        rows.append({
            "gel_number": i,
            "elapsed_sec": sec,
            "elapsed_time": format_duration(sec, force_hours=True),
            "planned_mile": mile,
            "nearest_aid_mile": aid,
            "carbs_this_g": gel_carbs_g,
            "cumulative_carbs_g": i * gel_carbs_g,
            "caffeine_option": "CAF optional" if caffeinated else "Regular",
            "instruction": instruction,
        })

    return pd.DataFrame(rows)


def fueling_summary(plan: pd.DataFrame, fueling: pd.DataFrame, target_carbs_g_per_hour: float, gel_carbs_g: float) -> dict:
    finish_sec = float(plan["cumulative_time_sec"].iloc[-1]) if not plan.empty else float("nan")
    hours = finish_sec / 3600.0 if np.isfinite(finish_sec) else float("nan")
    total = float(fueling["carbs_this_g"].sum()) if not fueling.empty else 0.0
    actual = total / hours if hours > 0 else 0.0
    return {
        "finish_time": format_duration(finish_sec, force_hours=True),
        "race_hours": hours,
        "target_carbs_per_hour": float(target_carbs_g_per_hour),
        "gel_carbs_g": float(gel_carbs_g),
        "planned_gels": int(len(fueling)),
        "planned_race_carbs_g": total,
        "planned_carbs_per_hour": actual,
    }


def display_fueling_table(fueling: pd.DataFrame) -> pd.DataFrame:
    if fueling.empty:
        return pd.DataFrame(columns=["Gel", "Elapsed", "Mile", "Aid", "Carbs", "Total carbs", "Caffeine", "Note"])
    out = fueling.copy()
    out["Aid"] = out["nearest_aid_mile"].apply(lambda x: "--" if pd.isna(x) else f"Mile {x:g}")
    out = out.rename(columns={
        "gel_number": "Gel",
        "elapsed_time": "Elapsed",
        "planned_mile": "Mile",
        "carbs_this_g": "Carbs",
        "cumulative_carbs_g": "Total carbs",
        "caffeine_option": "Caffeine",
        "instruction": "Note",
    })
    out = out[["Gel", "Elapsed", "Mile", "Aid", "Carbs", "Total carbs", "Caffeine", "Note"]]
    out["Mile"] = out["Mile"].round(1)
    out["Carbs"] = out["Carbs"].round(0).astype(int).astype(str) + "g"
    out["Total carbs"] = out["Total carbs"].round(0).astype(int).astype(str) + "g"
    return out
