import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import webbrowser
from collections import defaultdict
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit, unquote

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
CACHE = HERE / 'index-cache.json'
HISTORY_PORT = 411
sys.path.insert(0, str(ROOT / 'scripts'))
from image_diff import match_image_hashes

def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, stderr=subprocess.PIPE)

def valid_image_path(path):
    return (isinstance(path, str) and re.fullmatch(r'(?:images|manual-images)/[^\\:\x00]+', path)
            and '..' not in path.split('/'))


def image_blob_ids(event):
    paths = sorted({path for product in event['products'] for path in product.get('images', [])
                    if valid_image_path(path)})
    if not paths:
        return {}
    if event['commit'] == 'WORKTREE':
        docs = (ROOT / 'docs').resolve()
        hashes = {}
        for path in paths:
            target = (docs / path).resolve()
            if target.is_relative_to(docs) and target.is_file():
                try:
                    hashes[path] = git('hash-object', '--no-filters', '--', str(target)).strip()
                except subprocess.CalledProcessError:
                    continue
        return hashes

    try:
        listing = git('ls-tree', '-z', event['commit'], '--', *(f':(literal)docs/{path}' for path in paths))
    except subprocess.CalledProcessError:
        return {}
    hashes = {}
    for record in listing.split(b'\0'):
        if record:
            metadata, path = record.split(b'\t', 1)
            _, kind, blob = metadata.split()
            if kind == b'blob':
                hashes[path.decode('utf-8').removeprefix('docs/')] = blob
    return hashes


def history_with_image_changes(events, lookup=image_blob_ids):
    previous_products, previous_hashes = [], {}
    for event in events:
        products = event['products']
        hashes = lookup(event)
        changes = []
        pairs = products if products else previous_products
        for index, product in enumerate(pairs):
            if not previous_products:
                break
            previous = next((p for p in previous_products if p.get('id') == product.get('id')),
                            previous_products[index] if index < len(previous_products) else {})
            old_paths = previous.get('images', [])
            new_paths = product.get('images', []) if products else []
            old_hashes = [previous_hashes.get(path) for path in old_paths]
            new_hashes = [hashes.get(path) for path in new_paths]
            _, removed, new = match_image_hashes(old_hashes, new_hashes)
            new = [i for i in new if new_hashes[i]]
            replaced = min(len(removed), len(new))
            changes.append({'replaced': new[:replaced], 'added': new[replaced:],
                            'replacement_sources': {after: old_paths[before]
                                                    for before, after in zip(removed[:replaced], new[:replaced])},
                            'removed': [old_paths[i] for i in removed[replaced:]]})
        yield {**event, 'image_changes': changes}
        previous_products, previous_hashes = products, hashes

def latest_type(events):
    if not events[-1]['products']:
        return 'removed'
    return 'changed' if len(events) > 1 and events[-2]['products'] else 'added'


def index_image_updates(histories):
    pairs = {k: events[-2:] for k, events in histories.items() if latest_type(events) == 'changed'
             and ('image_updated' not in events[-1] or events[-1]['commit'] == 'WORKTREE')}
    if not pairs:
        return False
    # Resolve all committed images in one Git process, including same-path replacements.
    refs = sorted({(event['commit'], path) for pair in pairs.values() for event in pair
                   if event['commit'] != 'WORKTREE' for product in event['products']
                   for path in product.get('images', []) if valid_image_path(path)
                   and '\n' not in path and '\r' not in path})
    requests = ''.join(f'{commit}:docs/{path}\n' for commit, path in refs)
    rows = subprocess.check_output(['git', 'cat-file', '--batch-check'], cwd=ROOT,
                                   input=requests.encode('utf-8')).splitlines()
    hashes = defaultdict(dict)
    for (commit, path), row in zip(refs, rows):
        parts = row.split()
        if len(parts) == 3 and parts[1] == b'blob':
            hashes[commit][path] = parts[0]

    def lookup(event):
        return image_blob_ids(event) if event['commit'] == 'WORKTREE' else hashes[event['commit']]

    for pair in pairs.values():
        _, last = history_with_image_changes(pair, lookup)
        pair[-1]['image_updated'] = any(c['replaced'] or c['added'] or c['removed']
                                        for c in last['image_changes'])
    return True


