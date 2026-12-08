# Explainable Traffic-Scene Decision System

An end-to-end explainable AI pipeline for traffic-scene analysis and driving
recommendations. Combines **YOLO-World** open-vocabulary detection for
general traffic objects, a dedicated **COCO-pretrained YOLOv8** for signal
localisation with a **vertical-thirds HSV color classifier**, **ODAM-style**
visual explanations, and a **SWI-Prolog** symbolic reasoner that produces a
**multi-level abstraction tree** tracing every recommendation all the way
back to raw pixels.

## Recommendations

The system can emit any of:

| Recommendation | When it fires |
|---|---|
| `stop` | Light is red or amber. |
| `go` | Light green AND no risks on the relevant risk surfaces. |
| `wait_then_go` | Forward intention, green light, risk ahead (pedestrian/bike). Wait for ahead to clear, then go. |
| `wait_proceed_then_go` | Turning, green light, risk ahead, but no risk in the turn direction. Wait ahead, then proceed through turn. |
| `wait_proceed_wait_then_go` | Turning, green light, risk ahead AND risk in the turn direction. Wait ahead, proceed, wait again, then go. |

## Dataset layout

Four folders, each with real traffic images:

```
dataset/
├── main_traffic_light/  # close-ups of the controlling signal
├── forward/             # scene straight ahead (pedestrians, bikes, oncoming vehicles)
├── left/                # scene approaching from the left (pedestrians, bikes)
└── right/               # scene approaching from the right (pedestrians, bikes)
```

Per driver intention, auxiliary folders analysed are:

- `forward` → `main_traffic_light` + `forward`
- `right` → `main_traffic_light` + `forward` + `right`
- `left` → `main_traffic_light` + `forward` + `left`
  (the `forward` image also supplies the oncoming-vehicle risk for a left turn)

## Install

```powershell
pip install -r requirements.txt
```

Requires **SWI-Prolog** on the system path; the path is configurable in
`config.yaml` under `paths.swipl_executable`. Default is
`C:/Program Files (x86)/swipl/bin/swipl.exe`.

The COCO YOLOv8 and YOLO-World weights are auto-downloaded on first run
(~70 MB total).

## Quick start

```powershell
# 1. verify the Prolog bridge end-to-end (10 canned test cases across all 5 recommendations)
python -m xai.prolog_bridge --selftest

# 2. run once from the CLI
python main.py --intention forward

# 3. interactive UI
streamlit run app.py
```

## Pipeline

```
┌─────────────────────────────────────────────────────────────────────────┐
│ 1. Scene selection      SceneAnalyzer picks a random image from         │
│                         main_traffic_light/ plus the auxiliary folders  │
│                         dictated by the driver's intention.             │
├─────────────────────────────────────────────────────────────────────────┤
│ 2. Dual detection        - TrafficLightDetector (COCO YOLOv8 class 9    │
│                            + vertical-thirds HSV) on the signal image   │
│                            → color = red | amber | green.               │
│                          - YOLO-World on each risk folder with          │
│                            per-folder open-vocabulary prompts.          │
├─────────────────────────────────────────────────────────────────────────┤
│ 3. Explanations          For every detection:                           │
│                           • bbox overlay (annotate)                     │
│                           • ODAM-style heatmap (odam_like_heatmap)      │
│                           • human-readable evidence list                │
│                           • for traffic lights, the vertical-thirds     │
│                             overlay with illumination scores            │
├─────────────────────────────────────────────────────────────────────────┤
│ 4. Fact mapping          fact_mapping.detections_to_facts emits the     │
│                         base facts the Prolog KB expects:               │
│                           traffic_light(red).                           │
│                           intention(forward).                           │
│                           pedestrian_ahead(yes).                        │
│                           pedestrian_to_the_left(no).                   │
│                           pedestrian_to_the_right(no).                  │
│                           bicycle_ahead(no).                            │
│                           bicycle_to_the_left(no).                      │
│                           bicycle_to_the_right(no).                     │
│                           oncoming_vehicle(no).                         │
│                         Which detection produced each fact is kept in   │
│                         a sidecar provenance dict.                      │
├─────────────────────────────────────────────────────────────────────────┤
│ 5. Reasoning             PrologBridge shells out to swipl with:         │
│                           • AddExplanationsPredicates.pl                │
│                           • runtime_facts.pl (per-query)                │
│                           • traffic_light_with_explanations_clean.pl    │
│                             (regenerated from traffic_light.pl +        │
│                              traffic_light_closures.pl through          │
│                              add_exp.py, then cleaned)                  │
│                         Every rule that fires asserts a why_* clause    │
│                         via add_explanation/3. After proving            │
│                         recommendation(R), the bridge dumps every       │
│                         asserted why_* so trace.py can walk the full    │
│                         derivation graph.                               │
├─────────────────────────────────────────────────────────────────────────┤
│ 6. Multi-level trace     trace.build_tree weaves the Prolog derivation  │
│                         graph with detection provenance into a          │
│                         recursive ExplanationTree. Each level moves     │
│                         further from the abstract recommendation and    │
│                         closer to the concrete image pixels.            │
└─────────────────────────────────────────────────────────────────────────┘
```

