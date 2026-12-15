#!/usr/bin/env python3
"""Compare the new catalogue with the last committed snapshot and publish updates."""

import hashlib
import json
import subprocess
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from paths import ROOT, DOCS, STATE_FILE, CATALOG_FILE, UPDATES_FILE
import manual_products
from image_diff import match_image_hashes

CATALOG = CATALOG_FILE
REPORT = UPDATES_FILE
PRODUCT_UPDATED = DOCS / "product-updated.js"
BASE_REF = "HEAD"


def committed(path):
    result = subprocess.run(
        ["git", "show", f"{BASE_REF}:{path}"], cwd=ROOT, capture_output=True, check=False
    )
    return result.stdout if result.returncode == 0 else None


def old_json(path, default):
    data = committed(path)
    return json.loads(data) if data else default


def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def record_product_updates(entries, timestamp):
    """Keep the latest report timestamp by product number, in China local time."""
    if PRODUCT_UPDATED.exists():
        source = PRODUCT_UPDATED.read_text(encoding="utf-8").strip()
        dates = json.loads(source.removeprefix("window.PRODUCT_UPDATED=").removesuffix(";"))
    else:
        dates = {}
    updated_at = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone(
        timezone(timedelta(hours=8))
    ).isoformat(timespec="seconds")
    for entry in entries:
        number = str(entry.get("product_number") or "").strip().upper()
        if number and entry.get("type") in ("added", "changed"):
            dates[number] = max(dates.get(number, ""), updated_at)
    payload = json.dumps(dict(sorted(dates.items())), ensure_ascii=False, indent=2)
    PRODUCT_UPDATED.write_text(f"window.PRODUCT_UPDATED={payload};\n", encoding="utf-8")


def image_hashes(product, previous=False, cache=None):
    hashes = []
    for image in product.get("images", []):
        path = f"docs/{image}"
        hashes.append(digest(committed(path)) if previous else current_image_hash(image, cache))
    return hashes


def current_image_hash(path, cache=None):
    if not path.startswith("images/") or ".." in Path(path).parts:
        return None
    if cache is not None and path in cache:
        return cache[path] or None
    image = DOCS / path
    value = digest(image.read_bytes()) if image.is_file() else None
    if cache is not None:
        cache[path] = value
    return value


def stamp_images(entry, cache=None):
    images = entry.get("images", {})
    entry["image_counts"] = {key: len(images.get(key, [])) for key in ("added", "changed")}
    images["hashes"] = {
        path: current_image_hash(path, cache)
        for key in ("added", "changed") for path in images.get(key, [])
    }


def prune_old_images(history, cache=None):
    dirty = False
    for run in history.get("updates", []):
        for entry in run.get("entries", []):
            images = entry.get("images", {})
            dirty |= "image_counts" not in entry
            entry.setdefault("image_counts", {key: len(images.get(key, [])) for key in ("added", "changed")})
            hashes = images.get("hashes", {})
            for key in ("added", "changed"):
                kept = [
                    path for path in images.get(key, [])
                    if hashes.get(path) and current_image_hash(path, cache) == hashes[path]
                ]
                dirty |= kept != images.get(key)
                images[key] = kept
            retained = {
                path: hashes[path] for key in ("added", "changed") for path in images.get(key, [])
            }
            dirty |= retained != images.get("hashes")
            images["hashes"] = retained
    return dirty


def compare_images(old, new, old_hashes, new_hashes):
    matched, unmatched_old, unmatched_new = match_image_hashes(old_hashes, new_hashes)
    replaced_count = min(len(unmatched_old), len(unmatched_new))
    changed = unmatched_new[:replaced_count]
    added = unmatched_new[replaced_count:]
    # Put genuinely new or replaced pictures first; preserve the relative order of the rest.
    # Dual-source Ferrari galleries always keep the shop photos first.
    priority = set() if new.get("looksmart") else set(unmatched_new)
    order = sorted(range(len(new_hashes)), key=lambda index: (index not in priority, index))
    moved = [{"from": before + 1, "to": order.index(after) + 1} for before, after in matched if before != order.index(after)]
    new["images"] = [new["images"][index] for index in order]
    return {
        "added": [new["images"][order.index(index)] for index in added],
        "changed": [new["images"][order.index(index)] for index in changed],
        "moved": moved,
        "removed_count": len(unmatched_old) - replaced_count,
    }


