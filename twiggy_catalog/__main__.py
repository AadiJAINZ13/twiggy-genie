"""Build a verified local SQLite catalogue from the original v1 ZIP."""
import argparse
import hashlib
import io
import json
import os
from collections import Counter
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, BadZipFile

from sqlalchemy import insert, select
from sqlalchemy.exc import SQLAlchemyError

from .models import Base, Restaurant, Dish, DishAllergen, engine_for

SHA = "c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f"
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "twiggy_v1.sqlite3"


def read_source(source=None):
    if source is None:
        folders = [Path.home() / "Downloads", ROOT / "data", ROOT]
        candidates = [p for folder in folders for p in folder.glob("*twiggy_genie_v1*.zip")]
    else:
        candidates = [source]
    for path in candidates:
        if not path.is_file() or path.stat().st_size > 16_000_000:
            continue
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() == SHA:
            break
    else:
        raise ValueError("Original ZIP missing or changed. Pass --zip with the original downloaded v1 ZIP.")
    with ZipFile(io.BytesIO(raw)) as archive:
        def records(name):
            return json.loads(archive.read(f"twiggy_genie_v1/{name}.json"))
        return records("restaurants"), records("dishes"), records("intents")


def prepare(restaurants, dishes, intents):
    if Counter(r["id"] for r in restaurants) != Counter(f"R{i:03}" for i in range(1,121)):
        raise ValueError("Invalid restaurant IDs")
    if Counter(d["id"] for d in dishes) != Counter(f"D{i:04}" for i in range(1,3001)):
        raise ValueError("Invalid dish IDs")
    if Counter(d["restaurant_id"] for d in dishes) != Counter({r["id"]:25 for r in restaurants}):
        raise ValueError("Invalid menu links")
    if len(intents) != 40 or len({i["id"] for i in intents}) != 40:
        raise ValueError("Invalid evaluation set")
    links, menu = [], []
    for dish in dishes:
        row = dish.copy()
        tags = row.pop("allergens", None)
        if not isinstance(tags, list) or not all(isinstance(t,str) and t.strip() for t in tags):
            raise ValueError(f"Invalid allergens on {row['id']}")
        links.extend({"dish_id":row["id"], "allergen":t} for t in tags)
        menu.append(row)
    return [(Restaurant.__table__, restaurants), (Dish.__table__, menu),
            (DishAllergen.__table__, links)]


def verify(conn, batches):
    if conn.exec_driver_sql("PRAGMA integrity_check").scalars().all() != ["ok"]:
        raise ValueError("Database integrity check failed")
    if conn.exec_driver_sql("PRAGMA foreign_key_check").first():
        raise ValueError("Broken foreign key")
    for table, rows in batches:
        keys = [c.name for c in table.primary_key.columns]
        def key(row):
            return tuple(row[k] for k in keys)
        actual = [dict(row) for row in conn.execute(select(table)).mappings()]
        if sorted(actual, key=key) != sorted(rows, key=key):
            raise ValueError(f"{table.name} differs from v1. Existing database left untouched.")


def build(target, batches):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        engine = engine_for(target)
        try:
            with engine.connect() as conn:
                conn.exec_driver_sql("PRAGMA query_only=ON")
                conn.exec_driver_sql("BEGIN")
                verify(conn, batches)
        finally:
            engine.dispose()
        return "VERIFIED_EXISTING"
    with TemporaryDirectory(dir=target.parent) as folder:
        stage = Path(folder) / "stage.db"
        engine = engine_for(stage)
        try:
            with engine.begin() as conn:
                Base.metadata.create_all(conn)
                for table, rows in batches:
                    conn.execute(insert(table), rows)
            with engine.connect() as conn:
                verify(conn, batches)
        finally:
            engine.dispose()
        # Same-volume, no-overwrite publication. Windows rename fails if target exists.
        if os.name == "nt":
            stage.rename(target)
        else:
            os.link(stage, target)
    return "CREATED_AND_VERIFIED"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path)
    args = parser.parse_args()
    try:
        restaurants, dishes, intents = read_source(args.zip)
        batches = prepare(restaurants, dishes, intents)
        print(build(DEFAULT_DB, batches))
        print("Restaurants:", len(restaurants), "| Dishes:", len(dishes),
              "| Allergen links:", len(batches[-1][1]))
        print("Evaluation prompts kept separate:", len(intents))
        print("Database:", DEFAULT_DB)
    except (OSError, ValueError, KeyError, BadZipFile, SQLAlchemyError) as exc:
        print("Stopped:", str(exc).splitlines()[0], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
