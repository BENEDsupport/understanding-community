"""
YouTube Transcript Fetcher - Using yt-dlp for subtitles
This approach is more robust against YouTube rate limiting.
"""

import os
import json
import subprocess
import re
from datetime import datetime
from pathlib import Path
from typing import Optional
import time


class YouTubeTranscriptFetcher:
    def __init__(self, output_base_dir: str = "assets"):
        self.output_base_dir = Path(output_base_dir)
        
    def sanitize_filename(self, name: str) -> str:
        """Remove invalid characters from filename."""
        sanitized = re.sub(r'[<>:"/\\|?*]', '', name)
        sanitized = sanitized.strip()
        return sanitized[:100] if len(sanitized) > 100 else sanitized
    
    def get_channel_videos_yt_dlp(self, channel_url: str, max_videos: int = 50, 
                                   date_before: str = None, date_after: str = None) -> list[dict]:
        """Use yt-dlp to get video metadata from a channel."""
        print(f"Fetching video list from: {channel_url}")
        if date_before:
            print(f"  Filter: Videos before {date_before}")
        if date_after:
            print(f"  Filter: Videos after {date_after}")
        
        cmd = [
            "yt-dlp",
            "--flat-playlist",
            "--dump-json",
            "--no-download",
        ]
        
        if date_before:
            cmd.extend(["--datebefore", date_before])
        if date_after:
            cmd.extend(["--dateafter", date_after])
            
        cmd.extend([f"--playlist-end={max_videos}", channel_url])
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
            videos = []
            
            for line in result.stdout.strip().split('\n'):
                if line:
                    try:
                        video_data = json.loads(line)
                        videos.append({
                            'video_id': video_data.get('id'),
                            'title': video_data.get('title', 'Unknown Title'),
                            'url': video_data.get('url', f"https://www.youtube.com/watch?v={video_data.get('id')}")
                        })
                    except json.JSONDecodeError:
                        continue
                        
            print(f"Found {len(videos)} videos")
            return videos
            
        except FileNotFoundError:
            print("Error: yt-dlp not found. Please install it: pip install yt-dlp")
            return []
        except Exception as e:
            print(f"Error fetching videos: {e}")
            return []
    
    def fetch_transcript_ytdlp(self, video_id: str, temp_dir: Path) -> Optional[tuple[str, dict]]:
        """
        Fetch transcript using yt-dlp's subtitle download capability.
        Returns tuple of (transcript_text, metadata) or None
        """
        video_url = f"https://www.youtube.com/watch?v={video_id}"
        temp_dir.mkdir(parents=True, exist_ok=True)
        
        # Clean up any existing files for this video
        for f in temp_dir.glob(f"{video_id}*"):
            f.unlink()
        
        cmd = [
            "yt-dlp",
            "--write-auto-sub",      # Write auto-generated subtitles
            "--write-sub",           # Write manual subtitles too
            "--sub-lang", "en",      # English
            "--sub-format", "vtt/srt/best",  # Prefer these formats
            "--skip-download",       # Don't download video
            "--write-info-json",     # Get metadata
            "-o", str(temp_dir / f"{video_id}.%(ext)s"),
            video_url
        ]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', timeout=120)
            
            # Look for subtitle file
            sub_file = None
            for ext in ['.en.vtt', '.en.srt', '.vtt', '.srt']:
                candidate = temp_dir / f"{video_id}{ext}"
                if candidate.exists():
                    sub_file = candidate
                    break
            
            # Also check for auto-generated format
            for f in temp_dir.glob(f"{video_id}*.vtt"):
                sub_file = f
                break
            for f in temp_dir.glob(f"{video_id}*.srt"):
                if sub_file is None:
                    sub_file = f
                    break
            
            # Get metadata
            metadata = {}
            info_file = temp_dir / f"{video_id}.info.json"
            if info_file.exists():
                with open(info_file, 'r', encoding='utf-8') as f:
                    metadata = json.load(f)
                info_file.unlink()  # Clean up
            
            if sub_file and sub_file.exists():
                transcript_text = self.parse_subtitle_file(sub_file)
                sub_file.unlink()  # Clean up
                return transcript_text, metadata
            else:
                # Check stderr for why subtitles weren't found
                if "no subtitles" in result.stderr.lower() or "subtitles are disabled" in result.stderr.lower():
                    print(f"  No subtitles available for: {video_id}")
                else:
                    print(f"  Could not get subtitles for: {video_id}")
                return None
                
        except subprocess.TimeoutExpired:
            print(f"  Timeout fetching: {video_id}")
            return None
        except Exception as e:
            print(f"  Error: {video_id}: {str(e)[:50]}")
            return None
    
    def parse_subtitle_file(self, filepath: Path) -> str:
        """Parse VTT or SRT subtitle file into timestamped text."""
        content = filepath.read_text(encoding='utf-8')
        lines = []
        
        if filepath.suffix == '.vtt':
            # Parse VTT format
            in_cue = False
            current_time = None
            
            for line in content.split('\n'):
                line = line.strip()
                
                # Skip header and empty lines
                if line.startswith('WEBVTT') or line.startswith('Kind:') or line.startswith('Language:'):
                    continue
                    
                # Timestamp line (e.g., "00:00:01.000 --> 00:00:04.000")
                if '-->' in line:
                    time_match = re.match(r'(\d{2}):(\d{2}):(\d{2})', line)
                    if time_match:
                        h, m, s = time_match.groups()
                        current_time = f"[{h}:{m}:{s}]"
                    in_cue = True
                    continue
                
                # Text line
                if in_cue and line and not line.startswith('<'):
                    # Remove VTT formatting tags
                    clean_line = re.sub(r'<[^>]+>', '', line)
                    clean_line = re.sub(r'&nbsp;', ' ', clean_line)
                    if clean_line.strip():
                        if current_time:
                            lines.append(f"{current_time} {clean_line}")
                            current_time = None
                        else:
                            lines.append(clean_line)
                
                if not line:
                    in_cue = False
                    
        elif filepath.suffix == '.srt':
            # Parse SRT format
            current_time = None
            
            for line in content.split('\n'):
                line = line.strip()
                
                # Timestamp line (e.g., "00:00:01,000 --> 00:00:04,000")
                if '-->' in line:
                    time_match = re.match(r'(\d{2}):(\d{2}):(\d{2})', line)
                    if time_match:
                        h, m, s = time_match.groups()
                        current_time = f"[{h}:{m}:{s}]"
                    continue
                
                # Skip sequence numbers
                if line.isdigit():
                    continue
                
                # Text line
                if line:
                    if current_time:
                        lines.append(f"{current_time} {line}")
                        current_time = None
                    else:
                        lines.append(line)
        
        return '\n'.join(lines)
    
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
            if metadata.get('upload_date'):
                content_lines.append(f"Upload Date: {metadata.get('upload_date')}")
            if metadata.get('duration_string'):
                content_lines.append(f"Duration: {metadata.get('duration_string')}")
            if metadata.get('was_live'):
                content_lines.append("Type: Live Stream (Archived)")
            if metadata.get('channel'):
                content_lines.append(f"Channel: {metadata.get('channel')}")
        
        content_lines.append("")
        content_lines.append("=" * 80)
        content_lines.append("TRANSCRIPT")
        content_lines.append("=" * 80)
        content_lines.append("")
        content_lines.append(transcript_text)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write('\n'.join(content_lines))
        
        print(f"  ✓ Saved: {filename[:60]}...")
        return filepath
    
    def process_channel(self, channel_url: str, creator_name: str, 
                       max_videos: int = 50, 
                       date_before: str = None, date_after: str = None,
                       delay_between_videos: float = 1.0):
        """Process all videos from a channel."""
        print(f"\n{'='*60}")
        print(f"Processing: {creator_name}")
        print(f"URL: {channel_url}")
        print(f"{'='*60}\n")
        
        videos = self.get_channel_videos_yt_dlp(
            channel_url, max_videos, 
            date_before=date_before, 
            date_after=date_after
        )
        
        if not videos:
            print("No videos found!")
            return
        
        # Temp directory for subtitle downloads
        temp_dir = self.output_base_dir / ".temp"
        
        successful = 0
        failed = 0
        
        for i, video in enumerate(videos, 1):
            video_id = video['video_id']
            title = video['title']
            
            print(f"\n[{i}/{len(videos)}] {title[:55]}...")
            
            result = self.fetch_transcript_ytdlp(video_id, temp_dir)
            
            if result:
                transcript_text, metadata = result
                if not metadata.get('title'):
                    metadata['title'] = title
                self.save_transcript(creator_name, title, video_id, transcript_text, metadata)
                successful += 1
            else:
                failed += 1
            
            # Small delay to avoid rate limiting
            if delay_between_videos > 0:
                time.sleep(delay_between_videos)
        
        # Clean up temp directory
        try:
            if temp_dir.exists():
                for f in temp_dir.iterdir():
                    f.unlink()
                temp_dir.rmdir()
        except:
            pass
        
        print(f"\n{'='*60}")
        print(f"✓ {creator_name}: {successful}/{len(videos)} transcripts saved")
        print(f"  Location: {self.output_base_dir / self.sanitize_filename(creator_name)}")
        print(f"{'='*60}\n")


