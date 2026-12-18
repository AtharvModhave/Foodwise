"""Single-user, local demonstration of the Foodwise meal review workflow."""
from contextlib import closing
from datetime import date
from difflib import get_close_matches
from pathlib import Path
import json
import re
import sqlite3

from flask import Flask, abort, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

# Portion (g), kcal, protein (g), sodium (mg) per portion. First three
# examples reproduce the rounded values shown in the report's review screen.
CATALOGUE = {
    "roti": (40, 118.75, 3.925, 48),
    "butter chicken": (200, 380, 28, 960),
    "rice": (300, 390, 8.1, 3),
    # Extra illustrative fixtures for testing portion and missing-data handling.
    "dal": (150, 165, 9, None),
    "idli": (40, 58, 2, 75),
    "curd": (100, 60, 3.5, 45),
}
ALIASES = {
    "rotis": "roti", "chapati": "roti", "chapatis": "roti",
    "plain roti": "roti", "steamed rice": "rice", "chawal": "rice",
    "dahi": "curd", "idlis": "idli", "daal": "dal",
}
NUTRIENTS = ("kcal", "protein_g", "sodium_mg")
MOMENTS = ("breakfast", "lunch", "dinner", "snack")
PORTION = re.compile(
    r"(?:(\d+(?:\.\d+)?)\s*(?:(grams?|g|bowls?|servings?)\b\s*(?:of\s+)?)?)?([a-z ]+)"
)


def parse_meal(text):
    """Return editable quantities. Never silently pick a fuzzy match."""
    if not isinstance(text, str) or not text.strip() or len(text) > 500:
        abort(400, "Enter a meal description of 1 to 500 characters.")
    items = []
    for term in re.split(r",|\band\b", text.lower()):
        match = PORTION.fullmatch(" ".join(term.split()))
        if not match:
            abort(400, "Use comma-separated foods, for example 2 rotis, 150 g rice.")
        amount, unit, name = match.groups()
        name = name.strip()
        food = ALIASES.get(name, name)
        if food not in CATALOGUE:
            options = get_close_matches(name, [*CATALOGUE, *ALIASES], n=2)
            hint = " Try " + " or ".join(options) + "." if options else ""
            abort(422, f"Unknown food: {name}." + hint)
        multiplier = 1 if unit and unit.startswith("g") else CATALOGUE[food][0]
        items.append({"food": food, "grams": round(float(amount or 1) * multiplier, 3)})
    return items


def calculate(items):
    if not isinstance(items, list) or not 1 <= len(items) <= 20:
        abort(400, "Supply 1 to 20 foods.")
    clean = []
    for item in items:
        if not isinstance(item, dict):
            abort(400, "Each item must contain food and grams.")
        food, grams = item.get("food"), item.get("grams")
        if not isinstance(food, str) or food not in CATALOGUE:
            abort(422, "Choose a food from the catalogue.")
        if type(grams) not in (int, float) or not 0.001 <= grams <= 5000:
            abort(400, "Portions must be between 0.001 and 5000 grams.")
        portion, *values = CATALOGUE[food]
        nutrients = {k: None if v is None else v * grams / portion
                     for k, v in zip(NUTRIENTS, values)}
        clean.append({"food": food, "grams": grams, **nutrients})
    return {"items": clean, "totals": aggregate(clean)}


def aggregate(rows):
    # A missing nutrient makes that total incomplete. Never report it as zero.
    totals = {}
    for nutrient in NUTRIENTS:
        values = [row[nutrient] for row in rows]
        totals[nutrient] = None if None in values else round(sum(values), 2)
    return totals


def create_app(database=None):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 16_384
    db = database or Path(__file__).with_name("meals.sqlite3")
    with closing(sqlite3.connect(db)) as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS meals (
                id INTEGER PRIMARY KEY, day TEXT NOT NULL,
                moment TEXT NOT NULL, items TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS by_day ON meals(day);
        """)

    @app.errorhandler(HTTPException)
    def api_error(error):
        return jsonify(error=error.description), error.code

    @app.get("/")
    def index():
        return send_file(Path(__file__).with_name("index.html"))

    @app.get("/api/foods")
    def foods():
        return {key: row[0] for key, row in CATALOGUE.items()}

    def body():
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400, "Send a JSON object.")
        return data

    @app.post("/api/preview")
    def preview():
        data = body()
        items = parse_meal(data["text"]) if "text" in data else data.get("items")
        return calculate(items)

    @app.post("/api/meals")
    def save():
        data = body()
        if data.get("confirmed") is not True:
            abort(400, "Review the portions and confirm before saving.")
        moment = data.get("moment")
        if moment not in MOMENTS:
            abort(400, "Choose a meal moment.")
        meal = calculate(data.get("items"))
        day = date.today().isoformat()
        with closing(sqlite3.connect(db)) as con, con:
            row = con.execute("INSERT INTO meals(day, moment, items) VALUES (?,?,?)",
                              (day, moment, json.dumps(meal["items"])))
        return {**meal, "day": day, "moment": moment, "id": row.lastrowid}, 201

    @app.get("/api/meals")
    def history():
        day = request.args.get("day", date.today().isoformat())
        try:
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError
        except ValueError:
            abort(400, "Use YYYY-MM-DD.")
        with closing(sqlite3.connect(db)) as con:
            rows = con.execute("SELECT id, moment, items FROM meals WHERE day=? ORDER BY id",
                               (day,)).fetchall()
        meals = [{"id": key, "moment": moment, "items": json.loads(items)}
                 for key, moment, items in rows]
        return {"day": day, "meals": meals,
                "totals": aggregate([item for meal in meals for item in meal["items"]])}

    @app.delete("/api/meals/<int:key>")
    def remove(key):
        with closing(sqlite3.connect(db)) as con, con:
            if not con.execute("DELETE FROM meals WHERE id=?", (key,)).rowcount:
                abort(404, "Meal not found.")
        return "", 204

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5050)
