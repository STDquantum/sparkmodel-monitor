from html import unescape as html_unescape
from urllib.parse import quote, urljoin
#!/usr/bin/env python3
import json
import os
import hashlib
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import monitor
import manual_products
from image_names import image_prefix
from paths import DOCS, CATALOG_FILE


class DetailParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.div_depth = 0
        self.capture = None
        self.text = []
        self.description_depth = None
        self.properties_depth = None
        self.property_key = None
        self.properties = {}
        self.fields = {}
        self.images = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = attributes.get("class", "")
        if tag == "div":
            self.div_depth += 1
            if "product-detail-description-text" in classes:
                self.description_depth = self.div_depth
                self.capture = "description"
                self.text = []
            if "product-detail-properties" in classes.split():
                self.properties_depth = self.div_depth
        if tag == "meta" and attributes.get("itemprop") in {
            "price", "priceCurrency", "gtin13", "weight", "length", "url"
        }:
            self.fields[attributes["itemprop"]] = attributes.get("content", "")
        elif tag == "link" and attributes.get("itemprop") == "availability":
            self.fields["availability"] = attributes.get("href", "").rsplit("/", 1)[-1]
        elif tag == "h1" and "product-detail-name" in classes:
            self.capture = "name"
            self.text = []
        elif tag == "img" and "gallery-slider-image" in classes:
            url = attributes.get("data-full-image") or attributes.get("src")
            if url and url not in self.images:
                self.images.append(url)
        elif self.properties_depth is not None and tag in {"th", "td"}:
            self.capture = tag
            self.text = []
        elif tag == "br" and self.capture:
            self.text.append(" ")

    def handle_data(self, data):
        if self.capture:
            self.text.append(data)

    def handle_endtag(self, tag):
        if (tag == "h1" and self.capture == "name") or (tag in {"th", "td"} and self.capture == tag):
            value = " ".join("".join(self.text).split())
            if tag == "h1":
                self.fields["name"] = value
            elif tag == "th":
                self.property_key = value
            elif self.property_key:
                self.properties[self.property_key] = value
                self.property_key = None
            self.capture = None
        if tag == "div":
            if self.description_depth == self.div_depth:
                self.fields["description"] = " ".join("".join(self.text).split())
                self.description_depth = None
                self.capture = None
            if self.properties_depth == self.div_depth:
                self.properties_depth = None
            self.div_depth -= 1


class LooksmartDetailParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.div_depth = 0
        self.capture = None
        self.capture_depth = None
        self.gallery_depth = None
        self.gallery_link = False
        self.text = []
        self.fields = {}
        self.images = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = attributes.get("class", "").split()
        if tag == "div":
            self.div_depth += 1
            if "woocommerce-product-gallery__wrapper" in classes:
                self.gallery_depth = self.div_depth
            if "woocommerce-product-details__short-description" in classes:
                self.capture = "description"
                self.capture_depth = self.div_depth
                self.text = []
        if tag == "h1" and ("product_title" in classes or "entry-title" in classes):
            self.capture = "name"
            self.text = []
        elif tag == "span" and "sku" in classes:
            self.capture = "sku"
            self.text = []
        elif tag == "a" and self.gallery_depth is not None:
            href = attributes.get("href", "")
            self.gallery_link = "/wp-content/uploads/" in href
            if self.gallery_link and href not in self.images:
                self.images.append(href)
        elif tag == "img" and self.gallery_depth is not None and not self.gallery_link:
            url = attributes.get("data-large_image") or attributes.get("data-src") or attributes.get("src")
            if url and url not in self.images:
                self.images.append(url)
        elif tag == "br" and self.capture:
            self.text.append(" ")

    def handle_data(self, data):
        if self.capture:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == "a":
            self.gallery_link = False
        if tag == "h1" and self.capture == "name":
            self.fields["name"] = " ".join("".join(self.text).split())
            self.capture = None
        elif tag == "span" and self.capture == "sku":
            self.fields["sku"] = " ".join("".join(self.text).split())
            self.capture = None
        if tag == "div":
            if self.capture == "description" and self.div_depth == self.capture_depth:
                description = " ".join("".join(self.text).split())
                self.fields["description"] = description
                code = re.search(r"Product\s+Code\s*:\s*([\w-]+)", description, re.I)
                color = re.search(r"Color\s*:\s*(.+?)(?=\s+A(?:vailability|valiability)\s*:|$)", description, re.I)
                availability = re.search(r"A(?:vailability|valiability)\s*:\s*(.+?)(?=\s+CHECK OTHER|$)", description, re.I)
                if code:
                    self.fields["sku"] = code.group(1)
                if color:
                    self.fields["color"] = color.group(1).strip()
                if availability:
                    self.fields["availability"] = availability.group(1).strip()
                self.capture = None
                self.capture_depth = None
            if self.gallery_depth == self.div_depth:
                self.gallery_depth = None
            self.div_depth -= 1


