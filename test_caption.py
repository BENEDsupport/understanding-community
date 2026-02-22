"""Quick test of caption fetching."""
import requests
import re

s = requests.Session()
s.headers['User-Agent'] = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'

print("Fetching video page...")
r = s.get('https://www.youtube.com/watch?v=8lDPG5JnPwY', timeout=30)
print(f"Page status: {r.status_code}")

# Find caption URL
m = re.search(r'"baseUrl":"(https://www\.youtube\.com/api/timedtext[^"]+)"', r.text)

if m:
    url = m.group(1).replace('\\u0026', '&')
    print(f"Found caption URL!")
    
    print("\nFetching captions...")
    c = s.get(url + '&fmt=json3', timeout=30)
    print(f"Caption status: {c.status_code}")
    
    if c.status_code == 200:
        data = c.json()
        events = data.get('events', [])
        print(f"Got {len(events)} caption segments!")
        
        # Build transcript
        lines = []
        for e in events[:10]:
            start_ms = e.get('tStartMs', 0)
            segs = e.get('segs', [])
            text = ''.join(seg.get('utf8', '') for seg in segs).strip()
            if text:
                secs = start_ms / 1000
                ts = f"[{int(secs//3600):02d}:{int((secs%3600)//60):02d}:{int(secs%60):02d}]"
                lines.append(f"{ts} {text}")
        
        print("\nFirst 10 lines:")
        print("-" * 40)
        for line in lines:
            print(line)
    else:
        print(f"Failed: {c.text[:200]}")
else:
    print("No caption URL found in page")
