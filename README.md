# Grandma’s Marathon + Half Marathon Pacing Planner

A Streamlit app for creating a mile-by-mile pacing plan for Grandma’s Marathon and the Garry Bjorklund Half Marathon. The app now centers the user experience around **runner-type presets** instead of exposing a wall of adjustment sliders.

Users choose a runner type, enter a goal time/pace/threshold pace, and receive:

- a hill-aware mile-by-mile target pace plan,
- estimated split and completion times,
- a gel schedule based on target carbohydrate intake per hour,
- a research/model explanation tab,
- and a course visualizer adapted from the original visualizer code.

## What changed in this version

The first version had too many visible sliders. This version keeps the same calculation power but hides detailed tuning behind collapsed expanders.

Main user flow:

1. Pick the race.
2. Pick a runner type.
3. Enter a target by finish time, pace, or threshold pace.
4. Review the recommended pacing and fueling plan.

Optional controls are still available under:

- **Optional strategy overrides**
- **Optional threshold tuning**
- **Advanced model tuning**
- **Show technical pacing adjustment columns**

## Runner-type presets

| Profile | Best for | Default pacing | Hill response | Marathon carbs/hr | Half carbs/hr |
|---|---|---:|---:|---:|---:|
| First-timer / completion-focused | Newer runners or cautious race-day plans | Conservative first 5K | Leg-saving hills | 35g | 30g |
| Recreational / finish strong | Goal-time runners who want low fade risk | Conservative first 5K | Leg-saving hills | 45g | 35g |
| Enthusiast / PR attempt | Trained runners aiming for a realistic PR | Even effort | Balanced effort hills | 60g | 50g |
| Performance / trained high-carb | Experienced runners who have practiced high-carb fueling | Negative split | Course-optimized hills | 75g | 60g |

These are not medical prescriptions. They are practical defaults based on common endurance guidelines and pacing research. Runners should practice fueling and pacing in training before race day.

## Pacing model

The app uses a simple, transparent **gain/loss hill model** rather than a black-box physiological model.

For each mile or final partial split:

1. Uphill gain adds seconds.
2. Downhill loss subtracts seconds.
3. Downhill credit is capped because downhill running does not create unlimited free speed and can increase muscular damage/fatigue.
4. A race strategy shape is added, such as conservative first 5K, even effort, or negative split.
5. Adjustments are re-centered so the final projected time still equals the selected goal.

The hill model is **informed by Minetti et al. 2002**, which shows that running energy cost changes with uphill and downhill grade. The app does not directly force the full Minetti polynomial onto road-marathon splits because that can overcorrect for rolling road courses and noisy GPS elevation. Instead, the preset hill profiles use conservative gain/loss coefficients and caps.

### Hill responses

| Hill response | Use case | Model behavior |
|---|---|---|
| Leg-saving hills | First-timers, recreational runners, hot days, quad-protection | Higher uphill caution, low downhill credit, smaller pace swings |
| Balanced effort hills | Most trained goal-time plans | Moderate uphill cost, modest downhill credit, moderate pace swings |
| Course-optimized hills | Experienced runners comfortable with terrain-based pacing | Larger allowed pace swings and more downhill credit, still capped |

## Fueling model

The fueling planner uses target **grams of carbohydrate per hour** and converts that to gel timing based on the projected pacing plan.

Defaults are Maurten-style gel units:

- Maurten Gel 100 / Gel 100 CAF 100: 25g carbohydrate
- Maurten Gel 160: 40g carbohydrate
- Custom gel amount: editable

The app estimates:

- gel number,
- elapsed time,
- projected course mile,
- nearest aid station guidance,
- carbohydrate per gel,
- cumulative carbohydrate,
- and optional late-race caffeine flags.

Fueling targets are intentionally lower for first-timer/recreational plans and higher only for runners who have practiced higher carbohydrate intake.

## Scientific and practical references used

Pacing:

- Sha J, et al. **Pacing strategies in marathons: A systematic review.** 2024. https://pmc.ncbi.nlm.nih.gov/articles/PMC11400961/
- Cuk I, et al. **Running Variability in Marathon—Evaluation of the Pacing Strategy.** 2024. https://pmc.ncbi.nlm.nih.gov/articles/PMC10890654/
- Suter D, et al. **Even pacing is associated with faster finishing times in ultramarathon distance trail running.** 2020. https://pmc.ncbi.nlm.nih.gov/articles/PMC7578994/
- Minetti AE, Moia C, Roi GS, Susta D, Ferretti G. **Energy cost of walking and running at extreme uphill and downhill slopes.** Journal of Applied Physiology. 2002. https://pubmed.ncbi.nlm.nih.gov/12183501/

Fueling:

- Jeukendrup A. **Carbohydrate intake during exercise and performance.** 2014. https://pmc.ncbi.nlm.nih.gov/articles/PMC4008807/
- Kerksick CM, et al. **International Society of Sports Nutrition position stand: nutrient timing.** 2017. https://pmc.ncbi.nlm.nih.gov/articles/PMC5596471/
- Wallis GA. **Dietary Carbohydrate and the Endurance Athlete: Contemporary Perspectives.** GSSI Sports Science Exchange. https://www.gssiweb.org/sports-science-exchange/article/dietary-carbohydrate-and-the-endurance-athlete-contemporary-perspectives
- Maurten Gel 100 product information. https://www.maurten.com/products/us/gel-100-box-us
- Maurten Gel 160 product information. https://www.maurten.com/products/us/gel-160-us-ca

## Project structure

```text
.
├── app.py
├── course_io.py
├── fueling.py
├── pacing.py
├── strategy_presets.py
├── visualizer.py
├── requirements.txt
├── README.md
├── RESEARCH_NOTES.md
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

## Notes

- The app works without a GPX, but the hill adjustment will be flat until real course data is supplied.
- The marker CSV includes aid-station defaults; verify current-year race details before publishing final guidance.
- The app is not affiliated with Grandma’s Marathon, Garry Bjorklund Half Marathon, or Maurten.


## Streamlit version note

This app uses `st.iframe` and the newer `width="stretch"` API to avoid Streamlit deprecation warnings. Use Streamlit 1.56 or newer.