def parse_looksmart_detail(html):
    parser = LooksmartDetailParser()
    parser.feed(html)
    return parser.fields, parser.images


class MinichampsDetailParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.fields = {}
        self.properties = {}
        self.images = []
        self.capture = None
        self.text = []
        self.key = None

    def add_gallery_image(self, url):
        if not url:
            return
        image_path = urlsplit(url).path.lower()
        if "/media/" not in image_path:
            return
        filename = Path(image_path).name.lower()
        if any(marker in filename for marker in (
            "coming_soon", "coming-soon", "sold_out", "sold-out", "soldout",
            "ausverkauft", "out_of_stock", "out-of-stock", "dummy",
        )):
            return
        if url not in self.images:
            self.images.append(url)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = a.get("class", "").split()
        if tag == "meta":
            prop = a.get("property", "")
            if prop == "og:title": self.fields["name"] = a.get("content", "")
            if a.get("itemprop") == "price" or prop == "product:price:amount": self.fields["price"] = a.get("content", "")
            if a.get("itemprop") == "priceCurrency" or prop == "product:price:currency": self.fields["currency"] = a.get("content", "")
        if tag in {"th", "td"} and (
            "properties-label" in classes
            or "properties-value" in classes
        ):
            self.capture = "label" if tag == "th" else "value"; self.text = []
        elif tag == "img" and {
            "gallery-slider-image",
            "gallery-slider-thumbnails-image",
        }.intersection(classes):
            url = (
                a.get("data-full-image")
                or a.get("data-src")
                or a.get("src", "")
            )
            self.add_gallery_image(url)

    def handle_data(self, data):
        if self.capture: self.text.append(data)

    def handle_endtag(self, tag):
        if not self.capture: return
        if (tag == "th" and self.capture == "label") or (tag == "td" and self.capture == "value"):
            value = " ".join("".join(self.text).split())
            if self.capture == "label":
                normalized_key = value.rstrip(":").strip().casefold()
                self.key = "Scale" if normalized_key in {"scale", "maßstab", "masstab"} else value.rstrip(":").strip()
            elif self.key:
                if self.key.casefold() == "manufacturer":
                    value = re.split(r"\s*\[Details according to GPSR\b.*", value, maxsplit=1, flags=re.I)[0].strip()
                self.properties[self.key] = value; self.key = None
            self.capture = None


def parse_minichamps_detail(html):
    parser = MinichampsDetailParser(); parser.feed(html)
    if parser.fields.get("name"):
        parser.fields["name"] = monitor.clean_minichamps_text(parser.fields["name"])
        product_number = re.search(r"\s*[|｜]\s*([\w-]+)\s*$", parser.fields["name"])
        if product_number:
            parser.properties.setdefault("Product number", product_number.group(1))
            parser.fields["name"] = parser.fields["name"][:product_number.start()].strip()
    return parser.fields, parser.properties, parser.images


def parse_detail(html):
    parser = DetailParser()
    parser.feed(html)
    return parser.fields, parser.properties, parser.images


def parse_spark_shop_detail(html):
    """Sparkmodelshop's Shopware gallery and property table (not Spark API)."""
    fields, properties, images = parse_detail(html)
    if not properties.get("Product number"):
        raise RuntimeError("Sparkmodelshop detail is missing its product number")
    return fields, properties, images


