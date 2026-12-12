"""Publish JS-only data with stable shard membership and no duplicate indexes."""
import hashlib
import json
import re
from collections import defaultdict

from paths import DOCS, CATALOG_FILE, UPDATES_FILE
import manual_products

SHARD_BYTES = 512 * 1024
VERSION = 4


def compact(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':'))


def source(path, data):
    return ('window.DATA_SHARDS=window.DATA_SHARDS||{};window.DATA_SHARDS['
            + compact(path) + ']=' + compact(data).replace('</', '<\\/') + ';\n')


def read_script(path, text=None):
    if text is None:
        text = (DOCS / path).read_text(encoding='utf-8')
    marker = f'window.DATA_SHARDS[{compact(path)}]='
    if marker not in text:
        raise ValueError(f'Invalid shard: {path}')
    return json.loads(text.split(marker, 1)[1].strip().removesuffix(';'))


def write_script(path, data):
    payload = source(path, data)
    destination = DOCS / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists() or destination.read_text(encoding='utf-8') != payload:
        temporary = destination.with_suffix('.js.tmp')
        temporary.write_text(payload, encoding='utf-8', newline='\n')
        temporary.replace(destination)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()[:20]


def stable_groups(kind, records, previous, revisions, old_keys_by_path):
    """Keep old members; fill only the active tail; split only overflowing shards."""
    descriptors = previous.get(kind, [])
    next_id = previous.get('next_ids', {}).get(kind, 1)
    head = previous.get('heads', {}).get(kind)
    groups, known = [], set()

    def allocate():
        nonlocal next_id
        value = f'{next_id:06d}'
        next_id += 1
        return value

    def data_path(group_id):
        return f'data/{kind}/{group_id}.js'

    def fits(group_id, keys):
        payload = {'items': {key: records[key] for key in keys}}
        return len(source(data_path(group_id), payload).encode('utf-8')) <= SHARD_BYTES

    def prefix(group_id, keys):
        if fits(group_id, keys):
            return len(keys)
        low, high = 1, len(keys) - 1
        while low < high:
            middle = (low + high + 1) // 2
            if fits(group_id, keys[:middle]):
                low = middle
            else:
                high = middle - 1
        return low  # A single oversized record stays intact.

    for descriptor in descriptors:
        group_id = descriptor['id']
        old_keys = old_keys_by_path[descriptor['data']] if kind == 'updates' else descriptor['keys']
        keys = [key for key in old_keys if key in records]
        known.update(keys)
        last_id = group_id
        while keys:
            count = prefix(last_id, keys)
            groups.append({'id': last_id, 'keys': keys[:count]})
            keys = keys[count:]
            if keys:
                last_id = allocate()
        if head == group_id:
            head = last_id if old_keys and any(key in records for key in old_keys) else None

    pending = [key for key in records if key not in known]
    while pending:
        tail = next((group for group in groups if group['id'] == head), None)
        if tail is None:
            head = allocate()
            tail = {'id': head, 'keys': []}
            groups.append(tail)
        combined = tail['keys'] + pending
        count = prefix(head, combined)
        added = count - len(tail['keys'])
        if added <= 0:
            head = None
            continue
        tail['keys'] = combined[:count]
        pending = pending[added:]
        if pending:
            head = None

    result = []
    for group in groups:
        path = data_path(group['id'])
        revisions[path] = write_script(path, {'items': {key: records[key] for key in group['keys']}})
        descriptor = {'id': group['id'], 'data': path}
        if kind == 'catalog':
            descriptor['keys'] = group['keys']
        else:
            spans = defaultdict(list)
            for key in group['keys']:
                record = records[key]
                ranges = spans[record['run']]
                if ranges and ranges[-1][1] + 1 == record['order']:
                    ranges[-1][1] = record['order']
                else:
                    ranges.append([record['order'], record['order']])
            descriptor['runs'] = dict(spans)
        result.append(descriptor)
    return result, head, next_id


