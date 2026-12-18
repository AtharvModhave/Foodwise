import tempfile
import unittest
from pathlib import Path

from app import create_app


class MealTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "test.sqlite"
        self.client = create_app(self.db).test_client()
        self.meal = {"moment": "dinner", "confirmed": True,
                     "items": [{"food": "rice", "grams": 150}]}

    def preview(self, text):
        return self.client.post("/api/preview", json={"text": text})

    def save(self, **changes):
        return self.client.post("/api/meals", json=self.meal | changes)

    def today(self):
        return self.client.get("/api/meals").get_json()

    def test_report_example(self):
        out = self.preview("4 rotis, butter chicken, 300 g rice").get_json()
        self.assertEqual([x["grams"] for x in out["items"]], [160, 200, 300])
        self.assertEqual(out["totals"], {"kcal": 1245, "protein_g": 51.8, "sodium_mg": 1155})

    def test_preview_is_not_saved(self):
        self.assertEqual(self.preview("1 bowl of dal and 2 chapatis").status_code, 200)
        self.assertEqual(self.today()["meals"], [])

    def test_correction(self):
        rice = self.preview("300g rice").get_json()["items"][0]
        rice["grams"] = 150
        edited = self.client.post("/api/preview", json={"items": [rice]})
        self.assertEqual(edited.get_json()["totals"]["kcal"], 195)

    def test_confirmation_required(self):
        self.assertEqual(self.save(confirmed=False).status_code, 400)
        self.assertFalse(self.today()["meals"])

    def test_server_recomputes_totals(self):
        self.assertEqual(self.save(totals={"kcal": 1}).status_code, 201)
        self.assertEqual(self.today()["totals"]["kcal"], 195)

    def test_persistence(self):
        self.save()
        other = create_app(self.db).test_client()
        self.assertEqual(len(other.get("/api/meals").get_json()["meals"]), 1)

    def test_day_and_deletion(self):
        key = self.save().get_json()["id"]
        self.save(moment="lunch")
        self.assertEqual(self.today()["totals"]["kcal"], 390)
        self.assertEqual(self.client.delete(f"/api/meals/{key}").status_code, 204)
        self.assertEqual(self.today()["totals"]["kcal"], 195)
        self.assertEqual(self.client.delete(f"/api/meals/{key}").status_code, 404)

    def test_date_filter(self):
        self.save()
        self.assertEqual(self.client.get("/api/meals?day=2000-01-01").get_json()["meals"], [])
        self.assertEqual(self.client.get("/api/meals?day=2026-02-30").status_code, 400)

    def test_incomplete_data(self):
        self.save(items=[{"food": "dal", "grams": 75}])
        self.save()
        self.assertIsNone(self.today()["totals"]["sodium_mg"])
        self.assertEqual(self.today()["totals"]["kcal"], 277.5)

    def test_typo_suggests_but_never_saves(self):
        r = self.preview("rotii")
        self.assertEqual(r.status_code, 422)
        self.assertIn("roti", r.get_json()["error"])
        self.assertFalse(self.today()["meals"])

    def test_invalid_portions(self):
        for grams in (True, "100", None, 0, -1, 5001):
            with self.subTest(grams=grams):
                self.assertEqual(self.save(items=[{"food": "rice", "grams": grams}]).status_code, 400)

    def test_bad_requests(self):
        for text in ("", "   ", "-3 rice", "0 roti", "a" * 501):
            with self.subTest(text=text):
                self.assertEqual(self.preview(text).status_code, 400)
        self.assertEqual(self.save(moment="invalid").status_code, 400)
        self.assertEqual(self.save(items=[]).status_code, 400)
        self.assertEqual(self.client.post("/api/preview", json=[]).status_code, 400)

    def test_home_and_catalogue(self):
        with self.client.get("/") as response:
            self.assertIn(b"Review portions", response.data)
        self.assertEqual(self.client.get("/api/foods").get_json()["roti"], 40)