def number(p):
    return str((p.get('properties') or {}).get('Product number') or '').strip()

def key(p):
    # Case and incidental surrounding whitespace do not distinguish a product number.
    n = number(p)
    return n.upper() if n else ''

def group(products):
    result = defaultdict(list)
    for p in products:
        k = key(p)
        # Never silently merge products without a product number.
        if not k:
            k = '无货号:' + str(p.get('id') or hashlib.sha256(json.dumps(p, sort_keys=True, ensure_ascii=False).encode()).hexdigest())
        result[k].append(p)
    return dict(result)

def shard_json(raw, path):
    marker = 'window.DATA_SHARDS[' + json.dumps(path, ensure_ascii=False, separators=(',', ':')) + ']='
    text = raw.decode('utf-8')
    if marker not in text:
        raise ValueError('Invalid data shard: ' + path)
    return json.loads(text.split(marker, 1)[1].strip().removesuffix(';'))


def catalog_snapshot(revision=None):
    def read(path):
        if revision:
            return git('show', revision + ':' + path)
        return (ROOT / path).read_bytes()

    try:
        toc = shard_json(read('docs/toc.js'), 'toc.js')
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError):
        toc = {}
    if toc.get('version') == 4 and isinstance(toc.get('catalog'), list):
        products = []
        for entry in toc['catalog']:
            path = entry['data']
            if not re.fullmatch(r'data/catalog/[A-Za-z0-9_-]+\.js', path):
                raise ValueError('Invalid catalog shard path: ' + path)
            products.extend(shard_json(read('docs/' + path), path)['items'].values())
        return products
    return json.loads(read('docs/catalog.json'))['products']


