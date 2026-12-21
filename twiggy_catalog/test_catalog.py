"""Run with python -m unittest twiggy_catalog.test_catalog -v"""
from copy import deepcopy
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from sqlalchemy.exc import IntegrityError, InvalidRequestError
from sqlalchemy.orm import Session

from .__main__ import read_source, prepare, build
from .models import Restaurant, engine_for


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = read_source()

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "test.sqlite3"
        self.rows = prepare(*self.source)

    def test_import_and_replay(self):
        self.assertEqual(build(self.db, self.rows), "CREATED_AND_VERIFIED")
        before = self.db.read_bytes()
        self.assertEqual(build(self.db, self.rows), "VERIFIED_EXISTING")
        self.assertEqual(before, self.db.read_bytes())

    def test_original_values(self):
        build(self.db, self.rows)
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        for table, condition, expected in [
            ("restaurants","is_open=0",9), ("restaurants","open_hours='18:00-02:00'",12),
            ("dishes","spice_level=0",430), ("dishes","jain_friendly=1",768),
            ("dish_allergens","allergen='peanut'",372),
            ("dishes","id='D0001' AND restaurant_id='R001' AND price=343",1)]:
            self.assertEqual(db.execute(f"SELECT count(*) FROM {table} WHERE {condition}").fetchone()[0], expected)

    def test_drift_preserved(self):
        build(self.db, self.rows)
        db = sqlite3.connect(self.db)
        db.execute("UPDATE dishes SET price=1 WHERE id='D0001'")
        db.commit()
        db.close()
        before = self.db.read_bytes()
        with self.assertRaises(ValueError):
            build(self.db, self.rows)
        self.assertEqual(self.db.read_bytes(), before)

    def test_duplicate(self):
        data = deepcopy(self.source)
        data[1][0]["id"] = data[1][1]["id"]
        with self.assertRaises(ValueError):
            prepare(*data)

    def test_broken_link(self):
        self.rows[2][1][0]["dish_id"] = "D9999"
        with self.assertRaises(IntegrityError):
            build(self.db, self.rows)
        self.assertFalse(self.db.exists())

    def test_invalid_price(self):
        self.rows[1][1][0]["price"] = -1
        with self.assertRaises(IntegrityError):
            build(self.db, self.rows)
        self.assertFalse(self.db.exists())

    def test_missing_allergen_metadata(self):
        data = deepcopy(self.source)
        del data[1][0]["allergens"]
        with self.assertRaises(ValueError):
            prepare(*data)

    def test_description_excluded_by_default(self):
        build(self.db, self.rows)
        engine = engine_for(self.db)
        self.addCleanup(engine.dispose)
        with Session(engine) as session:
            restaurant = session.get(Restaurant, "R001")
            with self.assertRaises(InvalidRequestError):
                _ = restaurant.description

    def test_changed_archive(self):
        path = self.db.with_suffix(".zip")
        path.write_bytes(b"wrong version")
        with self.assertRaises(ValueError):
            read_source(path)