def changes_for(old, new):
    labels = {"name": "名称", "availability": "Availability", "price": "价格", "url": "商品链接"}
    fields = []
    for key, label in labels.items():
        before, after = old.get(key, ""), new.get(key, "")
        if before != after:
            fields.append({"field": label, "before": before, "after": after})
    old_properties, new_properties = old.get("properties", {}), new.get("properties", {})
    for key in sorted(set(old_properties) | set(new_properties)):
        before, after = old_properties.get(key, ""), new_properties.get(key, "")
        if before != after:
            fields.append({"field": key, "before": before, "after": after})
    return fields


def product_meta(product):
    properties = product.get("properties", {})
    return {
        "product_number": properties.get("Product number", ""),
        "scale": properties.get("Scale", ""),
    }


def previous_snapshot():
    """Read historical snapshots from either side of the data/ migration."""
    state = old_json("data/state.json", None)
    return old_json("state.json", {"items": {}}) if state is None else state


def publish(catalog=None, manual=None):
    import shards
    if catalog is None:
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    if manual is None:
        manual = manual_products.sync_hashes(catalog)
    cache = manual["imageHashes"].copy()
    old_catalog = old_json("data/catalog.json", None)
    if old_catalog is None:
        old_catalog = old_json("docs/catalog.json", {"products": []})
    previous = {item["id"]: item for item in old_catalog.get("products", [])}
    current = {item["id"]: item for item in catalog["products"]}
    old_state = previous_snapshot().get("items", {})
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    new_state = state.get("items", {})
    changed_ids = set().union(*(state.get("changes", {}).get(key, []) for key in ("added", "changed", "removed")))
    changed_ids |= set(previous) ^ set(current)
    entries = []
    for product_id in sorted(changed_ids):
        old, new = previous.get(product_id), current.get(product_id)
        if new is None:
            if old is not None and not product_id.startswith("bbr-"):
                entries.append({"type": "removed", "id": product_id, "name": old["name"], "url": old.get("url", ""), **product_meta(old), "fields": [], "images": {}})
            continue
        fields = changes_for(old or {}, new) if old else []
        before_cover = old_state.get(product_id, {}).get("image_url", "")
        after_cover = new_state.get(product_id, {}).get("image_url", "")
        if old and product_id in new_state and before_cover != after_cover:
            fields.append({"field": "封面链接", "before": before_cover, "after": after_cover})
        images = compare_images(old or {}, new, image_hashes(old, True) if old else [], image_hashes(new, cache=cache))
        if old is None or fields or any(images.values()):
            entries.append({"type": "added" if old is None else "changed", "id": product_id, "name": new["name"], "url": new.get("url", ""), **product_meta(new), "fields": fields, "images": images})
    original = REPORT.read_text(encoding="utf-8") if REPORT.exists() else ""
    history = json.loads(original) if original else {"updates": []}
    dirty = prune_old_images(history, cache)
    if entries:
        catalog_text = json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"
        if CATALOG.read_text(encoding="utf-8") != catalog_text:
            CATALOG.write_text(catalog_text, encoding="utf-8")
        for entry in entries:
            stamp_images(entry, cache)
        history["updates"].insert(0, {"date": catalog["generated_at"], "entries": entries})
        record_product_updates(entries, catalog["generated_at"])
    if entries or not original or dirty:
        REPORT.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    shards.publish(catalog=manual_products.merge(catalog, manual), history=history)
    print(f"Published update report: {len(entries)} products")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="HEAD", help="Committed version to compare with (default: HEAD)")
    BASE_REF = parser.parse_args().base
    publish()
