# Research notes for the pacing and fueling planner

This file explains the model choices used in the Streamlit app. The goal is to make the assumptions understandable to users without forcing them to edit technical controls.

## Pacing recommendation

The app defaults to **even effort with early restraint**.

For a flat course, that often looks close to even splits. For a course with hills, even effort means the target pace floats: uphill miles may be slower, downhill miles may be slightly faster, and the projected finish time is preserved by re-centering all split adjustments.

The runner profiles use these pacing defaults:

- First-timer / completion-focused: conservative first 5K
- Recreational / finish strong: conservative first 5K
- Enthusiast / PR attempt: even effort
- Performance / trained high-carb: controlled negative split

## Why not aggressive downhill pacing?

The app gives downhill credit, but caps it. This is intentional. Research on grade running shows energy cost decreases downhill up to a point, but downhill running also increases eccentric loading and braking demands. On a long road race, a runner should usually use downhills to relax and regain rhythm, not force an unsustainably fast split.

## Hill model

The app uses a simple gain/loss model:

```text
hill_adjustment = uphill_gain * uphill_cost - downhill_loss * downhill_credit
```

The result is converted to seconds per mile, capped, and then combined with the selected pacing strategy. The model is intentionally transparent and conservative rather than black-boxed.

The settings are grouped into three hidden-by-default hill responses:

- Leg-saving hills
- Balanced effort hills
- Course-optimized hills

## Fueling recommendation

The fueling planner targets grams of carbohydrate per hour and converts that target into gel timing based on estimated race time. This is easier for runners to understand than asking them to manually choose every gel mile.

Profile defaults:

- First-timer / completion-focused: 30–35 g/hr
- Recreational / finish strong: 35–45 g/hr
- Enthusiast / PR attempt: 50–60 g/hr
- Performance / trained high-carb: 60–75 g/hr

Higher carbohydrate intake should be practiced in long runs and workouts. Users with a history of GI distress should start lower and build tolerance gradually.

## References

Pacing:

- Sha J, et al. Pacing strategies in marathons: A systematic review. 2024. https://pmc.ncbi.nlm.nih.gov/articles/PMC11400961/
- Cuk I, et al. Running Variability in Marathon—Evaluation of the Pacing Strategy. 2024. https://pmc.ncbi.nlm.nih.gov/articles/PMC10890654/
- Suter D, et al. Even pacing is associated with faster finishing times in ultramarathon distance trail running. 2020. https://pmc.ncbi.nlm.nih.gov/articles/PMC7578994/
- Minetti AE, et al. Energy cost of walking and running at extreme uphill and downhill slopes. Journal of Applied Physiology. 2002. https://pubmed.ncbi.nlm.nih.gov/12183501/

Fueling:

- Jeukendrup A. Carbohydrate intake during exercise and performance. 2014. https://pmc.ncbi.nlm.nih.gov/articles/PMC4008807/
- Kerksick CM, et al. International Society of Sports Nutrition position stand: nutrient timing. 2017. https://pmc.ncbi.nlm.nih.gov/articles/PMC5596471/
- Wallis GA. Dietary Carbohydrate and the Endurance Athlete: Contemporary Perspectives. https://www.gssiweb.org/sports-science-exchange/article/dietary-carbohydrate-and-the-endurance-athlete-contemporary-perspectives
- Maurten Gel 100 product information. https://www.maurten.com/products/us/gel-100-box-us
- Maurten Gel 160 product information. https://www.maurten.com/products/us/gel-160-us-ca
