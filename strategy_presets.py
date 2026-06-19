from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable


@dataclass(frozen=True)
class HillModelPreset:
    """Settings for the simple gain/loss hill model in pacing.py."""

    label: str
    short_label: str
    uphill_cost_sec_per_100ft: float
    downhill_credit_sec_per_100ft: float
    max_downhill_credit_sec_per_mile: float
    max_pace_swing_sec_per_mile: float
    description: str


@dataclass(frozen=True)
class RunnerProfile:
    """Opinionated defaults for runner type, pacing, hills, and fueling."""

    label: str
    short_label: str
    description: str
    pacing_strategy: str
    hill_model: str
    marathon_carbs_g_per_hour: int
    half_carbs_g_per_hour: int
    marathon_threshold_speed_percent: float
    half_threshold_speed_percent: float
    gel_choice: str
    first_gel_min: int
    use_caffeine_late: bool
    rationale: str


PACING_STRATEGIES = [
    "Conservative first 5K",
    "Even effort",
    "Negative split",
    "Late-race protection",
    "Fast finish if controlled",
]

PACING_STRATEGY_DESCRIPTIONS = {
    "Conservative first 5K": "Start just slower than average, settle by mile 3–6, and preserve the option to finish stronger.",
    "Even effort": "Let pace vary with hills while keeping the effort steady across the race.",
    "Negative split": "Bias the first half slightly slower and the second half slightly quicker, useful when the goal is realistic and well practiced.",
    "Late-race protection": "Avoid aggressive late splits; useful for first-timers, hot days, or runners with a history of fading late.",
    "Fast finish if controlled": "A mild progression plan for runners who are confident the target is conservative.",
}

HILL_MODEL_PRESETS: Dict[str, HillModelPreset] = {
    "Leg-saving hills": HillModelPreset(
        label="Leg-saving hills",
        short_label="Conservative",
        uphill_cost_sec_per_100ft=22.0,
        downhill_credit_sec_per_100ft=4.0,
        max_downhill_credit_sec_per_mile=8.0,
        max_pace_swing_sec_per_mile=24.0,
        description=(
            "Gives back only a small amount of time on downhills and limits pace swings. "
            "Best when the runner is newer to the distance, worried about quad damage, or racing mainly to finish strong."
        ),
    ),
    "Balanced effort hills": HillModelPreset(
        label="Balanced effort hills",
        short_label="Balanced",
        uphill_cost_sec_per_100ft=20.0,
        downhill_credit_sec_per_100ft=7.0,
        max_downhill_credit_sec_per_mile=11.0,
        max_pace_swing_sec_per_mile=32.0,
        description=(
            "Lets climbs slow the target pace and gives a modest downhill credit, but still avoids chasing aggressive downhill splits. "
            "This is the default for most goal-time plans."
        ),
    ),
    "Course-optimized hills": HillModelPreset(
        label="Course-optimized hills",
        short_label="Performance",
        uphill_cost_sec_per_100ft=18.0,
        downhill_credit_sec_per_100ft=9.0,
        max_downhill_credit_sec_per_mile=14.0,
        max_pace_swing_sec_per_mile=40.0,
        description=(
            "Allows larger mile-to-mile variation for runners who are comfortable letting pace float with terrain. "
            "Still caps downhill gains because downhill economy does not equal unlimited free speed."
        ),
    ),
}

RUNNER_PROFILES: Dict[str, RunnerProfile] = {
    "First-timer / completion-focused": RunnerProfile(
        label="First-timer / completion-focused",
        short_label="First-timer",
        description="Best for newer marathoners/half-marathoners or anyone whose main goal is finishing in control.",
        pacing_strategy="Conservative first 5K",
        hill_model="Leg-saving hills",
        marathon_carbs_g_per_hour=35,
        half_carbs_g_per_hour=30,
        marathon_threshold_speed_percent=86.0,
        half_threshold_speed_percent=92.0,
        gel_choice="Maurten Gel 100 / Gel 100 CAF 100 — 25g carbs",
        first_gel_min=30,
        use_caffeine_late=False,
        rationale=(
            "Lower fueling targets reduce GI risk while still providing regular carbohydrate. "
            "The pacing model protects the first 5K and gives minimal downhill credit."
        ),
    ),
    "Recreational / finish strong": RunnerProfile(
        label="Recreational / finish strong",
        short_label="Recreational",
        description="Best for runners who have a goal time but want a low-risk plan that avoids an early fade.",
        pacing_strategy="Conservative first 5K",
        hill_model="Leg-saving hills",
        marathon_carbs_g_per_hour=45,
        half_carbs_g_per_hour=35,
        marathon_threshold_speed_percent=88.0,
        half_threshold_speed_percent=94.0,
        gel_choice="Maurten Gel 100 / Gel 100 CAF 100 — 25g carbs",
        first_gel_min=28,
        use_caffeine_late=True,
        rationale=(
            "The plan prioritizes even effort, slightly slower early miles, and a conservative carbohydrate target that many runners can practice."
        ),
    ),
    "Enthusiast / PR attempt": RunnerProfile(
        label="Enthusiast / PR attempt",
        short_label="Enthusiast",
        description="Best for trained runners aiming at a realistic PR or strong age-group result.",
        pacing_strategy="Even effort",
        hill_model="Balanced effort hills",
        marathon_carbs_g_per_hour=60,
        half_carbs_g_per_hour=50,
        marathon_threshold_speed_percent=90.0,
        half_threshold_speed_percent=96.0,
        gel_choice="Maurten Gel 100 / Gel 100 CAF 100 — 25g carbs",
        first_gel_min=25,
        use_caffeine_late=True,
        rationale=(
            "This uses the most research-supported default for road marathons: steady/even effort, small early restraint, and a moderate-high carbohydrate plan."
        ),
    ),
    "Performance / trained high-carb": RunnerProfile(
        label="Performance / trained high-carb",
        short_label="Performance",
        description="Best for experienced runners who have practiced higher carbohydrate intake and can handle pace changes on hills.",
        pacing_strategy="Negative split",
        hill_model="Course-optimized hills",
        marathon_carbs_g_per_hour=75,
        half_carbs_g_per_hour=60,
        marathon_threshold_speed_percent=92.0,
        half_threshold_speed_percent=98.0,
        gel_choice="Maurten Gel 160 — 40g carbs",
        first_gel_min=20,
        use_caffeine_late=True,
        rationale=(
            "Higher carb availability and a controlled negative split are only recommended here because the runner is assumed to have practiced both in training."
        ),
    ),
}


def profile_names() -> list[str]:
    return list(RUNNER_PROFILES.keys())


def hill_model_names() -> list[str]:
    return list(HILL_MODEL_PRESETS.keys())


def get_profile(label: str) -> RunnerProfile:
    return RUNNER_PROFILES[label]


def get_hill_model(label: str) -> HillModelPreset:
    return HILL_MODEL_PRESETS[label]


def carbs_for_race(profile: RunnerProfile, race_name: str) -> int:
    return profile.half_carbs_g_per_hour if "Half" in race_name else profile.marathon_carbs_g_per_hour


def threshold_percent_for_race(profile: RunnerProfile, race_name: str) -> float:
    return profile.half_threshold_speed_percent if "Half" in race_name else profile.marathon_threshold_speed_percent


def clamp_choice(value: str, choices: Iterable[str]) -> str:
    choices = list(choices)
    return value if value in choices else choices[0]
