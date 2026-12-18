# Foodwise · Meal logging API

Turn a meal description into editable portions, review nutrient estimates and save a daily log. This local Python demo implements the text-based workflow from our **AI Personal Food Logger** team project at Ajeenkya D. Y. Patil University.

**Provenance.** This is an AI-assisted reconstruction from the project report. The report contains screen captures, a process diagram and proposed tests. The code, six-food fixture and tests in this repository were written for this demonstration. The original application source and full food catalogue are outside its scope.

![Foodwise portion review in the local Flask demo](demo.png)

## Run locally

Use Python 3.11 or newer. From the repository root, run the following commands on macOS or Linux.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

On Windows, use `py -m venv .venv` and activate it with `.venv\Scripts\Activate.ps1` in PowerShell. Open [the local demo](http://127.0.0.1:5050) and choose **Review portions**. Change the rice to 150 g, then confirm and save. Refresh the page to see the saved meal.

## Reproducing the report example

The [original entry screen](report-entry.png) shows `4 rotis, butter chicken, 300 g rice`. The [portion review screen](report-review.png) provides a useful regression test.

| Portion | Energy (kcal) | Protein (g) | Sodium (mg) |
| --- | ---: | ---: | ---: |
| Four rotis, 160 g | 475 | 15.7 | 192 |
| Butter chicken, 200 g | 380 | 28 | 960 |
| Rice, 300 g | 390 | 8.1 | 3 |
| **Total** | **1,245** | **51.8** | **1,155** |

With half the rice, the total becomes 1,050 kcal. These are illustrative figures from the prototype. They are unsuitable for dietary decisions.

## API

| Method | Route | Behaviour |
| --- | --- | --- |
| GET | /api/foods | List supported foods and default serving weights in grams |
| POST | /api/preview | Parse a description or recalculate edited portions without saving |
| POST | /api/meals | Validate, recompute and store a confirmed meal |
| GET | /api/meals | Return meals and totals for today or a specified date using `?day=YYYY-MM-DD` |
| DELETE | /api/meals/{id} | Remove a meal from the local log |

```sh
curl -X POST http://127.0.0.1:5050/api/preview \\
  -H 'Content-Type: application/json' \\
  -d '{"text":"4 rotis, butter chicken, 300 g rice"}'

curl -X POST http://127.0.0.1:5050/api/meals \\
  -H 'Content-Type: application/json' \\
  -d '{"moment":"dinner","confirmed":true,"items":[{"food":"roti","grams":160},{"food":"butter chicken","grams":200},{"food":"rice","grams":150}]}'
```

## Design and tests

- The parser recognises quantities, gram weights and aliases. It suggests corrections for unknown names and waits for a new input.
- The server calculates nutrient totals from the catalogue. If a nutrient is missing, its total stays unknown.
- An explicit confirmation separates preview from storage. SQLite stores a snapshot of each meal and indexes its date.
- Run `python -m unittest -v` in the activated environment. Tests use temporary databases and cover parsing, the report example, validation, corrections, persistence, date filtering and deletion.

This single-user demo uses a local SQLite file and has no authentication. Keep it on localhost. The [report workflow](workflow.png) also describes optional photo recognition, which is outside this demo. No external AI service or API key is required.