def download_image(url, product_id, index, *, fetch=None):
    path = urlsplit(url).path
    suffix = Path(path).suffix or ".webp"
    if suffix.lower() == ".aspx" and re.search(r"\.(jpe?g|png|webp)\.aspx$", path, re.I):
        suffix = "." + re.search(r"\.(jpe?g|png|webp)\.aspx$", path, re.I).group(1).lower()
    relative = Path("images") / f"{product_id}-{index}{suffix}"
    destination = DOCS / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            if fetch is not None:
                data = fetch(url)
            else:
                with urlopen(Request(url, headers={"User-Agent": monitor.USER_AGENT}), timeout=90) as response:
                    data = response.read()
            destination.write_bytes(data)
            break
        except (HTTPError, URLError, TimeoutError, IncompleteRead):
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    return relative.as_posix(), hashlib.sha256(data).digest()


def download_unique_images(urls, product_id, *, workers=1, fetch=None):
    """Download a product's images and discard byte-identical duplicates."""
    if not urls:
        return []
    local_images = []
    seen_hashes = set()
    indexed = list(enumerate(dict.fromkeys(urls), start=1))
    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            downloaded = list(executor.map(lambda pair: download_image(pair[1], product_id, pair[0], fetch=fetch), indexed))
    else:
        downloaded = [download_image(url, product_id, index, fetch=fetch) for index, url in indexed]
    for relative, image_hash in downloaded:
        image_path = DOCS / relative
        if image_hash in seen_hashes:
            image_path.unlink()
            continue
        seen_hashes.add(image_hash)
        local_images.append(relative)
    return local_images


def load_catalog():
    if not CATALOG_FILE.exists():
        return []
    with CATALOG_FILE.open(encoding="utf-8") as file:
        return json.load(file).get("products", [])


def load_snapshot():
    with monitor.STATE_FILE.open(encoding="utf-8") as file:
        state = json.load(file)
    if state.get("sources") != list(monitor.SOURCE_URLS):
        raise RuntimeError("State sources do not match the current monitor configuration")
    return state


def remove_unused_images(products, candidates):
    used = {image for product in products for image in product.get("images", ())}
    for image in candidates - used:
        if Path(image).parent == Path("images"):
            (DOCS / image).unlink(missing_ok=True)


def refresh_ids(items, products, changes):
    changed = set(changes.get("added", ())) | set(changes.get("changed", ()))
    missing_search_images = {
        product_id
        for product_id, listing in items.items()
        if listing.get("source") == "sparkmodel"
        and listing.get("image_url")
        and product_id in products
        and not products[product_id].get("images")
    }
    candidates = (changed | (set(items) - set(products)) | missing_search_images) & set(items)
    return sorted(
        pid for pid in candidates
        if (items[pid].get("source") != "carmodel" or monitor.carmodel.enabled())
        and (items[pid].get("source") != "bbr" or pid in changed)
    )


def year_from_title(name):
    match = re.search(r"\b20\d{2}\b", name or "")
    return match.group(0) if match else ""


def fetch_bbr_images(listing):
    html = monitor.request(listing['url'], source_request=True, referer=monitor.BBR_BASE)
    images = re.findall(r'<a\s+href="([^"]*\[SlideShowBig\][^"]+)"', html, re.I)
    images = list(dict.fromkeys(quote(urljoin(monitor.BBR_BASE, html_unescape(x)), safe=':/%?=&[]') for x in images if '/prodotti/' in x.lower()))
    if not images and listing.get('image_url'):
        images = [listing['image_url']]
    gallery = {}
    for url in images:
        with urlopen(Request(url, headers={"User-Agent": monitor.USER_AGENT, "Referer": listing["url"]}), timeout=20) as response:
            data = response.read()
            content_type = response.headers.get_content_type()
        if not data or not (content_type.startswith("image/") or content_type == "application/octet-stream"):
            raise ValueError(f"Invalid BBR image response: {url}")
        gallery[url] = data
    return gallery


