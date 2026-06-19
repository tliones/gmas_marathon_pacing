from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd

from course_io import format_duration, format_pace, parse_time_to_seconds

TargetMode = Literal["Goal finish time", "Goal pace per mile", "Threshold pace"]


def target_time_from_inputs(
    mode: str,
    race_distance_mi: float,
    goal_time_text: str = "3:30:00",
    goal_pace_text: str = "8:00",
    threshold_pace_text: str = "7:15",
    threshold_speed_percent: float = 90.0,
) -> tuple[float, float, str]:
    """Return total seconds, average seconds/mile, and explanatory label."""
    if mode == "Goal finish time":
        total = parse_time_to_seconds(goal_time_text)
        if not np.isfinite(total) or total <= 0:
            raise ValueError("Enter goal time like 3:30:00 or 1:45:00.")
        avg = total / race_distance_mi
        label = f"Goal time {format_duration(total, force_hours=True)}"
        return total, avg, label

    if mode == "Goal pace per mile":
        pace = parse_time_to_seconds(goal_pace_text)
        if not np.isfinite(pace) or pace <= 0:
            raise ValueError("Enter pace like 8:00 or 6:45.")
        total = pace * race_distance_mi
        label = f"Goal pace {format_pace(pace)}"
        return total, pace, label

    if mode == "Threshold pace":
        threshold = parse_time_to_seconds(threshold_pace_text)
        pct = float(threshold_speed_percent) / 100.0
        if not np.isfinite(threshold) or threshold <= 0:
            raise ValueError("Enter threshold pace like 7:15.")
        if pct <= 0 or pct > 1.1:
            raise ValueError("Threshold speed percentage should be a number like 90 or 96.")
        # Pace is inverse of speed. Running at 90% of threshold speed is threshold pace / .90.
        avg = threshold / pct
        total = avg * race_distance_mi
        label = f"{threshold_speed_percent:.0f}% of threshold speed from {format_pace(threshold)} threshold"
        return total, avg, label

    raise ValueError(f"Unknown target mode: {mode}")


def strategy_offsets_sec_per_mile(segments: pd.DataFrame, strategy: str, race_distance_mi: float) -> np.ndarray:
    mile_mid = (segments["mile_start"].to_numpy(dtype=float) + segments["mile_end"].to_numpy(dtype=float)) / 2.0
    offsets = np.zeros(len(segments), dtype=float)

    if strategy == "Even effort":
        return offsets

    if strategy == "Conservative first 5K":
        offsets = np.select(
            [mile_mid < 3.1, (mile_mid >= 3.1) & (mile_mid < 6.0), mile_mid > race_distance_mi - 6.2],
            [6.0, 2.0, -3.0],
            default=0.0,
        )
    elif strategy == "Negative split":
        offsets = np.where(mile_mid < race_distance_mi / 2.0, 3.0, -3.0)
    elif strategy == "Late-race protection":
        # A little quicker before the last 10K, then protects effort when fatigue rises.
        offsets = np.select(
            [mile_mid < 10.0, (mile_mid >= 10.0) & (mile_mid < race_distance_mi - 6.2), mile_mid >= race_distance_mi - 6.2],
            [0.0, -1.0, 4.0],
            default=0.0,
        )
    elif strategy == "Fast finish if controlled":
        offsets = np.select(
            [mile_mid < race_distance_mi * 0.25, mile_mid > race_distance_mi * 0.75],
            [2.0, -4.0],
            default=0.0,
        )

    return offsets.astype(float)


