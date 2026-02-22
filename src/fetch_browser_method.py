"""
YouTube Transcript Fetcher - Browser-like approach
Mimics how an embedded video player fetches captions.
Extracts caption URLs from the video page and fetches them directly.
"""

import os
import json
import subprocess
import re
import requests
from datetime import datetime
from pathlib import Path
from typing import Optional
import time
from urllib.parse import urlencode, parse_qs, urlparse
import html


class BrowserLikeTranscriptFetcher:
    def __init__(self, output_base_dir: str = "assets"):
        self.output_base_dir = Path(output_base_dir)
        self.session = requests.Session()
        # Mimic a real browser
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        })
        self.rate_limited = False
        self.rate_limit_wait = 60  # seconds to wait after rate limit
        
    def sanitize_filename(self, name: str) -> str:
        """Remove invalid characters from filename."""
        sanitized = re.sub(r'[<>:"/\\|?*]', '', name)
        sanitized = sanitized.strip()
        return sanitized[:100] if len(sanitized) > 100 else sanitized
    
    def get_channel_videos(self, channel_url: str, max_videos: int = 50, 
                          date_before: str = None, date_after: str = None) -> list[dict]:
        """Use yt-dlp to get video list (this part is fine, just listing)."""
        print(f"Fetching video list from: {channel_url}")
        
        cmd = ["yt-dlp", "--flat-playlist", "--dump-json", "--no-download"]
        
        if date_before:
            cmd.extend(["--datebefore", date_before])
            print(f"  Filter: Before {date_before}")
        if date_after:
            cmd.extend(["--dateafter", date_after])
            print(f"  Filter: After {date_after}")
            
        cmd.extend([f"--playlist-end={max_videos}", channel_url])
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
            videos = []
            
            for line in result.stdout.strip().split('\n'):
                if line:
                    try:
                        data = json.loads(line)
                        videos.append({
                            'video_id': data.get('id'),
                            'title': data.get('title', 'Unknown'),
                        })
                    except json.JSONDecodeError:
                        continue
                        
            print(f"Found {len(videos)} videos")
            return videos
        except Exception as e:
            print(f"Error: {e}")
            return []
    
    def extract_initial_player_response(self, html_content: str) -> Optional[dict]:
        """Extract ytInitialPlayerResponse from video page HTML."""
        # Try multiple patterns YouTube uses
        patterns = [
            r'var ytInitialPlayerResponse\s*=\s*({.+?});',
            r'ytInitialPlayerResponse\s*=\s*({.+?});',
            r'window\["ytInitialPlayerResponse"\]\s*=\s*({.+?});',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, html_content, re.DOTALL)
            if match:
                try:
                    # Clean up the JSON string
                    json_str = match.group(1)
                    # Handle nested objects by finding the matching closing brace
                    brace_count = 0
                    end_idx = 0
                    for i, char in enumerate(json_str):
                        if char == '{':
                            brace_count += 1
                        elif char == '}':
                            brace_count -= 1
                            if brace_count == 0:
                                end_idx = i + 1
                                break
                    
                    json_str = json_str[:end_idx]
                    return json.loads(json_str)
                except json.JSONDecodeError:
                    continue
        
        return None
    
    def get_caption_tracks(self, player_response: dict) -> list[dict]:
        """Extract caption track info from player response."""
        try:
            captions = player_response.get('captions', {})
            renderer = captions.get('playerCaptionsTracklistRenderer', {})
            tracks = renderer.get('captionTracks', [])
            return tracks
        except:
            return []
    
    def fetch_caption_track(self, track_url: str) -> Optional[str]:
        """Fetch the actual caption content from a track URL."""
        try:
            # Modify URL to get JSON format (easier to parse)
            if '&fmt=' not in track_url:
                track_url += '&fmt=json3'
            
            response = self.session.get(track_url, timeout=30)
            response.raise_for_status()
            
            # Try JSON format first
            try:
                data = response.json()
                return self.parse_json3_captions(data)
            except:
                # Fall back to XML parsing
                return self.parse_xml_captions(response.text)
                
        except Exception as e:
            print(f"    Error fetching captions: {str(e)[:50]}")
            return None
    
    def parse_json3_captions(self, data: dict) -> str:
        """Parse JSON3 format captions."""
        lines = []
        events = data.get('events', [])
        
        for event in events:
            start_ms = event.get('tStartMs', 0)
            segs = event.get('segs', [])
            
            if segs:
                text = ''.join(seg.get('utf8', '') for seg in segs).strip()
                if text:
                    # Convert to timestamp
                    total_seconds = start_ms / 1000
                    hours = int(total_seconds // 3600)
                    minutes = int((total_seconds % 3600) // 60)
                    seconds = int(total_seconds % 60)
                    timestamp = f"[{hours:02d}:{minutes:02d}:{seconds:02d}]"
                    lines.append(f"{timestamp} {text}")
        
        return '\n'.join(lines)
    
    def parse_xml_captions(self, xml_content: str) -> str:
        """Parse XML format captions."""
        lines = []
        
        # Simple regex-based XML parsing
        pattern = r'<text start="([^"]+)"[^>]*>([^<]*)</text>'
        matches = re.findall(pattern, xml_content)
        
        for start, text in matches:
            text = html.unescape(text).strip()
            if text:
                total_seconds = float(start)
                hours = int(total_seconds // 3600)
                minutes = int((total_seconds % 3600) // 60)
                seconds = int(total_seconds % 60)
                timestamp = f"[{hours:02d}:{minutes:02d}:{seconds:02d}]"
                lines.append(f"{timestamp} {text}")
        
        return '\n'.join(lines)
    
    def fetch_transcript(self, video_id: str) -> Optional[tuple[str, dict]]:
        """
        Fetch transcript by loading the video page like a browser would.
        Returns (transcript_text, metadata) or None.
        """
        video_url = f"https://www.youtube.com/watch?v={video_id}"
        
        try:
            # Fetch the video page like a browser
            response = self.session.get(video_url, timeout=30)
            response.raise_for_status()
            html_content = response.text
            
            # Extract player response
            player_response = self.extract_initial_player_response(html_content)
            
            if not player_response:
                print(f"    Could not extract player data")
                return None
            
            # Get video metadata
            video_details = player_response.get('videoDetails', {})
            metadata = {
                'title': video_details.get('title', ''),
                'channel': video_details.get('author', ''),
                'duration_string': video_details.get('lengthSeconds', ''),
                'is_live': video_details.get('isLive', False),
            }
            
            # Get caption tracks
            tracks = self.get_caption_tracks(player_response)
            
            if not tracks:
                print(f"    No caption tracks available")
                return None
            
            # Find English track (prefer manual over auto-generated)
            english_track = None
            auto_track = None
            
            for track in tracks:
                lang = track.get('languageCode', '')
                kind = track.get('kind', '')
                
                if lang.startswith('en'):
                    if kind != 'asr':  # Manual captions
                        english_track = track
                        break
                    else:  # Auto-generated
                        auto_track = track
            
            # Use manual if available, otherwise auto
            selected_track = english_track or auto_track
            
            if not selected_track:
                # Try any track
                selected_track = tracks[0] if tracks else None
            
            if not selected_track:
                print(f"    No suitable caption track found")
                return None
            
            # Fetch the captions
            track_url = selected_track.get('baseUrl', '')
            if not track_url:
                print(f"    No caption URL in track")
                return None
            
            transcript_text = self.fetch_caption_track(track_url)
            
            if transcript_text:
                kind = selected_track.get('kind', '')
                track_type = "auto-generated" if kind == 'asr' else "manual"
                print(f"    Found {track_type} captions")
                return transcript_text, metadata
            
            return None
            
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 429:
                print(f"    Rate limited (429) - waiting...")
                return None
            print(f"    HTTP Error: {e.response.status_code}")
            return None
        except Exception as e:
            print(f"    Error: {str(e)[:50]}")
            return None
    
    def save_transcript(self, creator_name: str, video_title: str, video_id: str, 
                       transcript_text: str, metadata: dict = None):
        """Save transcript to file."""
        creator_dir = self.output_base_dir / self.sanitize_filename(creator_name)
        creator_dir.mkdir(parents=True, exist_ok=True)
        
        safe_title = self.sanitize_filename(video_title)
        filename = f"{safe_title}_{video_id}.txt"
        filepath = creator_dir / filename
        
        content_lines = [
            f"Title: {video_title}",
            f"Video ID: {video_id}",
            f"URL: https://www.youtube.com/watch?v={video_id}",
            f"Downloaded: {datetime.now().isoformat()}",
        ]
        
        if metadata:
            if metadata.get('channel'):
                content_lines.append(f"Channel: {metadata.get('channel')}")
            if metadata.get('duration_string'):
                try:
                    secs = int(metadata.get('duration_string', 0))
                    h, m, s = secs // 3600, (secs % 3600) // 60, secs % 60
                    content_lines.append(f"Duration: {h}:{m:02d}:{s:02d}")
                except:
                    pass
        
        content_lines.append("")
        content_lines.append("=" * 80)
        content_lines.append("TRANSCRIPT")
        content_lines.append("=" * 80)
        content_lines.append("")
        content_lines.append(transcript_text)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write('\n'.join(content_lines))
        
        print(f"  ✓ Saved: {filename[:55]}...")
        return filepath
    
    def process_channel(self, channel_url: str, creator_name: str, 
                       max_videos: int = 50,
                       date_before: str = None, date_after: str = None,
                       delay: float = 2.0):
        """Process all videos from a channel."""
        print(f"\n{'='*60}")
        print(f"Processing: {creator_name}")
        print(f"URL: {channel_url}")
        print(f"{'='*60}\n")
        
        videos = self.get_channel_videos(channel_url, max_videos, date_before, date_after)
        
        if not videos:
            print("No videos found!")
            return
        
        successful = 0
        failed = 0
        
        for i, video in enumerate(videos, 1):
            video_id = video['video_id']
            title = video['title']
            
            print(f"\n[{i}/{len(videos)}] {title[:50]}...")
            
            result = self.fetch_transcript(video_id)
            
            if result:
                transcript_text, metadata = result
                metadata['title'] = metadata.get('title') or title
                self.save_transcript(creator_name, title, video_id, transcript_text, metadata)
                successful += 1
            else:
                failed += 1
            
            # Delay between requests
            if i < len(videos) and delay > 0:
                time.sleep(delay)
        
        print(f"\n{'='*60}")
        print(f"✓ {creator_name}: {successful}/{len(videos)} transcripts")
        print(f"  Output: {self.output_base_dir / self.sanitize_filename(creator_name)}")
        print(f"{'='*60}\n")


# ============================================================================
# CHANNEL CONFIGURATION  
# ============================================================================

CHANNELS = [
    # Ian Carroll
    {"url": "https://www.youtube.com/@Iancarrollshow/videos", "name": "Ian Carroll", "max_videos": 50},
    {"url": "https://www.youtube.com/@Iancarrollshow/streams", "name": "Ian Carroll", "max_videos": 50},
    
    # Tucker Carlson
    {"url": "https://www.youtube.com/@TuckerCarlson", "name": "Tucker Carlson", "max_videos": 50},
    
    # Coach Colin
    {"url": "https://www.youtube.com/@coachcolin", "name": "Coach Colin", "max_videos": 50},
    
    # Shawn Ryan Show
    {"url": "https://www.youtube.com/@ShawnRyanShow", "name": "Shawn Ryan Show", "max_videos": 50},
    
    # Wolves and Finance
    {"url": "https://www.youtube.com/@WolvesAndFinance", "name": "Wolves and Finance", "max_videos": 50},
    
    # White House
    {"url": "https://www.youtube.com/@WhiteHouse", "name": "White House", "max_videos": 50},
    
    # Charlie Kirk - POST 9/10/25
    {"url": "https://www.youtube.com/@RealCharlieKirk", "name": "Post-CK-YouTube", 
     "max_videos": 50, "date_after": "20250910"},
    
    # Charlie Kirk - PRE 9/10/25 (6 months before)
    {"url": "https://www.youtube.com/@RealCharlieKirk", "name": "The-Real-Charlie-Kirk-YT-Channel",
     "max_videos": 100, "date_before": "20250909", "date_after": "20250310"},
]


def test_single_video(video_id: str):
    """Test fetching a single video's transcript."""
    print(f"\n{'='*60}")
    print(f"Testing single video: {video_id}")
    print(f"{'='*60}\n")
    
    fetcher = BrowserLikeTranscriptFetcher(output_base_dir="assets")
    result = fetcher.fetch_transcript(video_id)
    
    if result:
        transcript, metadata = result
        print(f"\n✓ SUCCESS! Got transcript with {len(transcript.split(chr(10)))} lines")
        print(f"Title: {metadata.get('title', 'Unknown')}")
        print(f"\nFirst 500 chars of transcript:")
        print("-" * 40)
        print(transcript[:500])
        print("-" * 40)
        return True
    else:
        print("\n✗ Failed to get transcript")
        return False


def main():
    """Main entry point."""
    import sys
    
    # If a video ID is passed, test that single video
    if len(sys.argv) > 1 and sys.argv[1] == '--test':
        video_id = sys.argv[2] if len(sys.argv) > 2 else '8lDPG5JnPwY'
        test_single_video(video_id)
        return
    
    print("\n" + "=" * 70)
    print("UNDERSTANDING COMMUNITY - BROWSER-LIKE TRANSCRIPT FETCHER")
    print("=" * 70)
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Channels: {len(CHANNELS)}")
    print("Method: Extracting captions from embedded player data")
    print("=" * 70 + "\n")
    
    fetcher = BrowserLikeTranscriptFetcher(output_base_dir="assets")
    
    for i, channel in enumerate(CHANNELS, 1):
        print(f"\n[Channel {i}/{len(CHANNELS)}]")
        
        fetcher.process_channel(
            channel_url=channel["url"],
            creator_name=channel["name"],
            max_videos=channel.get("max_videos", 50),
            date_before=channel.get("date_before"),
            date_after=channel.get("date_after"),
            delay=2.5  # 2.5 second delay to be gentle
        )
    
    print("\n" + "=" * 70)
    print("COMPLETE")
    print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
