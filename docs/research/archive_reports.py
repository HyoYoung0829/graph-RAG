"""Archive the complete official railway report board into private Storage.

uv run --with requests --with truststore --with beautifulsoup4 python -u docs/research/archive_reports.py
Credentials are read from the ignored root .env. Resume state stays local.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs, quote

import requests
import truststore
from bs4 import BeautifulSoup

truststore.inject_into_ssl()
ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / 'data/processed/railway_archive.json'
BASE = 'https://araib.molit.go.kr'
LIST = BASE + '/USR/BORD0201/m_34513/LST.jsp'


def save(state):
    temp = STATE.with_suffix('.tmp')
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(STATE)


def request(method, url, **kwargs):
    for attempt in range(3):
        try:
            response = requests.request(method, url, timeout=180, **kwargs)
            if response.status_code >= 500 or response.status_code == 429:
                raise RuntimeError('temporary HTTP ' + str(response.status_code))
            return response
        except (requests.RequestException, RuntimeError):
            if attempt == 2:
                raise RuntimeError('request failed after three attempts') from None
            time.sleep(2 ** attempt)


def main():
    env = {}
    for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines():
        if line.strip() and not line.lstrip().startswith('#') and '=' in line:
            name, value = line.split('=', 1)
            env[name.strip()] = value.strip().strip('\"\'')
    storage = env['SUPABASE_URL'].rstrip('/') + '/storage/v1'
    headers = {'apikey': env['SUPABASE_SECRET_KEY']}
    if not env['SUPABASE_SECRET_KEY'].startswith('sb_secret_'):
        headers['Authorization'] = 'Bearer ' + env['SUPABASE_SECRET_KEY']
    bucket = env.get('SUPABASE_STORAGE_BUCKET', 'railway-reports')
    state = json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {'files': {}}
    state['started_at'] = datetime.now(timezone.utc).isoformat()
    boards = {}
    for page in range(1, 100):
        response = request('GET', LIST, params={'id': 'araib0306', 'item_num': 150, 'lcmspage': page})
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')
        match = re.search(r'총\s*([\d,]+)\s*개', soup.get_text(' ', strip=True))
        if not match:
            raise RuntimeError('Cannot verify board total')
        total = int(match[1].replace(',', ''))
        links = soup.select('#TB_TBS a[href]')
        previous = len(boards)
        for link in links:
            url = urljoin(LIST, link['href'])
            ident = parse_qs(urlparse(url).query).get('idx', [None])[0]
            if ident:
                boards[ident] = url
        print('list', page, 'unique', len(boards), 'expected', total, flush=True)
        if len(boards) == total:
            break
        if len(boards) == previous:
            raise RuntimeError('Pagination stopped before board total')
    if len(boards) != total:
        raise RuntimeError('Board coverage mismatch')
    state['board_total'] = total
    state['boards'] = boards
    save(state)
    local = ROOT / 'data/raw/archive'
    local.mkdir(parents=True, exist_ok=True)
    def collect(item):
        ident, url = item
        records = {}
        response = request('GET', url)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')
        attachments = {}
        for link in soup.select('a[href]'):
            if '/LCMS/DWN.jsp' in link['href']:
                download = urljoin(BASE, link['href'])
                attachments[download] = parse_qs(urlparse(download).query).get('fileName', [link.get_text(strip=True)])[0]
        if not attachments:
            raise RuntimeError('No download links found for board ' + ident)
        for download, name in attachments.items():
            key = ident + ':' + hashlib.sha256(download.encode()).hexdigest()[:16]
            record = state['files'].get(key, {'board_id': ident, 'source_url': url, 'download_url': download, 'filename': name})
            destination = local / ident / Path(name).name
            destination.parent.mkdir(parents=True, exist_ok=True)
            if not destination.exists() or not record.get('sha256') or hashlib.sha256(destination.read_bytes()).hexdigest() != record['sha256']:
                response = request('GET', download)
                response.raise_for_status()
                data = response.content
                if not data or b'<html' in data[:500].lower() or b'<!doctype html' in data[:500].lower():
                    raise RuntimeError('Invalid attachment response for board ' + ident)
                if name.lower().endswith('.pdf') and not data.startswith(b'%PDF-'):
                    raise RuntimeError('Invalid PDF for board ' + ident)
                temp = destination.with_suffix(destination.suffix + '.part')
                temp.write_bytes(data)
                temp.replace(destination)
                record['sha256'] = hashlib.sha256(data).hexdigest()
                record['bytes'] = len(data)
                record['downloaded_at'] = datetime.now(timezone.utc).isoformat()
            record['local_path'] = str(destination.relative_to(ROOT)).replace('\\', '/')
            record['object_path'] = 'reports/' + ident + '/' + record['sha256'] + Path(name).suffix.lower()
            records[key] = record
        return ident, attachments, records

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(collect, item) for item in boards.items()]
        for index, future in enumerate(as_completed(futures), 1):
            ident, attachments, records = future.result()
            state.setdefault('attachments_by_board', {})[ident] = list(attachments)
            state['files'].update(records)
            save(state)
            print('download', index, '/', total, ident, 'attachments', len(attachments), flush=True)
    state['download_complete'] = True
    state['total_bytes'] = sum(r['bytes'] for r in state['files'].values())
    save(state)
    print('DOWNLOAD COMPLETE', len(state['files']), 'files', state['total_bytes'], 'bytes', flush=True)
    response = request('GET', storage + '/bucket/' + quote(bucket), headers=headers)
    if response.status_code in (400, 404):
        response = request('POST', storage + '/bucket', headers=headers, json={'id': bucket, 'name': bucket, 'public': False})
    response.raise_for_status()
    response = request('GET', storage + '/bucket/' + quote(bucket), headers=headers)
    response.raise_for_status()
    if response.json().get('public'):
        raise RuntimeError('Expected private bucket')
    for index, record in enumerate(state['files'].values(), 1):
        object_url = storage + '/object/' + quote(bucket) + '/' + record['object_path']
        data = (ROOT / record['local_path']).read_bytes()
        if hashlib.sha256(data).hexdigest() != record['sha256']:
            raise RuntimeError('Local hash mismatch')
        if not record.get('uploaded'):
            response = request('POST', object_url, headers={**headers, 'Content-Type': 'application/pdf' if record['filename'].lower().endswith('.pdf') else 'application/octet-stream', 'x-upsert': 'false'}, data=data)
            if response.status_code not in (200, 201, 409) and 'Duplicate' not in response.text:
                raise RuntimeError('Upload failed HTTP ' + str(response.status_code) + ' board ' + record['board_id'])
        response = request('GET', object_url, headers=headers)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != record['sha256']:
            raise RuntimeError('Remote hash mismatch')
        record['uploaded'] = True
        record['verified_at'] = datetime.now(timezone.utc).isoformat()
        save(state)
        print('verified', index, '/', len(state['files']), record['board_id'], flush=True)
    state['complete'] = True
    save(state)
    response = request('POST', storage + '/object/' + quote(bucket) + '/manifests/railway_archive.json', headers={**headers, 'Content-Type': 'application/json', 'x-upsert': 'true'}, data=STATE.read_bytes())
    response.raise_for_status()
    print('ALL VERIFIED', flush=True)


if __name__ == '__main__':
    main()