def bbr_product_fields(product_id, listing):
    props = {'Year':listing.get('year', '2026'), 'Product number':listing['product_number'], 'Scale':listing.get('scale',''), 'Model':listing.get('model','')}
    return dict(id=product_id, name=listing['name'], url=listing['url'],
                properties={k:v for k,v in props.items() if v}, description='', brand='BBR', price='', currency='EUR', gtin='', weight='', length='', availability=listing.get('availability',''))


def build_bbr_product(product_id, listing):
    gallery = fetch_bbr_images(listing)
    images = download_unique_images(gallery, image_prefix("bbr", listing["product_number"]), fetch=gallery.__getitem__)
    return bbr_product_fields(product_id, listing) | {"images": images}





def ferrari_image_id(listing, source):
    sku = listing["product_number"].strip().upper()
    if not re.fullmatch(r"[A-Z0-9_-]+", sku):
        raise ValueError(f"Invalid Ferrari product code: {sku}")
    return image_prefix(source, sku)


def build_product(product_id, listing, detail=None):
    source = listing.get("source", "sparkmodel")
    if source == "bbr":
        return build_bbr_product(product_id, listing)
    if source == "carmodel":
        return monitor.carmodel.build_product(product_id, listing)
    if source == "minichamps":
        fields, scraped_properties, images = detail or parse_minichamps_detail(monitor.minichamps_request(listing["url"]))
        name = fields.get("name") or listing["name"]
        if not images and listing.get("image_url"):
            images = [listing["image_url"]]
        model_match = re.search(r"\b(?:W17|VF-26|AMR26|VCARB\s*03|MAC-26|A526|R26|RB22|FW48|MCL40|SF-26)\b", name, re.I)
        properties = {"Year": listing.get("year", "2026"), "Product number": listing.get("product_number", ""), "Scale": listing.get("scale", ""), **scraped_properties}
        brand = "BBR" if properties["Product number"].upper().startswith("BBR") else "Minichamps"
        local_images = download_unique_images(images, image_prefix(brand, properties["Product number"]))
        if title_year := year_from_title(name):
            properties["Year"] = title_year
        if "Scale" in properties:
            properties["Scale"] = properties["Scale"].replace(":", "/")
        if model_match:
            properties["Model"] = model_match.group(0)
        return {
            "id": product_id, "name": name, "url": listing["url"],
            "images": local_images, "properties": {key: value for key, value in properties.items() if value},
            "description": "", "brand": brand, "price": fields.get("price", ""), "currency": fields.get("currency", "EUR"), "gtin": "",
            "weight": "", "length": "", "availability": {"vorbestellbar": "Pre-order", "preorder": "Pre-order", "auf lager": "Available", "sofort lieferbar": "Available", "in stock": "Available", "sold out": "Sold out", "ausverkauft": "Sold out"}.get((scraped_properties.get("Availability") or listing.get("availability", "")).strip().lower(), scraped_properties.get("Availability") or listing.get("availability", "")),
        }
    if source == "sparkmodel":
        source_id = listing.get("source_id") or product_id.removeprefix("spark-2026-").removeprefix("spark-2025-")
        if detail is None:
            detail = json.loads(monitor.request(f"{monitor.SPARK_API_URL}/{source_id}"))
        image_payload = json.loads(monitor.request(f"{monitor.SPARK_API_URL}/{source_id}/images?sort=position"))
        images = [
            f"https://minimax.fra1.cdn.digitaloceanspaces.com/published/{filename}-desktop-2x.webp"
            for filename in image_payload.get("data", []) if filename
        ]
        if not images and listing.get("image_url"):
            images = [listing["image_url"]]
        local_images = download_unique_images(images, image_prefix("spark", detail.get("code") or listing["product_number"]))
        name = monitor.clean_product_name(detail.get("name") or listing["name"])
        properties = {
            "Manufacturer": detail.get("manufacturer_name") or listing.get("manufacturer", ""),
            "Material": detail.get("material_name", ""),
            "Model": detail.get("model_fullname") or detail.get("model_name", ""),
            "Scale": (detail.get("scale", {}).get("name") or listing.get("scale", "")).replace(":", "/"),
            "Year": year_from_title(name) or str(detail.get("year") or listing.get("year", "")),
            "Product number": detail.get("code") or listing.get("product_number", ""),
            "Driver": detail.get("ranking_driver_names", ""),
            "Grand Prix": detail.get("ranking_competition_name", ""),
            "Result": detail.get("ranking_rank_name", ""),
        }
        return {
            "id": product_id,
            "name": name,
            "url": listing["url"],
            "images": local_images,
            "properties": {key: value for key, value in properties.items() if value},
            "description": "",
            "brand": "Spark",
            "price": "",
            "currency": "",
            "gtin": "",
            "weight": "",
            "length": "",
            "availability": listing.get("availability", ""),
        }
    if source == "looksmart":
        fields, images = parse_looksmart_detail(monitor.request(listing["url"]))
        if not images and listing.get("image_url"):
            images = [listing["image_url"]]
        if fields.get("sku") and fields["sku"].strip().upper() != listing["product_number"]:
            raise ValueError("Looksmart product number mismatch")
        local_images = download_unique_images(images, ferrari_image_id(listing, "looksmart"))
        name = fields.get("name") or listing["name"]
        scale_match = re.search(r"\b1[:/]\s*(5|8|12|18|43|64)\b", name, re.I)
        scale = listing.get("scale") or (f"1/{scale_match.group(1)}" if scale_match else "")
        year = year_from_title(name) or listing.get("year") or "2025"
        properties = {
            "Manufacturer": "Ferrari",
            "Model": "SF-26" if year == "2026" else "SF-25",
            "Scale": scale,
            "Year": year,
            "Product number": fields.get("sku") or listing.get("product_number", ""),
            "Color": fields.get("color", ""),
        }
        product = {
            "id": product_id,
            "name": name,
            "url": listing["url"],
            "images": local_images,
            "properties": {key: value for key, value in properties.items() if value},
            "description": fields.get("description", ""),
            "brand": "Looksmart",
            "price": "",
            "currency": "",
            "gtin": "",
            "weight": "",
            "length": "",
            "availability": fields.get("availability") or listing.get("availability", ""),
        }
        return product
    if source == "sparkmodelshop":
        fields, properties, images = parse_spark_shop_detail(monitor.request(
            listing["url"], source_request=True, referer=monitor.SPARK_SHOP_BASE_URL,
        ))
        if properties["Product number"].strip().upper() != listing["product_number"].strip().upper():
            raise RuntimeError("Sparkmodelshop listing/detail product number mismatch")
        properties = {"Year": listing.get("year", "2025"), "Scale": listing.get("scale", ""), **properties}
        model = re.search(r"\b(?:RB21|VCARB\s*02|SF-2[56])\b", fields.get("name") or listing["name"], re.I)
        if model:
            properties.setdefault("Model", model.group(0))
    else:
        fields, properties, images = parse_detail(monitor.request(listing["url"]))
    if not images and listing.get("image_url"):
        images = [listing["image_url"]]
    image_id = image_prefix("spark", properties.get("Product number") or listing["product_number"])
    if source == "sparkmodelshop" and listing.get("manufacturer", "").lower() == "looksmart":
        image_id = ferrari_image_id(listing, "shop-ferrari")
    local_images = download_unique_images(images, image_id)
    name = fields.get("name") or listing["name"]
    if title_year := year_from_title(name):
        properties["Year"] = title_year
    return {
        "id": product_id,
        "name": name,
        "url": listing["url"],
        "images": local_images,
        "properties": properties,
        "description": fields.get("description", ""),
        "brand": properties.get("Manufacturer", listing.get("manufacturer", "Spark")),
        "price": fields.get("price", ""),
        "currency": fields.get("priceCurrency", "EUR"),
        "gtin": fields.get("gtin13", ""),
        "weight": fields.get("weight", ""),
        "length": fields.get("length", ""),
        "availability": listing.get("availability", fields.get("availability", "")),
    }