def publish(catalog=None, history=None):
    toc_path = DOCS / 'toc.js'
    text = toc_path.read_text(encoding='utf-8') if toc_path.exists() else ''
    previous = read_script('toc.js', text) if '"toc.js"' in text else {}
    if previous.get('version') != VERSION:
        previous = {}
    if catalog is None:
        catalog = manual_products.merge(json.loads(CATALOG_FILE.read_text(encoding='utf-8')), manual_products.read_data())
    if history is None:
        history = json.loads(UPDATES_FILE.read_text(encoding='utf-8')) if UPDATES_FILE.exists() else {'updates': []}
    products = {str(product['id']): product for product in catalog['products']}
    brands = {key: value.get('brand', '') for key, value in products.items()}
    old_brands, old_keys_by_path = {}, {}
    for descriptor in previous.get('updates', []):
        items = read_script(descriptor['data'])['items']
        old_keys_by_path[descriptor['data']] = list(items)
        for key, record in items.items():
            old_brands[key] = record.get('brand', '')

    def brand_of(entry, key):
        number = str(entry.get('id', ''))
        prefix = number.split('-', 1)[0].lower()
        return entry.get('brand') or brands.get(number) or old_brands.get(key) or {
            'bbr': 'BBR', 'burago': 'Burago', 'minichamps': 'Minichamps', 'spark': 'Spark', 'looksmart': 'Looksmart',
        }.get(prefix, '')

    # Count duplicate dates oldest first: prepending never renumbers existing runs.
    date_counts, run_meta, entries = defaultdict(int), [], {}
    for run in reversed(history['updates']):
        date = run['date']
        occurrence = date_counts[date]
        date_counts[date] += 1
        run_key = hashlib.sha256(f'{date}/{occurrence}'.encode()).hexdigest()[:24]
        run_meta.append({**{key: value for key, value in run.items() if key != 'entries'}, '_key': run_key, 'entry_count': len(run.get('entries', []))})
        product_counts = defaultdict(int)
        for order, entry in enumerate(run.get('entries', [])):
            product_id = str(entry.get('id', ''))
            occurrence = product_counts[product_id]
            product_counts[product_id] += 1
            key = hashlib.sha256(f'{run_key}/{product_id}/{occurrence}'.encode()).hexdigest()[:24]
            entries[key] = {'run': run_key, 'order': order, 'entry': entry, 'brand': brand_of(entry, key)}

    revisions, heads, next_ids, manifests = {}, {}, {}, {}
    for kind, records in [('catalog', products), ('updates', entries)]:
        manifests[kind], heads[kind], next_ids[kind] = stable_groups(kind, records, previous, revisions, old_keys_by_path)

    def facets(rows, catalog_rows=False):
        years, brands_set, scales, availability = set(), set(), set(), set()
        for row in rows:
            entry = row if catalog_rows else row['entry']
            props = entry.get('properties', {})
            match = re.search(r'\b20\d{2}\b', entry.get('name', ''))
            year = props.get('Year') if catalog_rows else None
            if year or match: years.add(str(year or match.group()))
            brand = entry.get('brand', '') if catalog_rows else row['brand']
            if brand: brands_set.add(brand)
            scale = props.get('Scale', '') if catalog_rows else entry.get('scale', '')
            if scale: scales.add(scale)
            if entry.get('availability'): availability.add(entry['availability'])
        return {'years': sorted(years), 'brands': sorted(brands_set), 'scales': sorted(scales), 'availability': sorted(availability)}

    toc = {'version': VERSION, 'shard_bytes': SHARD_BYTES, 'generated_at': catalog.get('generated_at'),
           **manifests, 'heads': heads, 'next_ids': next_ids, 'revisions': revisions,
           'product_order': list(products), 'runs': list(reversed(run_meta)),
           'facets': {'catalog': facets(products.values(), True), 'updates': facets(entries.values())},
           'product_count': len(products), 'run_count': len(run_meta)}
    write_script('toc.js', toc)

    # Remove only generated names; canonical snapshots are outside the web directory.
    for kind in ('catalog', 'updates', 'indexes', 'catalog-index', 'updates-index'):
        for path in (DOCS / 'data' / kind).glob('*'):
            if re.fullmatch(r'(?:[0-9a-f]{20}|\d{6})\.(?:js|json)', path.name):
                if path.relative_to(DOCS).as_posix() not in revisions:
                    path.unlink()
    for kind in ('indexes', 'catalog-index', 'updates-index'):
        directory = DOCS / 'data' / kind
        if directory.exists() and not any(directory.iterdir()):
            directory.rmdir()
    (DOCS / 'toc.json').unlink(missing_ok=True)
    print(f'Published JS TOC: {len(products)} products, {len(run_meta)} update groups, {len(revisions)} files')


if __name__ == '__main__':
    publish()
