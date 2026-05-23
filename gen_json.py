import sqlite3
import snappy
import struct
import json
import sys
import argparse
from datetime import datetime, timezone

DB_PATH = r"d:\sql\sensosi.sqlite"

# SpiderMonkey structured clone tags
SCTAG_HEADER       = 0xFFF10000
SCTAG_FLOAT_MAX    = 0xFFF00000
SCTAG_NULL         = 0xFFFF0000
SCTAG_UNDEFINED    = 0xFFFF0001
SCTAG_BOOLEAN      = 0xFFFF0002
SCTAG_INT32        = 0xFFFF0003
SCTAG_STRING       = 0xFFFF0004
SCTAG_DATE_OBJECT  = 0xFFFF0005
SCTAG_ARRAY_OBJECT = 0xFFFF0007
SCTAG_OBJECT_OBJECT= 0xFFFF0008
SCTAG_END_OF_KEYS  = 0xFFFF0013

class SCParser:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def peek_tag(self):
        if self.pos + 8 > len(self.data):
            return None
        return struct.unpack_from('<I', self.data, self.pos + 4)[0]

    def read_word(self):
        data_val = struct.unpack_from('<I', self.data, self.pos)[0]
        tag      = struct.unpack_from('<I', self.data, self.pos + 4)[0]
        self.pos += 8
        return tag, data_val

    def read_string_data(self, data_val):
        is_latin1 = bool(data_val & 0x80000000)
        str_len   = data_val & 0x7FFFFFFF
        raw_len   = str_len if is_latin1 else str_len * 2
        padded    = (raw_len + 7) & ~7
        raw = self.data[self.pos:self.pos + raw_len]
        self.pos += padded
        return raw.decode('latin1' if is_latin1 else 'utf-16-le', errors='replace')

    def read_value(self):
        if self.pos + 8 > len(self.data):
            return None
        tag, data_val = self.read_word()

        if tag < SCTAG_FLOAT_MAX:
            # IEEE 754 double stored directly as 64-bit LE
            self.pos -= 8
            val = struct.unpack_from('<d', self.data, self.pos)[0]
            self.pos += 8
            return val

        if   tag == SCTAG_NULL      : return None
        elif tag == SCTAG_UNDEFINED : return None
        elif tag == SCTAG_BOOLEAN   : return bool(data_val)
        elif tag == SCTAG_INT32:
            return data_val if data_val < 0x80000000 else data_val - 0x100000000
        elif tag == SCTAG_STRING:
            return self.read_string_data(data_val)
        elif tag == SCTAG_DATE_OBJECT:
            # date value is next 8 bytes as a double
            val = struct.unpack_from('<d', self.data, self.pos)[0]
            self.pos += 8
            return val
        elif tag == SCTAG_ARRAY_OBJECT:
            return self._read_array(data_val)
        elif tag == SCTAG_OBJECT_OBJECT:
            return self._read_object()
        elif tag == SCTAG_END_OF_KEYS:
            self.pos -= 8  # put back
            return None
        else:
            return None  # skip unknown

    def _read_object(self):
        obj = {}
        while self.pos + 8 <= len(self.data):
            if self.peek_tag() == SCTAG_END_OF_KEYS:
                self.pos += 8
                break
            key = self.read_value()
            val = self.read_value()
            if key is not None:
                obj_key = str(key) if isinstance(key, int) else key
                obj[obj_key] = val
        return obj

    def _read_array(self, length):
        arr = [None] * length
        while self.pos + 8 <= len(self.data):
            if self.peek_tag() == SCTAG_END_OF_KEYS:
                self.pos += 8
                break
            key = self.read_value()
            val = self.read_value()
            if isinstance(key, int) and 0 <= key < length:
                arr[key] = val
        return arr

    def parse(self):
        # Skip SCTAG_HEADER word if present
        if self.pos + 8 <= len(self.data):
            tag = struct.unpack_from('<I', self.data, self.pos + 4)[0]
            if tag == SCTAG_HEADER:
                self.pos += 8
        return self.read_value()


def decode_session(raw_blob):
    try:
        dec = snappy.decompress(raw_blob)
    except Exception:
        dec = raw_blob
    parser = SCParser(dec)
    return parser.parse()


parser = argparse.ArgumentParser(description='Export Tab Session Manager sessions to JSON')
parser.add_argument('--start', type=int, default=None, help='First session (1-indexed, inclusive)')
parser.add_argument('--end',   type=int, default=None, help='Last session (1-indexed, inclusive)')
parser.add_argument('--all',   action='store_true',    help='Export all sessions')
parser.add_argument('--out',   type=str, default=None, help='Output JSON file path')
args = parser.parse_args()

# Build index: hex_key -> (ts, name)
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
cur.execute("SELECT hex(key), data FROM object_data WHERE object_store_id=1 ORDER BY key")
rows = cur.fetchall()
conn.close()

# Parse all sessions and sort by date
sessions_parsed = []
for key_hex, raw in rows:
    obj = decode_session(raw)
    if not obj or not isinstance(obj, dict):
        continue
    ts = obj.get('date', 0) or 0
    sessions_parsed.append((ts, obj))

sessions_parsed.sort(key=lambda x: x[0])

total = len(sessions_parsed)
print(f"Total sessions found: {total}")

if args.all:
    start_idx, end_idx = 0, total
    label = f"all_{total}"
elif args.start is not None or args.end is not None:
    start_idx = (args.start - 1) if args.start is not None else 0
    end_idx   = args.end          if args.end   is not None else total
    label = f"{start_idx+1}_{end_idx}"
else:
    # Default: all sessions (same as --all)
    start_idx, end_idx = 0, total
    label = f"all_{total}"

start_idx = max(0, start_idx)
end_idx   = min(total, end_idx)
target = sessions_parsed[start_idx:end_idx]

print(f"Generating JSON for sessions {start_idx+1}-{end_idx}:")
for i, (ts, s) in enumerate(target, start_idx + 1):
    dt = datetime.fromtimestamp(ts/1000, tz=timezone.utc).strftime('%Y-%m-%d %H:%M') if ts else '?'
    name = s.get('name', '?')
    tabs = s.get('tabsNumber', '?')
    print(f"  Session {i}: {name.encode('ascii','replace').decode()[:60]}  ({dt}, {tabs} tabs)")

out_path = args.out or rf"d:\sql\sessions_{label}.json"
with open(out_path, 'w', encoding='utf-8') as f:
    json.dump([s for _, s in target], f, ensure_ascii=False, indent=2)

print(f"\nWritten to {out_path}")
