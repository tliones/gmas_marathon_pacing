# Grandma’s Marathon + Half Marathon Pacing Planner

A Streamlit app for creating a mile-by-mile pacing plan for Grandma’s Marathon and the Garry Bjorklund Half Marathon. It supports goal time, goal pace, or threshold-pace inputs; adjusts splits for course elevation; creates an estimated elapsed-time table; and generates a gel schedule using a Maurten-style carbohydrate-per-hour approach.

## What the app includes

- Race selector for Grandma’s Marathon or Garry Bjorklund Half Marathon.
- Goal input by finish time, pace per mile, or threshold pace.
- Optional GPX upload. The app computes mileage, smoothed elevation, grade, gain, and loss.
- Optional course CSV upload or packaged `data/grandmas_course_points.csv`.
- Hill-aware pacing model with editable uphill cost, downhill credit, max pace swing, and race strategy.
- Mile-by-mile pacing table with target pace, split time, cumulative elapsed time, gain/loss, and effort cues.
- Fueling table with gel timing, planned mile, nearby aid station, carbs, and caffeine-optional flags.
- Course visualizer tab with static map/elevation and an optional YouTube/video-mile-sync component adapted from the original visualizer.
- CSV downloads for pacing, fueling, and normalized course data.

## Project structure

```text
.
├── app.py
├── course_io.py
├── fueling.py
├── pacing.py
├── visualizer.py
├── requirements.txt
├── README.md
├── .gitignore
├── .streamlit/
│   └── config.toml
└── data/
    ├── grandmas_course_markers.csv
    ├── course_points_template.csv
    └── video_mile_sync_template.csv
```

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Deploy on Streamlit Community Cloud

1. Create a new GitHub repo.
2. Upload these files to the repo.
3. In Streamlit Community Cloud, choose the repo and set the main file path to `app.py`.
4. Add a real course file as `data/grandmas_course_points.csv`, or use the in-app GPX uploader.

## Course data options

### Best option: upload GPX in the app

Use the sidebar and choose **Upload GPX**. The app will calculate distance, smooth elevation, and derive grade.

### Packaged CSV option

Put this file in the repo:

```text
data/grandmas_course_points.csv
```

Recommended columns:

```csv
mile,lat,lon,elevation_smooth_ft
0.0,46.8569,-91.9426,610
0.1,46.8558,-91.9411,609
...
```

The app can also use these column names:

- `latitude` / `longitude` instead of `lat` / `lon`
- `elevation_ft`
- `elevation_m` or `ele`
- `distance_mi` or `distance_miles` instead of `mile`

For the half marathon, the app can use the final 13.1 miles of a full marathon GPX/CSV, or it can use a half-marathon-specific file.

## Video visualizer data

The visualizer tab can use a YouTube video ID plus a sync CSV. The included `data/video_mile_sync_template.csv` is only a template. Replace it with real sync data:

```csv
mile,video_second,time_mmss,landmark_or_note
0,0,0:00,Start
1,205,3:25,Mile 1
2,418,6:58,Mile 2
```

Columns accepted for time include `video_second`, `time_mmss`, `timestamp`, `time`, `seconds`, or `time_seconds`.

## Hill pacing model

The model is intentionally transparent and adjustable:

1. Each split gets a hill adjustment from gain and loss.
2. Uphill gain adds seconds using the sidebar setting `sec per 100 ft gain`.
3. Downhill loss subtracts seconds, capped by `max downhill credit sec/mi`.
4. A strategy profile can make early miles more conservative or bias toward a negative split.
5. The adjustments are re-centered so the estimated finish time matches the selected goal.

Tune the sliders based on the athlete. Some runners gain more from downhills; others need more protection from quad damage or late-race fatigue.

## Fueling model

The fueling planner uses target grams of carbohydrate per hour, gel carbohydrate amount, first gel time, and projected pace to estimate gel timing and mile location. It defaults to common Maurten units:

- Gel 100 / Gel 100 CAF 100: 25g carbohydrate
- Gel 160: 40g carbohydrate

This is a planning aid, not medical advice. Athletes should practice the plan in training and adjust for heat, GI tolerance, caffeine tolerance, and actual fluid intake.

## Notes

- The app works without a GPX, but the hill adjustment will be flat until real course data is supplied.
- The marker CSV includes aid-station defaults; verify current-year race details before publishing final guidance.
- The app is not affiliated with Grandma’s Marathon, Garry Bjorklund Half Marathon, or Maurten.