def refresh_product(pid, listing, detail, previous):
    product = build_product(pid, listing, detail)
    ls = listing.get("looksmart")
    if not ls:
        return product

    cover = ls.get("image_url", "")
    cached = previous.get("looksmart", {})
    if cached.get("image_url") == cover and cached.get("url") == ls["url"]:
        extra = cached["images"]
    else:
        fields, urls = parse_looksmart_detail(monitor.request(ls["url"]))
        if fields.get("sku", "").strip().upper() != listing["product_number"]:
            raise ValueError("Looksmart product number mismatch")
        if not urls:
            raise ValueError("Looksmart gallery missing")
        # Stage the complete gallery before replacing any previously published file.
        image_id = ferrari_image_id(listing, "looksmart")
        staged = download_unique_images(urls, image_id + "-pending") if len(urls) > 1 else []
        extra = []
        for path in staged:
            if len(staged) < 2:
                (DOCS / path).unlink()
                continue
            final = path.replace("-pending-", "-")
            (DOCS / path).replace(DOCS / final)
            extra.append(final)

    def digest(path):
        return hashlib.sha256((DOCS / path).read_bytes()).digest()

    primary = {digest(path) for path in product["images"]}
    keep = [path for path in extra if digest(path) not in primary]
    for path in set(extra) - set(keep):
        (DOCS / path).unlink(missing_ok=True)
    product["looksmart"] = {"url": ls["url"], "image_url": cover, "images": keep}
    product["images"].extend(keep)
    return product


