# TabSessionManagerLifeSaver
Rebuild a session backup json file out of the sqlite file of the Tab Session Manager browser extension (usage: when browser crashed and nothing is left besides the sqlite file to get the sessions)

Purpose is to extract sessions and URLs from a Firefox Tab Session Manager IndexedDB SQLite file.

**Requirements:** Python 3.11 with `python-snappy` installed.

```
python -m pip install python-snappy
```

---

## Setup

1. open browser, go to `about:debugging#/runtime/this-firefox` and locate the `Internal UUID` for the Tab Session Manager extension.
2. go to `about:profiles` and locate the Profile ID to your active profile
3. go to `c:\Users\<USERNAME>\AppData\Roaming\Waterfox\Profiles\<PROFILE_ID>\storage\default\moz-extension+++<TAB_SESSION_MANAGER_INTERNAL_UUID>\idb\` and save the sqlite file
4. edit extract.py and gen_json.py with the name of the sqlite file and the location (change `d:\sql`)
5. run the py scripts
6. Reinstall properly your browser with Tb Session Manager
7. Import the json to get back your sessions
8. Profit


## extract.py

Extracts all sessions and their URLs, writes a plain-text report.

**Output:** `d:\sql\sessions_export.txt` — sessions sorted by date, each with its tab URLs.

```bash
python extract.py
```

---

## gen_json.py

Exports sessions to a JSON file matching the Tab Session Manager export format (re-importable into the extension).

**Output:** `d:\sql\sessions_<range>.json`

```bash
# All sessions
python gen_json.py

# Specific range (1-indexed, inclusive)
python gen_json.py --start 47 --end 56

# From session 10 to end
python gen_json.py --start 10

# Custom output path
python gen_json.py --start 1 --end 20 --out d:\sql\first20.json
```