# ============================================================================
# CHANNEL CONFIGURATION
# ============================================================================

CHANNELS = [
    # Ian Carroll - Videos and Streams
    {
        "url": "https://www.youtube.com/@Iancarrollshow/videos",
        "name": "Ian Carroll",
        "max_videos": 50
    },
    {
        "url": "https://www.youtube.com/@Iancarrollshow/streams",
        "name": "Ian Carroll",
        "max_videos": 50
    },
    
    # Tucker Carlson
    {
        "url": "https://www.youtube.com/@TuckerCarlson",
        "name": "Tucker Carlson",
        "max_videos": 50
    },
    
    # Coach Colin
    {
        "url": "https://www.youtube.com/@coachcolin",
        "name": "Coach Colin",
        "max_videos": 50
    },
    
    # Shawn Ryan Show
    {
        "url": "https://www.youtube.com/@ShawnRyanShow",
        "name": "Shawn Ryan Show",
        "max_videos": 50
    },
    
    # Wolves and Finance
    {
        "url": "https://www.youtube.com/@WolvesAndFinance",
        "name": "Wolves and Finance",
        "max_videos": 50
    },
    
    # White House
    {
        "url": "https://www.youtube.com/@WhiteHouse",
        "name": "White House",
        "max_videos": 50
    },
    
    # =========================================================================
    # CHARLIE KIRK - SPECIAL HANDLING (Split by date: September 10, 2025)
    # =========================================================================
    
    # Post September 10, 2025 content
    {
        "url": "https://www.youtube.com/@RealCharlieKirk",
        "name": "Post-CK-YouTube",
        "max_videos": 50,
        "date_after": "20250910"
    },
    
    # Pre September 10, 2025 content (6 months before)
    {
        "url": "https://www.youtube.com/@RealCharlieKirk",
        "name": "The-Real-Charlie-Kirk-YT-Channel",
        "max_videos": 100,
        "date_before": "20250909",
        "date_after": "20250310"
    },
]


def main():
    """Main entry point - process all channels."""
    print("\n" + "=" * 70)
    print("UNDERSTANDING COMMUNITY - TRANSCRIPT FETCHER (yt-dlp method)")
    print("=" * 70)
    print(f"Starting at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Channels to process: {len(CHANNELS)}")
    print("Using yt-dlp for subtitle extraction (more robust against rate limits)")
    print("=" * 70 + "\n")
    
    fetcher = YouTubeTranscriptFetcher(output_base_dir="assets")
    
    for i, channel in enumerate(CHANNELS, 1):
        print(f"\n[Channel {i}/{len(CHANNELS)}]")
        
        fetcher.process_channel(
            channel_url=channel["url"],
            creator_name=channel["name"],
            max_videos=channel.get("max_videos", 50),
            date_before=channel.get("date_before"),
            date_after=channel.get("date_after"),
            delay_between_videos=1.5  # 1.5 second delay between videos
        )
    
    print("\n" + "=" * 70)
    print("ALL CHANNELS COMPLETE")
    print(f"Finished at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
