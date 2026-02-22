# Understanding Community

A project for collecting and analyzing YouTube transcripts from content creators.

## Structure

```
Understanding Community/
├── assets/
│   └── candace_owens/      # Transcripts organized by creator
├── src/
│   └── transcript_fetcher.py
├── requirements.txt
└── README.md
```

## Setup

1. **Create a virtual environment:**
   ```powershell
   cd "C:\Understanding Community"
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

## Usage

### Fetch Transcripts from a Channel

Run the innertube‑based batch script to download transcripts for all configured
channels.

```powershell
python src/fetch_innertube.py
```

By default the script will look for a configuration file at
`config/channels.json`.  If the file is missing it falls back to the built‑in
list that includes Candace Owens, Ian Carroll, Tucker Carlson, etc.  Edit the
JSON file or pass a different path with `--config`.

The script keeps a `.progress.json` file in `assets/` so it will skip videos
it has already saved; re‑running daily automatically picks up new uploads.
Use `--fresh` to ignore progress and redownload everything from scratch.

The `--delay N` option lets you set a base pause (in seconds) between requests
to YouTube; increasing it can help avoid limits when running through many
videos.  The default is 3 seconds.

### Sample channel configuration

```json
[
  {
    "url": "https://www.youtube.com/@RealCandaceO/streams",
    "name": "Candace Owens",
    "max_videos": 50
  },
  {
    "url": "https://www.youtube.com/@Iancarrollshow/videos",
    "name": "Ian Carroll",
    "max_videos": 50
  }
  …
]
```

Each item may also include `date_before`/`date_after` (YYYYMMDD) for filtering.
This is how the Charlie Kirk channel is split around 2025‑09‑10.

### Going back in time

To fetch older material simply increase the `max_videos` or adjust the date
filters in the config.  For a full year of content you can run the script once
with a large limit, then switch back to daily increments.

### Scheduling updates

You don’t need anything fancy – just run the command above once per day.  On
Windows use Task Scheduler to execute the script at a convenient hour, e.g.: 

```powershell
schtasks /create /sc daily /tn "Transcript Fetch" \
    /tr "\"C:\Understanding Community\venv\Scripts\Activate.ps1\"; \
python src/fetch_innertube.py" /st 03:00
```

or use the provided `src/schedule_runner.py` helper:

```powershell
pip install schedule
python src/schedule_runner.py
```

which will simply invoke the fetcher every night at 03:00. Adjust `RUN_HOUR`
and `RUN_MINUTE` in that file to taste.

### Output Format

Each transcript file includes:
- Video title and metadata
- Upload date and duration
- Whether it was a live stream
- Full transcript with timestamps

Example:
```
Title: Episode Title Here
Video ID: abc123xyz
URL: https://www.youtube.com/watch?v=abc123xyz
Downloaded: 2026-02-21T10:30:00
Upload Date: 20260215
Duration: 2:30:45
Type: Live Stream (Archived)

================================================================================
TRANSCRIPT
================================================================================

[00:00:00] Welcome everyone to today's show...
[00:00:05] We have a lot to discuss...
```

## Notes

- **Live streams**: Archived live streams usually have auto-generated captions
- **Some videos** may have captions disabled by the creator
- **Rate limiting**: YouTube may throttle requests; the script handles 429s by
  waiting and resuming.  If you still see repeated rate‑limit messages, try
  rotating IPs via proxies/Tor, increase the `--delay` value, or pause the
  job for a while.
- **IP rotation / proxies**: You can supply a list of HTTP or SOCKS proxies
  via `--proxy config/proxies.txt` (one per line, `socks5://127.0.0.1:9050` for
  Tor).  Lines may include `#` comments.  Make sure the proxy service is
  actually running (e.g. launch Tor Browser or start a system service);
  otherwise yt-dlp and HTTP requests will hang/return empty results.
  SOCKS support requires the `pysocks` package (`pip install pysocks` or
  include it in `requirements.txt`).
- **No API key required**: The innerTube/Android client method avoids needing
  any official credentials

## Dependencies

- `requests`, `yt-dlp`, and others as listed in `requirements.txt`

(The earlier `transcript_fetcher.py` remains available as an alternative
browser‑mimic method.)
