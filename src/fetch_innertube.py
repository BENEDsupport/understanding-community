"""
YouTube Transcript Fetcher - Innertube API Method
Uses YouTube's internal API (Android client) to fetch captions.
Includes rate limit handling and progress saving.
"""

import os
import sys
import json
import subprocess
import re
import requests
import argparse
from datetime import datetime
from pathlib import Path
from typing import Optional
import time
import html
import random


class InnertubeTranscriptFetcher:
    """Fetches transcripts using YouTube's innertube API."""
    
    INNERTUBE_URL = 'https://www.youtube.com/youtubei/v1/player'
    
    # Android client context - this one returns captions
    ANDROID_CONTEXT = {
        "client": {
            "clientName": "ANDROID",
            "clientVersion": "19.09.37",
            "androidSdkVersion": 30,
            "hl": "en",
            "gl": "US",
        }
    }
    
    def __init__(self, output_base_dir: str = "assets", proxy_file: Optional[str] = None):
        self.output_base_dir = Path(output_base_dir)
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'com.google.android.youtube/19.09.37 (Linux; U; Android 11)',
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        })
        
        # proxy list for IP rotation (support SOCKS/HTTP proxies)
        self.proxies = []
        self.proxy_index = 0
        if proxy_file:
            try:
                with open(proxy_file, 'r', encoding='utf-8') as f:
                    for raw in f:
                        line = raw.split('#',1)[0].strip()   # remove comments
                        if line:
                            # Expect format protocol://host:port or host:port
                            if '://' not in line:
                                line = 'http://' + line
                            self.proxies.append(line)
                if self.proxies:
                    print(f"Loaded {len(self.proxies)} proxies from {proxy_file}")
                    # verify SOCKS support if any socks proxies present
                    socks_proxies = [p for p in self.proxies if p.startswith('socks')]
                    if socks_proxies:
                        try:
                            import socks  # noqa: F401
                            # pysocks available
                        except ImportError:
                            print("Warning: SOCKS proxies detected but PySocks is not installed.")
                            print("  Install with `pip install pysocks` or remove socks proxies from the file.")
                            # drop socks entries so requests won't crash later
                            self.proxies = [p for p in self.proxies if not p.startswith('socks')]
            except Exception as e:
                print(f"Warning: unable to read proxy file {proxy_file}: {e}")
        
        # Rate limit tracking
        self.consecutive_429s = 0
        self.last_request_time = 0
        self.min_delay = 3.0  # Minimum seconds between requests
        
        # Progress file
        self.progress_file = self.output_base_dir / '.progress.json'
        self.progress = self.load_progress()
        
    def sanitize_filename(self, name: str) -> str:
        """Remove invalid characters from filename."""
        sanitized = re.sub(r'[<>:"/\\|?*]', '', name)
        sanitized = sanitized.strip()
        return sanitized[:100] if len(sanitized) > 100 else sanitized
    
    def load_progress(self) -> dict:
        """Load progress from file."""
        if self.progress_file.exists():
            try:
                return json.loads(self.progress_file.read_text())
            except:
                pass
        return {"completed": [], "failed": []}
    
    def save_progress(self):
        """Save progress to file."""
        self.progress_file.parent.mkdir(parents=True, exist_ok=True)
        self.progress_file.write_text(json.dumps(self.progress, indent=2))
    
    def is_completed(self, video_id: str) -> bool:
        """Check if video was already processed."""
        return video_id in self.progress.get("completed", [])
    
    def mark_completed(self, video_id: str):
        """Mark video as completed."""
        if video_id not in self.progress["completed"]:
            self.progress["completed"].append(video_id)
            self.save_progress()
    
    def mark_failed(self, video_id: str, reason: str):
        """Mark video as failed."""
        self.progress["failed"].append({"id": video_id, "reason": reason, "time": datetime.now().isoformat()})
        self.save_progress()
    
    def wait_for_rate_limit(self):
        """Ensure we don't hit rate limits.

        Adds a small random jitter on top of the base delay so that our
        requests are not mechanically spaced.  The base delay can be
        configured via the `--delay` CLI argument (default 3 seconds).
        """
        elapsed = time.time() - self.last_request_time
        if elapsed < self.min_delay:
            try:
                # add a little random extra to avoid fixed intervals
                extra = random.uniform(0, 1)
                time.sleep(self.min_delay - elapsed + extra)
            except KeyboardInterrupt:
                pass
        self.last_request_time = time.time()

    def _get_next_proxy(self) -> Optional[dict]:
        """Return a proxy dict for requests or None if no proxies available."""
        if not self.proxies:
            return None
        url = self.proxies[self.proxy_index]
        self.proxy_index = (self.proxy_index + 1) % len(self.proxies)
        return {"http": url, "https": url}
    
    def get_channel_videos(self, channel_url: str, max_videos: int = 50,
                          date_before: str = None, date_after: str = None) -> list[dict]:
        """Get video list using yt-dlp."""
        print(f"Fetching video list from: {channel_url}")
        
        cmd = ["yt-dlp", "--flat-playlist", "--dump-json", "--no-download"]
        
        if date_before:
            cmd.extend(["--datebefore", date_before])
            print(f"  Filter: Before {date_before}")
        if date_after:
            cmd.extend(["--dateafter", date_after])
            print(f"  Filter: After {date_after}")
            
        cmd.extend([f"--playlist-end={max_videos}", channel_url])
        
        # if we have proxies, pass one to yt-dlp as well
        yt_proxy = None
        proxy_dict = self._get_next_proxy()
        if proxy_dict:
            # choose http proxy if available
            yt_proxy = proxy_dict.get('http') or proxy_dict.get('https')
            if yt_proxy:
                cmd.extend(["--proxy", yt_proxy])
                print(f"  Using proxy for yt-dlp: {yt_proxy}")
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', timeout=300)
            videos = []
            
            if result.stderr:
                # show yt-dlp warnings/errors for debugging
                print("  yt-dlp stderr:")
                for line in result.stderr.strip().split('\n'):
                    print("    ", line)
                    if "HTTP Error 429" in line or "429" in line:
                        # treat as rate limit
                        print("    yt-dlp appears rate limited; sleeping 60s before continue")
                        time.sleep(60)
            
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
            if result.returncode != 0 and not videos:
                print(f"  yt-dlp exited with status {result.returncode}")
            return videos
        except subprocess.TimeoutExpired:
            print("Error: yt-dlp timed out while fetching video list")
            return []
        except KeyboardInterrupt:
            print("Interrupted while fetching video list")
            return []
        except Exception as e:
            print(f"Error getting video list: {e}")
            return []
    
    def fetch_player_response(self, video_id: str) -> Optional[dict]:
        """Fetch player response from innertube API."""
        self.wait_for_rate_limit()
        
        payload = {
            "context": self.ANDROID_CONTEXT,
            "videoId": video_id,
        }
        
        try:
            proxies = self._get_next_proxy()
            # proxies may be None
            r = self.session.post(self.INNERTUBE_URL, json=payload, timeout=30, proxies=proxies)
            
            if r.status_code == 429:
                self.consecutive_429s += 1
                wait_time = min(60 * self.consecutive_429s, 300)  # Max 5 min
                print(f"    Rate limited! Waiting {wait_time}s (consec {self.consecutive_429s})...")
                if self.consecutive_429s >= 5:
                    print("    ⚠️  Too many consecutive 429s, consider rotating IP or using more proxies.")
                time.sleep(wait_time)
                return None
            
            self.consecutive_429s = 0
            
            if r.status_code == 200:
                return r.json()
            
            return None
            
        except Exception as e:
            print(f"    Error: {str(e)[:50]}")
            return None
    
    def fetch_captions(self, base_url: str) -> Optional[str]:
        """Fetch caption content from timedtext URL."""
        self.wait_for_rate_limit()
        
        try:
            url = base_url + '&fmt=json3'
            proxies = self._get_next_proxy()
            r = self.session.get(url, timeout=30, proxies=proxies)
            
            if r.status_code == 429:
                self.consecutive_429s += 1
                wait_time = min(60 * self.consecutive_429s, 300)
                print(f"    Caption rate limited! Waiting {wait_time}s...")
                time.sleep(wait_time)
                return None
            
            self.consecutive_429s = 0
            
            if r.status_code == 200:
                return self.parse_json3_captions(r.json())
            
            return None
            
        except Exception as e:
            print(f"    Caption fetch error: {str(e)[:50]}")
            return None
    
    def parse_json3_captions(self, data: dict) -> str:
        """Parse JSON3 format captions into timestamped text."""
        lines = []
        events = data.get('events', [])
        
        for event in events:
            start_ms = event.get('tStartMs', 0)
            segs = event.get('segs', [])
            
            if segs:
                text = ''.join(seg.get('utf8', '') for seg in segs).strip()
                text = html.unescape(text)  # Decode HTML entities
                
                if text and text != '\n':
                    total_secs = start_ms / 1000
                    h = int(total_secs // 3600)
                    m = int((total_secs % 3600) // 60)
                    s = int(total_secs % 60)
                    timestamp = f"[{h:02d}:{m:02d}:{s:02d}]"
                    lines.append(f"{timestamp} {text}")
        
        return '\n'.join(lines)
    
    def fetch_transcript(self, video_id: str) -> Optional[tuple[str, dict]]:
        """
        Fetch transcript for a video.
        Returns (transcript_text, metadata) or None.
        """
        # Get player response
        player = self.fetch_player_response(video_id)
        
        if not player:
            return None
        
        # Check playability
        status = player.get('playabilityStatus', {})
        if status.get('status') not in ['OK', 'PLAYABLE']:
            reason = status.get('reason', status.get('status', 'Unknown'))
            print(f"    Not playable: {reason[:50]}")
            return None
        
        # Get metadata
        video_details = player.get('videoDetails', {})
        metadata = {
            'title': video_details.get('title', ''),
            'channel': video_details.get('author', ''),
            'duration': video_details.get('lengthSeconds', ''),
            'is_live': video_details.get('isLive', False),
        }
        
        # Get caption tracks
        captions = player.get('captions', {})
        renderer = captions.get('playerCaptionsTracklistRenderer', {})
        tracks = renderer.get('captionTracks', [])
        
        if not tracks:
            print(f"    No captions available")
            return None
        
        # Find best English track
        selected = None
        for track in tracks:
            lang = track.get('languageCode', '')
            if lang.startswith('en'):
                kind = track.get('kind', '')
                if kind != 'asr':  # Prefer manual
                    selected = track
                    break
                elif selected is None:
                    selected = track
        
        if not selected:
            selected = tracks[0]  # Fall back to first available
        
        # Get caption URL
        base_url = selected.get('baseUrl', '')
        if not base_url:
            print(f"    No caption URL")
            return None
        
        # Fetch captions
        kind = selected.get('kind', '')
        track_type = "auto" if kind == 'asr' else "manual"
        print(f"    Found {track_type} captions, fetching...")
        
        transcript = self.fetch_captions(base_url)
        
        if transcript:
            return transcript, metadata
        
        return None
    
    def save_transcript(self, creator_name: str, video_title: str, video_id: str,
                       transcript_text: str, metadata: dict = None):
        """Save transcript to file."""
        creator_dir = self.output_base_dir / self.sanitize_filename(creator_name)
        creator_dir.mkdir(parents=True, exist_ok=True)
        
        safe_title = self.sanitize_filename(video_title)
        filename = f"{safe_title}_{video_id}.txt"
        filepath = creator_dir / filename
        
        lines = [
            f"Title: {video_title}",
            f"Video ID: {video_id}",
            f"URL: https://www.youtube.com/watch?v={video_id}",
            f"Downloaded: {datetime.now().isoformat()}",
        ]
        
        if metadata:
            if metadata.get('channel'):
                lines.append(f"Channel: {metadata['channel']}")
            if metadata.get('duration'):
                try:
                    secs = int(metadata['duration'])
                    lines.append(f"Duration: {secs//3600}:{(secs%3600)//60:02d}:{secs%60:02d}")
                except:
                    pass
            if metadata.get('is_live'):
                lines.append("Type: Live Stream")
        
        lines.extend([
            "",
            "=" * 80,
            "TRANSCRIPT",
            "=" * 80,
            "",
            transcript_text
        ])
        
        filepath.write_text('\n'.join(lines), encoding='utf-8')
        print(f"  ✓ Saved: {filename[:55]}...")
        return filepath
    
    def process_channel(self, channel_url: str, creator_name: str,
                       max_videos: int = 50,
                       date_before: str = None, date_after: str = None,
                       skip_completed: bool = True):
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
        skipped = 0
        failed = 0
        
        for i, video in enumerate(videos, 1):
            video_id = video['video_id']
            title = video['title']
            
            # Skip if already done
            if skip_completed and self.is_completed(video_id):
                print(f"[{i}/{len(videos)}] Skipping (already done): {title[:40]}...")
                skipped += 1
                continue
            
            print(f"\n[{i}/{len(videos)}] {title[:50]}...")
            
            # Check for too many consecutive failures
            if self.consecutive_429s >= 5:
                print("\n⚠️  Too many rate limits. Pausing for 10 minutes...")
                time.sleep(600)
                self.consecutive_429s = 0
            
            result = self.fetch_transcript(video_id)
            
            if result:
                transcript, metadata = result
                metadata['title'] = metadata.get('title') or title
                self.save_transcript(creator_name, title, video_id, transcript, metadata)
                self.mark_completed(video_id)
                successful += 1
            else:
                self.mark_failed(video_id, "Could not fetch transcript")
                failed += 1
        
        print(f"\n{'='*60}")
        print(f"✓ {creator_name}: {successful} saved, {skipped} skipped, {failed} failed")
        print(f"  Output: {self.output_base_dir / self.sanitize_filename(creator_name)}")
        print(f"{'='*60}\n")


# ============================================================================
# CHANNEL CONFIGURATION
# ============================================================================

DEFAULT_CHANNELS = [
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


def load_channels(config_path: Optional[str] = None) -> list:
    """Load channel list from JSON file if provided, else use defaults."""
    if config_path:
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, list):
                    print(f"Loaded {len(data)} channels from config {config_path}")
                    return data
        except Exception as e:
            print(f"Warning: unable to read config {config_path}: {e}")
    return DEFAULT_CHANNELS


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Batch fetch YouTube transcripts.")
    parser.add_argument('--config', '-c', help='Path to JSON file containing channel list')
    parser.add_argument('--fresh', action='store_true', help='Ignore progress and start over')
    parser.add_argument('--proxy', '-p', help='Path to proxy list file (one URL per line)')
    parser.add_argument('--delay', '-d', type=float, default=3.0,
                        help='Minimum seconds between requests (default 3.0)')
    args = parser.parse_args()
    
    # load channels
    channels = load_channels(args.config)
    
    print("\n" + "=" * 70)
    print("UNDERSTANDING COMMUNITY - INNERTUBE TRANSCRIPT FETCHER")
    print("=" * 70)
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Channels: {len(channels)}")
    print("Method: YouTube Innertube API (Android client)")
    print("=" * 70 + "\n")
    
    fetcher = InnertubeTranscriptFetcher(output_base_dir="assets",
                                         proxy_file=args.proxy)
    # configure rate-limit delay
    fetcher.min_delay = args.delay
    
    skip_completed = not args.fresh
    if skip_completed:
        completed = len(fetcher.progress.get('completed', []))
        if completed > 0:
            print(f"Resuming... {completed} videos already completed")
            print("(Use --fresh to start over)\n")
    
    for i, channel in enumerate(channels, 1):
        print(f"\n[Channel {i}/{len(channels)}]")
        
        fetcher.process_channel(
            channel_url=channel["url"],
            creator_name=channel["name"],
            max_videos=channel.get("max_videos", 50),
            date_before=channel.get("date_before"),
            date_after=channel.get("date_after"),
            skip_completed=skip_completed
        )
    
    print("\n" + "=" * 70)
    print("COMPLETE")
    print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    total_completed = len(fetcher.progress.get('completed', []))
    total_failed = len(fetcher.progress.get('failed', []))
    print(f"Total: {total_completed} completed, {total_failed} failed")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