def build_pacing_plan(
    segments: pd.DataFrame,
    target_time_sec: float,
    race_distance_mi: float,
    uphill_cost_sec_per_100ft: float = 20.0,
    downhill_credit_sec_per_100ft: float = 8.0,
    max_downhill_credit_sec_per_mile: float = 12.0,
    max_pace_swing_sec_per_mile: float = 35.0,
    strategy: str = "Conservative first 5K",
) -> pd.DataFrame:
    """Create a mile-by-mile split plan that preserves the target finish time.

    The model is deliberately simple and transparent: it converts climbing into a
    per-mile time cost, gives a capped credit for descending, adds an optional race
    strategy shape, and then recenters all adjustments so the final time equals the
    user's target. It is a conservative gain/loss planning model inspired by
    grade-running energy-cost research (for example, Minetti et al., Journal of
    Applied Physiology, 2002) rather than a black-box race predictor.
    """
    if segments.empty:
        raise ValueError("No course segments were supplied.")
    if target_time_sec <= 0:
        raise ValueError("Target time must be greater than zero.")

    df = segments.copy().reset_index(drop=True)
    distance = df["distance_mi"].to_numpy(dtype=float)
    avg_pace_sec = target_time_sec / race_distance_mi

    gain = df["gain_ft"].fillna(0).to_numpy(dtype=float)
    loss = df["loss_ft"].fillna(0).to_numpy(dtype=float)

    uphill_cost = (gain / 100.0) * float(uphill_cost_sec_per_100ft)
    downhill_credit = (loss / 100.0) * float(downhill_credit_sec_per_100ft)
    downhill_cap = float(max_downhill_credit_sec_per_mile) * distance
    downhill_credit = np.minimum(downhill_credit, downhill_cap)

    hill_adjust_sec = uphill_cost - downhill_credit
    hill_adjust_sec_per_mile = np.divide(hill_adjust_sec, distance, out=np.zeros_like(hill_adjust_sec), where=distance > 0)

    raw_strategy = strategy_offsets_sec_per_mile(df, strategy, race_distance_mi)
    raw_adjust_per_mile = hill_adjust_sec_per_mile + raw_strategy

    max_swing = abs(float(max_pace_swing_sec_per_mile))
    if max_swing > 0:
        raw_adjust_per_mile = np.clip(raw_adjust_per_mile, -max_swing, max_swing)

    # Center by distance-weighted mean so total time remains exactly on target.
    weighted_mean = float(np.average(raw_adjust_per_mile, weights=distance))
    centered_adjust = raw_adjust_per_mile - weighted_mean
    pace_sec = avg_pace_sec + centered_adjust

    # Avoid impossible negative/zero paces if someone uses extreme settings.
    pace_sec = np.maximum(pace_sec, 180.0)

    # If the safety floor changed total time, recenter once more while preserving shape.
    current_total = float(np.sum(pace_sec * distance))
    correction_per_mile = (target_time_sec - current_total) / race_distance_mi
    pace_sec = pace_sec + correction_per_mile

    split_time_sec = pace_sec * distance
    cumulative_sec = np.cumsum(split_time_sec)

    df["hill_adjust_sec_per_mile"] = hill_adjust_sec_per_mile
    df["strategy_adjust_sec_per_mile"] = raw_strategy
    df["combined_adjust_sec_per_mile"] = centered_adjust
    df["target_pace_sec_per_mile"] = pace_sec
    df["split_time_sec"] = split_time_sec
    df["cumulative_time_sec"] = cumulative_sec
    df["target_pace"] = [format_pace(x) for x in pace_sec]
    df["split_time"] = [format_duration(x) for x in split_time_sec]
    df["cumulative_time"] = [format_duration(x, force_hours=True) for x in cumulative_sec]
    df["split_label"] = df.apply(
        lambda r: f"{int(r['split'])}" if abs(r["distance_mi"] - 1.0) < 0.005 else f"{r['mile_end']:.2f}",
        axis=1,
    )
    df["effort_cue"] = df.apply(_effort_cue, axis=1)
    return df


def _effort_cue(row: pd.Series) -> str:
    gain = float(row.get("gain_ft", 0) or 0)
    loss = float(row.get("loss_ft", 0) or 0)
    mile_end = float(row.get("mile_end", 0) or 0)
    max_grade = float(row.get("max_grade_percent", 0) or 0)
    min_grade = float(row.get("min_grade_percent", 0) or 0)

    if mile_end <= 3.1:
        return "Settle; stay smoother than goal effort."
    if gain >= 70 or max_grade >= 2.0:
        return "Climb: hold effort, shorten stride."
    if loss >= 80 or min_grade <= -2.0:
        return "Downhill: quick cadence, no braking."
    if mile_end >= 20:
        return "Commit to rhythm; fuel and form first."
    return "Steady rhythm."


def display_plan_table(plan: pd.DataFrame, include_adjustments: bool = False) -> pd.DataFrame:
    cols = [
        "split_label",
        "mile_start",
        "mile_end",
        "distance_mi",
        "target_pace",
        "split_time",
        "cumulative_time",
        "gain_ft",
        "loss_ft",
        "effort_cue",
    ]
    if include_adjustments:
        cols.insert(-1, "avg_grade_percent")
        cols.insert(-1, "combined_adjust_sec_per_mile")

    out = plan[cols].copy()
    out = out.rename(columns={
        "split_label": "Split",
        "mile_start": "Start mi",
        "mile_end": "End mi",
        "distance_mi": "Distance",
        "target_pace": "Target pace",
        "split_time": "Split time",
        "cumulative_time": "Elapsed",
        "gain_ft": "Gain ft",
        "loss_ft": "Loss ft",
        "avg_grade_percent": "Net grade %",
        "combined_adjust_sec_per_mile": "Adj sec/mi",
        "effort_cue": "Cue",
    })
    numeric_round = {
        "Start mi": 2,
        "End mi": 2,
        "Distance": 2,
        "Gain ft": 0,
        "Loss ft": 0,
        "Net grade %": 2,
        "Adj sec/mi": 1,
    }
    for col, decimals in numeric_round.items():
        if col in out.columns:
            out[col] = out[col].round(decimals)
    return out
