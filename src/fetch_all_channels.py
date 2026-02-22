"""
Fetch All Channels
Batch script to download transcripts from all configured YouTube channels.
"""

import os
import json
import subprocess
import re
from datetime import datetime, date
from pathlib import Path
from typing import Optional

try:
    from youtube_transcript_api import YouTubeTranscriptApi
except ImportError:
    print("Please install youtube-transcript-api: pip install youtube-transcript-api")
    exit(1)


class YouTubeTranscriptFetcher:
    def __init__(self, output_base_dir: str = "assets"):
        self.output_base_dir = Path(output_base_dir)
        self.transcript_api = YouTubeTranscriptApi()
        
    def sanitize_filename(self, name: str) -> str:
        """Remove invalid characters from filename."""
        sanitized = re.sub(r'[<>:"/\\|?*]', '', name)
        sanitized = sanitized.strip()
        return sanitized[:100] if len(sanitized) > 100 else sanitized
    
    def get_channel_videos_yt_dlp(self, channel_url: str, max_videos: int = 50, 
                                   date_before: str = None, date_after: str = None) -> list[dict]:
        """
        Use yt-dlp to get video metadata from a channel.
        
        Args:
            channel_url: URL to the channel
            max_videos: Maximum videos to fetch
            date_before: Only videos before this date (YYYYMMDD)
            date_after: Only videos after this date (YYYYMMDD)
        """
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
        
        # Add date filters if specified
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
    
    def get_video_metadata(self, video_id: str) -> dict:
        """Get detailed metadata for a single video."""
        cmd = [
            "yt-dlp",
            "--dump-json",
            "--no-download",
            f"https://www.youtube.com/watch?v={video_id}"
        ]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', timeout=60)
            if result.stdout:
                return json.loads(result.stdout)
        except subprocess.TimeoutExpired:
            print(f"  Timeout getting metadata for {video_id}")
        except Exception as e:
            print(f"  Error getting metadata for {video_id}: {e}")
        
        return {}
    
    def fetch_transcript(self, video_id: str) -> Optional[list]:
        """Fetch transcript for a single video."""
        try:
            transcript = self.transcript_api.fetch(video_id, languages=['en'])
            return [{'text': snippet.text, 'start': snippet.start, 'duration': snippet.duration} 
                    for snippet in transcript]
        except Exception as e:
            try:
                transcript = self.transcript_api.fetch(video_id)
                return [{'text': snippet.text, 'start': snippet.start, 'duration': snippet.duration} 
                        for snippet in transcript]
            except Exception as e2:
                error_msg = str(e2).lower()
                if "disabled" in error_msg:
                    print(f"  Transcripts disabled for: {video_id}")
                elif "no transcript" in error_msg:
                    print(f"  No transcript found: {video_id}")
                else:
                    print(f"  Error: {video_id}: {str(e2)[:50]}")
        
        return None
    
    def format_transcript(self, transcript_data: list, include_timestamps: bool = True) -> str:
        """Format transcript data into readable text."""
        lines = []
        
        for entry in transcript_data:
            text = entry.get('text', '').strip()
            
            if include_timestamps:
                start = entry.get('start', 0)
                hours = int(start // 3600)
                minutes = int((start % 3600) // 60)
                seconds = int(start % 60)
                timestamp = f"[{hours:02d}:{minutes:02d}:{seconds:02d}]"
                lines.append(f"{timestamp} {text}")
            else:
                lines.append(text)
        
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
                       max_videos: int = 50, include_timestamps: bool = True,
                       date_before: str = None, date_after: str = None):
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
        
        successful = 0
        failed = 0
        
        for i, video in enumerate(videos, 1):
            video_id = video['video_id']
            title = video['title']
            
            print(f"\n[{i}/{len(videos)}] {title[:55]}...")
            
            metadata = self.get_video_metadata(video_id)
            transcript = self.fetch_transcript(video_id)
            
            if transcript:
                formatted = self.format_transcript(transcript, include_timestamps)
                self.save_transcript(creator_name, title, video_id, formatted, metadata)
                successful += 1
            else:
                failed += 1
        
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
        "name": "Ian Carroll",  # Same folder - will add to existing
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
        "date_after": "20250910"  # After Sept 10, 2025
    },
    
    # Pre September 10, 2025 content (6 months before: March 10, 2025 to Sept 9, 2025)
    {
        "url": "https://www.youtube.com/@RealCharlieKirk",
        "name": "The-Real-Charlie-Kirk-YT-Channel",
        "max_videos": 100,  # Get more since it's a specific date range
        "date_before": "20250909",  # Before Sept 10, 2025
        "date_after": "20250310"    # After March 10, 2025 (6 months range)
    },
]


def main():
    """Main entry point - process all channels."""
    print("\n" + "=" * 70)
    print("UNDERSTANDING COMMUNITY - BATCH TRANSCRIPT FETCHER")
    print("=" * 70)
    print(f"Starting at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Channels to process: {len(CHANNELS)}")
    print("=" * 70 + "\n")
    
    fetcher = YouTubeTranscriptFetcher(output_base_dir="assets")
    
    for i, channel in enumerate(CHANNELS, 1):
        print(f"\n[Channel {i}/{len(CHANNELS)}]")
        
        fetcher.process_channel(
            channel_url=channel["url"],
            creator_name=channel["name"],
            max_videos=channel.get("max_videos", 50),
            include_timestamps=True,
            date_before=channel.get("date_before"),
            date_after=channel.get("date_after")
        )
    
    print("\n" + "=" * 70)
    print("ALL CHANNELS COMPLETE")
    print(f"Finished at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
