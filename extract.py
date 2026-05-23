import sqlite3
import snappy
import struct
import re
from datetime import datetime, timezone

DB_PATH = r"d:\sql\sensosi.sqlite"

def decode_sc_string_at(dec, pos):
    """Decode a structured clone string value at pos (8-byte word + string data)."""
    if pos + 8 > len(dec):
        return None
    word = dec[pos:pos + 8]
    tag = struct.unpack('<I', word[4:8])[0]
    data_val = struct.unpack('<I', word[0:4])[0]
    if tag != 0xFFFF0004:
        return None
    is_latin1 = bool(data_val & 0x80000000)
    str_len = data_val & 0x7FFFFFFF
    str_start = pos + 8
    if str_start + (str_len if is_latin1 else str_len * 2) > len(dec):
        return None
    try:
        if is_latin1:
            return dec[str_start:str_start + str_len].decode('latin1', errors='replace')
        else:
            return dec[str_start:str_start + str_len * 2].decode('utf-16-le', errors='replace')
    except Exception:
        return None

def find_url_fields(dec):
    """Find all 'url' property values in structured clone blob."""
    # 'url' as Latin1 key: 3 bytes + 5 padding = b'url\x00\x00\x00\x00\x00'
    key_bytes = b'url\x00\x00\x00\x00\x00'
    urls = []
    p = 0
    while True:
        pos = dec.find(key_bytes, p)
        if pos == -1:
            break
        val_pos = pos + 8
        url = decode_sc_string_at(dec, val_pos)
        if url and url.startswith(('http://', 'https://')) and 'moz-extension' not in url:
            urls.append(url)
        p = pos + 1
    return urls

def find_session_name(dec):
    """Find session name from structured clone."""
    key_bytes = b'name\x00\x00\x00\x00'
    p = dec.rfind(key_bytes)
    if p == -1:
        return ''
    val = decode_sc_string_at(dec, p + 8)
    return val.strip() if val else ''

def find_session_date(dec):
    """Find session date (ms timestamp as IEEE 754 double)."""
    key_bytes = b'date\x00\x00\x00\x00'
    p = dec.rfind(key_bytes)
    if p == -1:
        return 0, 'unknown date'
    val_pos = p + 8
    if val_pos + 8 > len(dec):
        return 0, 'unknown date'
    ts = struct.unpack('<d', dec[val_pos:val_pos + 8])[0]
    if 1e12 < ts < 2e12:
        dt = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
        return ts, dt
    return 0, 'unknown date'

import sys
print("Python:", sys.executable)
print("snappy location:", snappy.__file__)

# Verify snappy works on a test blob
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
cur.execute("SELECT hex(key), data FROM object_data WHERE object_store_id=1 ORDER BY key")
rows = cur.fetchall()
conn.close()

# Quick sanity check
_test_data = rows[0][1]
try:
    _test_dec = snappy.decompress(_test_data)
    print(f"Snappy OK: {len(_test_data)} -> {len(_test_dec)} bytes")
except Exception as e:
    print(f"ERROR: snappy.decompress failed: {e}")
    print("Install with: C:/Users/d/AppData/Local/Programs/Python/Python311/python.exe -m pip install python-snappy")
    sys.exit(1)

snappy_fail = 0
sessions = []
for key_hex, data in rows:
    try:
        dec = snappy.decompress(data)
    except Exception as e:
        snappy_fail += 1
        dec = data

    name = find_session_name(dec)
    ts, date_str = find_session_date(dec)
    urls = find_url_fields(dec)

    sessions.append({
        'name': name,
        'date': date_str,
        'ts': ts,
        'urls': urls,
    })

if snappy_fail:
    print(f"WARNING: {snappy_fail} blobs failed snappy decompression")

sessions.sort(key=lambda x: x['ts'])

lines = []
for i, s in enumerate(sessions, 1):
    label = s['name'] if s['name'] else s['date']
    lines.append('=' * 70)
    lines.append(f"Session {i}: {label}")
    lines.append(f"Date: {s['date']}  |  URLs: {len(s['urls'])}")
    lines.append('')
    for url in s['urls']:
        lines.append(f"  {url}")
    lines.append('')

lines.append('=' * 70)
lines.append(f"Total sessions: {len(sessions)}")
lines.append(f"Total URLs: {sum(len(s['urls']) for s in sessions)}")

out = '\n'.join(lines)
with open(r"d:\sql\sessions_export.txt", 'w', encoding='utf-8') as f:
    f.write(out)

# Print summary to console (ASCII only for encoding compat)
for s in sessions:
    label = s['name'] if s['name'] else s['date']
    print(f"[{s['date']}] {label.encode('ascii','replace').decode()}  ({len(s['urls'])} URLs)")

total = sum(len(s['urls']) for s in sessions)
print(f"\nTotal: {len(sessions)} sessions, {total} URLs")
print("Written to sessions_export.txt")
