"""
Test fetching captions via YouTube embed page instead of watch page.
The embed endpoint might have different rate limits.
"""
import requests
import re
import json

s = requests.Session()
s.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.5',
    'Referer': 'https://www.youtube.com/',
})

video_id = '8lDPG5JnPwY'

# Try the embed endpoint
print("=" * 60)
print("Method 1: Embed page")
print("=" * 60)
embed_url = f'https://www.youtube.com/embed/{video_id}'
print(f"Fetching: {embed_url}")
r = s.get(embed_url, timeout=30)
print(f"Status: {r.status_code}")

if r.status_code == 200:
    # Look for captions in embed page
    m = re.search(r'"captions":\s*(\{[^}]+\})', r.text)
    if m:
        print("Found captions section in embed!")
    
    m = re.search(r'"baseUrl":"([^"]+timedtext[^"]+)"', r.text)
    if m:
        url = m.group(1).replace('\\u0026', '&')
        print(f"Found timedtext URL in embed page!")
        print(f"URL preview: {url[:80]}...")
        
        # Try fetching
        c = s.get(url + '&fmt=json3', timeout=30)
        print(f"Timedtext status: {c.status_code}")
        if c.status_code == 200:
            print("SUCCESS!")
    else:
        print("No timedtext URL in embed page")

# Try oembed endpoint
print("\n" + "=" * 60)
print("Method 2: oEmbed API")
print("=" * 60)
oembed_url = f'https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json'
print(f"Fetching: {oembed_url[:60]}...")
r = s.get(oembed_url, timeout=30)
print(f"Status: {r.status_code}")
if r.status_code == 200:
    data = r.json()
    print(f"Title: {data.get('title', 'N/A')}")
    print(f"Author: {data.get('author_name', 'N/A')}")

# Try innertube API (what the YouTube app uses)
print("\n" + "=" * 60)
print("Method 3: Innertube API (mobile/app style)")
print("=" * 60)
innertube_url = 'https://www.youtube.com/youtubei/v1/player'
payload = {
    "context": {
        "client": {
            "clientName": "WEB",
            "clientVersion": "2.20240101.00.00"
        }
    },
    "videoId": video_id
}
print("Posting to innertube player API...")
r = s.post(innertube_url, json=payload, timeout=30)
print(f"Status: {r.status_code}")

if r.status_code == 200:
    data = r.json()
    captions = data.get('captions', {})
    tracks = captions.get('playerCaptionsTracklistRenderer', {}).get('captionTracks', [])
    print(f"Found {len(tracks)} caption tracks!")
    
    if tracks:
        track = tracks[0]
        print(f"Track: {track.get('name', {}).get('simpleText', 'Unknown')}")
        base_url = track.get('baseUrl', '')
        if base_url:
            print(f"Base URL found, attempting fetch...")
            c = s.get(base_url + '&fmt=json3', timeout=30)
            print(f"Fetch status: {c.status_code}")
            if c.status_code == 200:
                events = c.json().get('events', [])
                print(f"Got {len(events)} caption events!")
