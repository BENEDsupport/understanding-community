"""
Test different innertube client types for caption access.
"""
import requests
import json

video_id = '8lDPG5JnPwY'

s = requests.Session()
s.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Content-Type': 'application/json',
})

# Different client configurations to try
clients = [
    {
        "name": "WEB",
        "context": {
            "client": {
                "clientName": "WEB",
                "clientVersion": "2.20240101.00.00",
                "hl": "en",
            }
        }
    },
    {
        "name": "ANDROID",
        "context": {
            "client": {
                "clientName": "ANDROID",
                "clientVersion": "19.09.37",
                "androidSdkVersion": 30,
                "hl": "en",
            }
        }
    },
    {
        "name": "IOS", 
        "context": {
            "client": {
                "clientName": "IOS",
                "clientVersion": "19.09.3",
                "deviceModel": "iPhone14,3",
                "hl": "en",
            }
        }
    },
    {
        "name": "TV_EMBED",
        "context": {
            "client": {
                "clientName": "TVHTML5_SIMPLY_EMBEDDED_PLAYER",
                "clientVersion": "2.0",
                "hl": "en",
            }
        }
    },
    {
        "name": "WEB_CREATOR",
        "context": {
            "client": {
                "clientName": "WEB_CREATOR",
                "clientVersion": "1.20240101.00.00",
                "hl": "en",
            }
        }
    },
]

innertube_url = 'https://www.youtube.com/youtubei/v1/player?prettyPrint=false'

for client in clients:
    print(f"\n{'='*50}")
    print(f"Testing: {client['name']}")
    print('='*50)
    
    payload = {
        "context": client["context"],
        "videoId": video_id,
    }
    
    try:
        r = s.post(innertube_url, json=payload, timeout=30)
        print(f"Status: {r.status_code}")
        
        if r.status_code == 200:
            data = r.json()
            
            # Check for captions
            captions = data.get('captions', {})
            renderer = captions.get('playerCaptionsTracklistRenderer', {})
            tracks = renderer.get('captionTracks', [])
            
            print(f"Caption tracks: {len(tracks)}")
            
            if tracks:
                for i, track in enumerate(tracks[:3]):
                    name = track.get('name', {}).get('simpleText', 'Unknown')
                    lang = track.get('languageCode', '?')
                    kind = track.get('kind', 'manual')
                    print(f"  [{i+1}] {name} ({lang}) - {kind}")
                    
                    # Try to fetch
                    base_url = track.get('baseUrl', '')
                    if base_url and i == 0:  # Only try first track
                        print(f"  Attempting to fetch captions...")
                        cr = s.get(base_url + '&fmt=json3', timeout=30)
                        print(f"  Fetch status: {cr.status_code}")
                        if cr.status_code == 200:
                            events = cr.json().get('events', [])
                            print(f"  SUCCESS! Got {len(events)} events")
                            # Show sample
                            for e in events[:3]:
                                segs = e.get('segs', [])
                                text = ''.join(seg.get('utf8','') for seg in segs).strip()
                                if text:
                                    print(f"    > {text[:60]}")
                            break
            else:
                # Check if playability issue
                status = data.get('playabilityStatus', {})
                ps = status.get('status', 'UNKNOWN')
                reason = status.get('reason', '')
                print(f"Playability: {ps}")
                if reason:
                    print(f"Reason: {reason[:100]}")
                    
    except Exception as e:
        print(f"Error: {e}")

print("\n" + "="*50)
print("Done testing clients")
print("="*50)
