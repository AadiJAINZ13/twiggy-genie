"""Twiggy Genie, step 1. Read the organiser ZIP without extracting or executing it.
Python 3.10+. No third-party dependencies. Run python twiggy_audit.py --help.
Only a structural audit: field semantics must be checked against the brief.
"""
import argparse
import csv
import hashlib
import io
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

FILES = ("restaurants.json", "restaurants.csv", "dishes.json", "dishes.csv",
         "intents.json", "readme.md")
MAX_BYTES = 8 * 1024 * 1024


def locate():
    candidates = set()
    for folder in (Path.home() / "Downloads", Path.cwd(), Path.cwd() / "data"):
        candidates.update(p.resolve() for p in folder.glob("*twiggy_genie_v1*.zip") if p.is_file())
    if len(candidates) != 1:
        raise ValueError(f"Found {len(candidates)} matching ZIPs. Specify one ZIP path as an argument.")
    return candidates.pop()


def read_bundle(path):
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Unexpected ZIP size (>16 MiB). Check the dataset version.")
    files = {}
    parents = set()
    with zipfile.ZipFile(path) as archive:
        for item in archive.infolist():
            if item.is_dir():
                continue
            name = PurePosixPath(item.filename.replace(chr(92), "/"))
            key = name.name.lower()
            if key not in FILES:
                continue
            if key in files:
                raise ValueError(f"Duplicate archive entry for {key}")
            parents.add(name.parent)
            with archive.open(item) as stream:
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES or not raw.strip():
                raise ValueError(f"Empty or oversized file: {key}")
            files[key] = raw.decode("utf-8-sig")
    missing = sorted(set(FILES) - files.keys())
    if missing:
        raise ValueError("Missing: " + ", ".join(missing))
    if len(parents) != 1:
        raise ValueError("Expected all six files in one folder.")
    return files


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field {key!r}")
        result[key] = value
    return result


def invalid_number(value):
    raise ValueError(f"Invalid JSON number {value}")


def schema(rows):
    counts = {}
    for row in rows:
        for field, value in row.items():
            counts.setdefault(field, Counter())[type(value).__name__] += 1
    return {key: {"types": dict(count), "missing": len(rows) - sum(count.values())}
            for key, count in sorted(counts.items())}


def identifier(value):
    if type(value) not in (str, int):
        return ""
    return str(value).strip()


class Audit:
    """Accumulate check results separately from raw catalogue content."""
    def __init__(self):
        self.errors = []
        self.review = []
        self.tables = {}
        self.ids = {}

    def table(self, name, files):
        obj = json.loads(files[name + ".json"], object_pairs_hook=unique_object,
                         parse_constant=invalid_number)
        if isinstance(obj, dict):
            obj = obj.get(name, obj.get("data", obj))
        if not isinstance(obj, list) or not obj or not all(isinstance(r, dict) and r for r in obj):
            self.review.append(f"{name}: expected nonempty list of objects. Inspect source format.")
            self.tables[name] = {"root_type": type(obj).__name__}
            return
        fields = schema(obj)
        info = {"rows": len(obj), "fields": fields}
        self.tables[name] = info
        if name == "intents":
            return
        reader = csv.reader(io.StringIO(files[name + ".csv"], newline=""), strict=True)
        header = next(reader, [])
        if not header or len(header) != len(set(header)) or any(not k.strip() for k in header):
            raise ValueError(f"{name}: invalid CSV header")
        rows = [row for row in reader if row]
        if any(len(row) != len(header) for row in rows):
            raise ValueError(f"{name}: malformed CSV row width")
        info.update(csv_rows=len(rows), csv_fields=header)
        if len(rows) != len(obj):
            self.errors.append(f"{name}: CSV/JSON row count mismatch")
        key = next((k for k in (name[:-1] + "_id", "id") if k in fields), None)
        info["assumed_id_field"] = key
        if key is None:
            self.review.append(f"{name}: ID field not recognised")
        else:
            ids = Counter(identifier(r.get(key)) for r in obj)
            self.ids[name] = set(ids) - {""}
            info["blank_ids"] = ids.get("", 0)
            info["duplicate_keys"] = sum(n > 1 for k, n in ids.items() if k)
            if info["blank_ids"] or info["duplicate_keys"]:
                self.errors.append(f"{name}: missing or duplicate IDs under assumed key {key}")
            if key in header:
                index = header.index(key)
                if Counter(r[index].strip() for r in rows) != ids:
                    self.errors.append(f"{name}: CSV/JSON ID mismatch")
            else:
                self.review.append(f"{name}: CSV ID comparison skipped")
        if name == "dishes":
            if "restaurant_id" in fields and "restaurants" in self.ids:
                bad = sum(identifier(r.get("restaurant_id")) not in self.ids["restaurants"] for r in obj)
                info["unlinked_rows"] = bad
                if bad:
                    self.errors.append(f"{bad} dishes have no matching restaurant")
            else:
                self.review.append("Restaurant link check skipped. Verify key names.")

    def run(self, files):
        for name in ("restaurants", "dishes", "intents"):
            self.table(name, files)
        return {"status": "CHECK_FAILED" if self.errors else "REVIEW" if self.review else "STRUCTURE_OK",
                "scope": "Structure, counts and detected IDs only. No ordering or AI accuracy measured.",
                "errors": self.errors, "review": self.review, "tables": self.tables,
                "organizer_readme": files["readme.md"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", nargs="?", type=Path, help="Original dataset ZIP")
    args = parser.parse_args()
    try:
        path = args.zip or locate()
        report = Audit().run(read_bundle(path))
        report["source_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        target = path.with_name("twiggy_schema_report.json")
        for index in range(1, 1001):
            try:
                with target.open("x", encoding="utf-8") as output:
                    json.dump(report, output, indent=2, ensure_ascii=False)
                break
            except FileExistsError:
                target = path.with_name(f"twiggy_schema_report_{index}.json")
        else:
            raise ValueError("Too many existing report copies.")
        print("Status:", report["status"])
        for name, info in report["tables"].items():
            print(name, info.get("rows", "needs review"))
        for note in report["errors"] + report["review"]:
            print("-", note)
        print("Report:", target)
        return 1 if report["errors"] else 0
    except (OSError, ValueError, csv.Error, zipfile.BadZipFile, RuntimeError, EOFError) as exc:
        print("Audit stopped:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