def build(head):
    current = catalog_snapshot()
    stamp = hashlib.sha256(json.dumps(current, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()
    cached = {}
    if CACHE.exists():
        try:
            cached = json.loads(CACHE.read_text(encoding='utf-8'))
            if cached.get('format') == 6 and cached.get('head') == head and cached.get('stamp') == stamp:
                if index_image_updates(cached['histories']):
                    save_cache(cached)
                return cached
        except (ValueError, OSError):
            pass
    print('正在读取 Git 历史，首次运行可能需要一些时间……', flush=True)
    lines = git('log', '--first-parent', '--reverse', '--format=%H%x09%cI', head, '--', 'docs/catalog.json', 'docs/toc.js', 'docs/data/catalog', 'docs/images', 'docs/manual-images').decode().splitlines()
    histories = defaultdict(list)
    previous = {}
    prior_commit = None
    # Only extend an exact first-parent prefix. Discard transient worktree events.
    prefix = cached.get('commits', []) if cached.get('format') == 6 else []
    start = 0
    if prefix and lines[:len(prefix)] == prefix:
        start = len(prefix)
        prior_commit = cached.get('last_snapshot', prefix[-1].split('\t')[0])
        if prior_commit:
            previous = group(catalog_snapshot(prior_commit))
        for k, events in cached['histories'].items():
            committed = [event for event in events if event['commit'] != 'WORKTREE']
            if committed:
                histories[k] = committed
    for i, line in enumerate(lines[start:], start):
        commit, date = line.split('\t', 1)
        try:
            now = group(catalog_snapshot(commit))
        except (subprocess.CalledProcessError, ValueError, AttributeError) as e:
            print('跳过无法读取的快照', commit[:8], e, flush=True)
            continue
        changed = set()
        if prior_commit:
            changed = set(git('diff', '--name-only', '-z', prior_commit, commit, '--', 'docs').decode('utf-8').split('\0'))
        for k in previous.keys() | now.keys():
            old, new = previous.get(k), now.get(k)
            image_changed = bool(new and any('docs/' + path in changed for p in new for path in p.get('images', []) if isinstance(path, str)))
            if old != new or image_changed:
                histories[k].append({'commit': commit, 'date': date, 'products': new or [], 'reason': '出现' if old is None else '移除' if new is None else '更新'})
        previous, prior_commit = now, commit
        if (i + 1) % 25 == 0:
            print('已处理 %s / %s 个快照' % (i + 1, len(lines)), flush=True)
    # Include local unsaved catalog changes without modifying the repository.
    now = group(current)
    for k in previous.keys() | now.keys():
        old, new = previous.get(k), now.get(k)
        if old != new:
            histories[k].append({'commit': 'WORKTREE', 'date': '', 'products': new or [], 'reason': '本地变更' if new else '本地移除'})
    data = {'format': 6, 'commits': lines, 'last_snapshot': prior_commit, 'head': head, 'stamp': stamp, 'snapshots': len(lines), 'histories': histories}
    index_image_updates(histories)
    save_cache(data)
    return data


def save_cache(data):
    CACHE.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')

DATA = None
DATA_LOCK = threading.Lock()


def current_data():
    global DATA
    with DATA_LOCK:
        head = git('rev-parse', 'HEAD').decode().strip()
        if DATA is None or DATA['head'] != head:
            DATA = build(head)
        return DATA


class Handler(BaseHTTPRequestHandler):
    def send(self, data, mime='application/json; charset=utf-8', status=200):
        self.send_response(status); self.send_header('Content-Type', mime); self.send_header('Content-Length', str(len(data))); self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        u = urlsplit(self.path)
        if u.path == '/api/list':
            data = current_data()
            items = []
            for k, events in data['histories'].items():
                last = events[-1]; latest = next((e for e in reversed(events) if e['products']), last)
                p = latest['products'][0] if latest['products'] else {}
                properties = p.get('properties') or {}
                items.append({'key': k, 'id': p.get('id', ''), 'name': p.get('name', ''), 'url': p.get('url', ''), 'brand': p.get('brand', ''), 'year': properties.get('Year', ''), 'scale': properties.get('Scale', ''), 'product_number': k, 'type': latest_type(events), 'image_updated': last.get('image_updated', False), 'search_text': json.dumps([e['products'] for e in events], ensure_ascii=False), 'count': len(events), 'removed': not bool(last['products']), 'date': latest['date'], 'updated_at': last['date'], 'image': (p.get('images') or [''])[0], 'commit': latest['commit'], 'duplicates': len(latest['products'])})
            self.send(json.dumps({'items': items, 'snapshots': data['snapshots'], 'head': data['head']}, ensure_ascii=False).encode())
        elif u.path == '/api/history':
            k = parse_qs(u.query).get('key', [''])[0]
            events = list(history_with_image_changes(current_data()['histories'].get(k, [])))
            self.send(json.dumps(events, ensure_ascii=False).encode())
        elif u.path == '/image':
            q = parse_qs(u.query); rev = q.get('rev', [''])[0]; path = q.get('path', [''])[0]
            if not (rev == 'WORKTREE' or re.fullmatch(r'[0-9a-f]{40}', rev)) or not valid_image_path(path):
                return self.send(b'Invalid image', 'text/plain', 400)
            try:
                if rev == 'WORKTREE':
                    target = (ROOT / 'docs' / path).resolve()
                    if not target.is_relative_to((ROOT / 'docs').resolve()): raise ValueError('invalid path')
                    content = target.read_bytes()
                else: content = git('show', rev + ':docs/' + path)
                self.send(content, 'image/webp' if path.lower().endswith('.webp') else mimetypes.guess_type(path)[0] or 'application/octet-stream')
            except (OSError, ValueError, subprocess.CalledProcessError): self.send(b'Image unavailable', 'text/plain', 404)
        elif u.path == '/f1-teams.js':
            self.send((ROOT / 'docs' / 'f1-teams.js').read_bytes(), 'text/javascript; charset=utf-8')
        elif u.path == '/gallery-gestures.js':
            self.send((ROOT / 'docs' / 'gallery-gestures.js').read_bytes(), 'text/javascript; charset=utf-8')
        elif u.path == '/image-compare.js':
            self.send((HERE / 'image-compare.js').read_bytes(), 'text/javascript; charset=utf-8')
        elif u.path == '/favicon.ico':
            self.send((ROOT / 'docs' / 'favicon.ico').read_bytes(), 'image/x-icon')
        elif u.path == '/dummy.png':
            self.send((ROOT / 'docs' / 'dummy.png').read_bytes(), 'image/png')
        elif u.path in ('/', '/index.html'):
            self.send((HERE / 'index.html').read_bytes(), 'text/html; charset=utf-8')
        else: self.send(b'Not found', 'text/plain', 404)

@contextmanager
def batch_console_interrupt():
    if os.name != 'nt' or os.environ.get('SPARKMODEL_HISTORY_BATCH') != '1':
        yield
        return

    from _thread import interrupt_main
    import ctypes
    from ctypes import wintypes
    import msvcrt

    class KeyEvent(ctypes.Structure):
        _fields_ = [
            ('down', wintypes.BOOL), ('repeat', wintypes.WORD),
            ('virtual_key', wintypes.WORD), ('scan_code', wintypes.WORD),
            ('character', wintypes.WCHAR), ('controls', wintypes.DWORD),
        ]

    class InputRecord(ctypes.Structure):
        # Only keyboard records are inspected. The union is the size of KEY_EVENT_RECORD.
        _fields_ = [('kind', wintypes.WORD), ('key', KeyEvent)]

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.ReadConsoleInputW.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(InputRecord), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
    ]
    try:
        console_input = open('CONIN$', 'rb', buffering=0)
    except OSError:
        yield
        return
    console = msvcrt.get_osfhandle(console_input.fileno())
    original_mode = wintypes.DWORD()
    enable_processed_input = 0x0001
    if not kernel.GetConsoleMode(console, ctypes.byref(original_mode)) or not kernel.SetConsoleMode(
        console, original_mode.value & ~enable_processed_input
    ):
        console_input.close()
        yield
        return

    stopped = threading.Event()

    def listen():
        record = InputRecord()
        count = wintypes.DWORD()
        key_event = 0x0001
        while not stopped.is_set():
            result = kernel.WaitForSingleObject(console, 100)
            if result == 0x102:  # WAIT_TIMEOUT
                continue
            if result != 0 or not kernel.ReadConsoleInputW(console, ctypes.byref(record), 1, ctypes.byref(count)):
                return
            if record.kind == key_event and record.key.down and record.key.character == '\x03':
                interrupt_main()
                return

    # Keep Ctrl+C in the console input queue so it reaches Python without interrupting cmd.exe.
    listener = threading.Thread(target=listen, daemon=True)
    listener.start()
    try:
        yield
    finally:
        stopped.set()
        listener.join()
        kernel.SetConsoleMode(console, original_mode.value)
        console_input.close()


def main():
    current_data()
    try:
        server = ThreadingHTTPServer(('127.0.0.1', HISTORY_PORT), Handler)
    except OSError as error:
        raise SystemExit(f'无法启动商品历史服务（127.0.0.1:{HISTORY_PORT}）：{error}') from None
    url = f'http://127.0.0.1:{HISTORY_PORT}/'
    print('历史浏览器已启动：' + url + '\n按 Ctrl+C 停止。', flush=True)
    browser_timer = threading.Timer(0.5, webbrowser.open, args=(url,))
    browser_timer.daemon = True
    try:
        browser_timer.start()
        server.serve_forever()
    finally:
        browser_timer.cancel()
        server.server_close()

if __name__ == '__main__':
    try:
        with batch_console_interrupt():
            main()
    except KeyboardInterrupt:
        pass