## Levels of abstraction

The explanation tree is the central XAI artefact. Example for a
`wait_then_go` scenario:

```
RECOMMENDATION         recommendation(wait_then_go)
   rule body:   wait_for_forward(yes), same_direction(yes)
├── DERIVED RULE       wait_for_forward(yes)
│     rule body:   traffic_light(green), risk_ahead(yes)
│   ├── BASE FACT      traffic_light(green)
│   │     ↳ DETECTION  COCO YOLOv8 traffic_light_green
│   │                   conf 0.83  bbox [1922, 528, 2114, 933]
│   │                   image main_traffic_light/green_light_02_iowa.jpg
│   │                   visual outputs/green_light_02_iowa_tl_odam.png
│   └── DERIVED RULE   risk_ahead(yes)
│         rule body:   pedestrian_ahead(yes)
│       └── BASE FACT  pedestrian_ahead(yes)
│             ↳ DETECTION YOLO-World pedestrian
│                         conf 0.47  bbox [...]
│                         image forward/image_4.jpeg
│                         visual outputs/image_4_forward_det0_odam.png
└── DERIVED RULE       same_direction(yes)
      rule body:   intention(forward)
    └── INPUT          intention(forward)
          ↳ User-supplied driver intention
```

Each node carries an explicit `level` and `kind` field so the UI can
render it as a collapsible tree ordered by abstraction depth.

## Project layout

```
abstractXAI/
├── app.py                        # Streamlit UI (4 tabs)
├── main.py                       # CLI entry point
├── config.yaml                   # paths, prompts, thresholds, intention policy
├── requirements.txt
├── add_exp.py                    # Prolog rule → explanation-augmented rules
├── xai/
│   ├── detector.py               # YOLO-World wrapper + ODAM-style heatmap
│   ├── traffic_light_model.py    # COCO YOLOv8 + vertical-thirds color classifier
│   ├── explanations.py           # DetectionExplanation dataclass
│   ├── fact_mapping.py           # detections → Prolog base facts (with provenance)
│   ├── prolog_bridge.py          # subprocess swipl bridge + 10-case selftest
│   ├── scene_analyzer.py         # orchestrator across the 4 folders
│   └── trace.py                  # multi-level abstraction ExplanationTree
├── tools/
│   ├── download_real_dataset.py  # pull real Wikimedia-licensed images
│   └── seed_dataset.py           # offline synthetic scene generator
├── prolg_code/
│   ├── traffic_light.pl                          # user-authored decision rules
│   ├── traffic_light_closures.pl                 # negation-as-failure completions
│   ├── traffic_light_with_explanations.pl        # generated by add_exp.py
│   ├── traffic_light_with_explanations_clean.pl  # bridge-cleaned, loaded at runtime
│   ├── AddExplanationsPredicates.pl              # add_explanation/3 helpers
│   └── runtime_facts.pl                          # per-query ground facts
├── dataset/                 # 4 folders, real images
└── outputs/                 # annotated + ODAM PNGs + trace_*.json per run
```

## Design notes

- **Two detectors, one pipeline.** YOLO-World's open-vocabulary prompts
  are strong for general-purpose objects but weak at distinguishing a red
  bulb from an amber one (the text prompt competes with the visual
  embedding). For traffic signals we use a COCO-pretrained YOLOv8 (class 9
  = "traffic light") trained on thousands of labeled instances; color is
  then decided by a vertical-thirds HSV classifier exploiting the
  physical prior that traffic lights are always arranged red-amber-green
  top-to-bottom. YOLO-World still handles pedestrians, bicycles, and
  vehicles.
- **ODAM-style visual.** The repo includes a deterministic, model-free
  visual explanation: a gradient-magnitude map of the detected region
  modulated by a Gaussian centered on the bbox, overlaid with a JET
  colormap. Traffic lights additionally get a vertical-thirds overlay
  showing which third was identified as lit.
- **Prolog closures.** The user-authored `traffic_light.pl` defines only
  the positive side of derived risk predicates (`risk_ahead(yes)`,
  `risk_turn_*(yes)`) and only the `no` branch of
  `risk_changing_direction`. `traffic_light_closures.pl` adds the missing
  symmetric clauses via `not/1` negation-as-failure so every rule in the
  base file can resolve under closed-world semantics. Both files are
  concatenated before being passed through `add_exp.py`, so every rule
  gets `add_explanation/3` injected and is visible in the final why_*
  graph.
- **Subprocess Prolog bridge.** PySWIP requires matching Python/SWI
  architecture, and the installed SWI-Prolog is 32-bit; shelling out to
  `swipl.exe` sidesteps both issues and keeps every query stateless.
- **Why `not(...)` instead of `\+ ...`.** The closures express negation
  as `not(X)` rather than `\+ X` because `add_exp.py` wraps each body
  literal in single quotes to build `add_explanation` argument atoms, and
  `'\+ X'` makes SWI treat `\+` as an unrecognised character escape.

## Verification

```powershell
# 10 cases covering all 5 recommendations, every intention
python -m xai.prolog_bridge --selftest

# End-to-end on your real images
python main.py --intention left --seed 42
```

Current selftest status: **10 / 10 pass**.