def build_catalog(source=None, *, publish=True, prefetched=None):
    prefetched = prefetched or {}
    DOCS.mkdir(exist_ok=True)
    state = load_snapshot()
    items = state["items"]
    products = {product["id"]: product for product in load_catalog()}
    old_images = {image for product in products.values() for image in product.get("images", [])}
    removed = set(state.get("changes", {}).get("removed", ())) | (set(products) - set(items))
    for product_id in removed:
        if product_id.startswith("bbr-"):
            continue
        products.pop(product_id, None)
    product_ids = refresh_ids(items, products, state.get("changes", {}))
    if source is not None:
        product_ids = [pid for pid in product_ids if items[pid].get('source') == source]
    failed = False
    with ThreadPoolExecutor(max_workers=int(os.getenv("CATALOG_WORKERS", "6"))) as executor:
        futures = {executor.submit(refresh_product, product_id, items[product_id], prefetched.get(product_id), products.get(product_id, {})): product_id for product_id in product_ids}
        for number, future in enumerate(as_completed(futures), start=1):
            product_id = futures[future]
            try:
                product = future.result()
            except Exception as error:
                failed = True
                if source == 'carmodel' and isinstance(error, monitor.carmodel.SourceUnavailable):
                    raise
                if items[product_id].get("source") == "bbr" and product_id in products:
                    products[product_id].update(bbr_product_fields(product_id, items[product_id]))
                    print(f"[{number}/{len(product_ids)}] {product_id} gallery refresh failed; keeping previous images: {error}", flush=True)
                    continue
                print(f"[{number}/{len(product_ids)}] {product_id} failed; keeping previous catalog entry: {error}", flush=True)
                continue
            products[product_id] = product
            print(f"[{number}/{len(product_ids)}] {products[product_id]['name']} ({len(products[product_id]['images'])} image(s))", flush=True)

    catalog = {"generated_at": datetime.now(timezone.utc).isoformat(), "products": [products[key] for key in sorted(products)]}
    CATALOG_FILE.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # A failed download may leave files that never appeared in the old catalogue.
    if failed and (DOCS / "images").is_dir():
        old_images.update("images/" + f.name for f in (DOCS / "images").iterdir() if f.is_file())
    remove_unused_images(catalog["products"], old_images)
    manual = manual_products.sync_hashes(catalog)
    if publish:
        import shards
        shards.publish(catalog=manual_products.merge(catalog, manual))
    print(f"Updated {len(products)} products in {DOCS}")
    return catalog, manual


if __name__ == "__main__":
    build_catalog()
