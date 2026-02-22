"""
YouTube Transcript Fetcher
Pulls transcripts from YouTube channels, including live stream archives.
"""

import os
import json
import subprocess
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

try:
    from youtube_transcript_api import YouTubeTranscriptApi, FetchedTranscript
    from youtube_transcript_api.proxies import WebshareProxyConfig
except ImportError:
    print("Please install youtube-transcript-api: pip install youtube-transcript-api")
    exit(1)


class YouTubeTranscriptFetcher:
    def __init__(self, output_base_dir: str = "assets"):
        self.output_base_dir = Path(output_base_dir)
        self.transcript_api = YouTubeTranscriptApi()
        
    def sanitize_filename(self, name: str) -> str:
        """Remove invalid characters from filename."""
        # Remove or replace invalid characters
        sanitized = re.sub(r'[<>:"/\\|?*]', '', name)
        sanitized = sanitized.strip()
        # Limit length
        return sanitized[:100] if len(sanitized) > 100 else sanitized
    
    def get_channel_videos_yt_dlp(self, channel_url: str, max_videos: int = 50) -> list[dict]:
        """
        Use yt-dlp to get video metadata from a channel.
        This doesn't require an API key.
        """
        print(f"Fetching video list from: {channel_url}")
        
        cmd = [
            "yt-dlp",
            "--flat-playlist",
            "--dump-json",
            "--no-download",
            f"--playlist-end={max_videos}",
            channel_url
        ]
        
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
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
            if result.stdout:
                return json.loads(result.stdout)
        except Exception as e:
            print(f"Error getting metadata for {video_id}: {e}")
        
        return {}
    
    def fetch_transcript(self, video_id: str) -> Optional[list]:
        """Fetch transcript for a single video."""
        try:
            # New API: use .fetch() on an instance
            transcript = self.transcript_api.fetch(video_id, languages=['en'])
            # Convert to list of dicts
            return [{'text': snippet.text, 'start': snippet.start, 'duration': snippet.duration} 
                    for snippet in transcript]
        except Exception as e:
            # Try without language filter
            try:
                transcript = self.transcript_api.fetch(video_id)
                return [{'text': snippet.text, 'start': snippet.start, 'duration': snippet.duration} 
                        for snippet in transcript]
            except Exception as e2:
                error_msg = str(e2).lower()
                if "disabled" in error_msg:
                    print(f"  Transcripts are disabled for video: {video_id}")
                elif "no transcript" in error_msg:
                    print(f"  No transcript found for video: {video_id}")
                else:
                    print(f"  Error fetching transcript for {video_id}: {e2}")
        
        return None
    
    def format_transcript(self, transcript_data: list, include_timestamps: bool = True) -> str:
        """Format transcript data into readable text."""
        lines = []
        
        for entry in transcript_data:
            text = entry.get('text', '').strip()
            
            if include_timestamps:
                start = entry.get('start', 0)
                # Convert seconds to HH:MM:SS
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
        # Create creator directory
        creator_dir = self.output_base_dir / self.sanitize_filename(creator_name)
        creator_dir.mkdir(parents=True, exist_ok=True)
        
        # Create filename
        safe_title = self.sanitize_filename(video_title)
        filename = f"{safe_title}_{video_id}.txt"
        filepath = creator_dir / filename
        
        # Build content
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
        
        # Write file
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write('\n'.join(content_lines))
        
        print(f"  Saved: {filepath}")
        return filepath
    
    def process_channel(self, channel_url: str, creator_name: str, 
                       max_videos: int = 50, include_timestamps: bool = True):
        """
        Process all videos from a channel.
        
        Args:
            channel_url: URL to the channel or playlist (e.g., .../streams for live archives)
            creator_name: Name to use for the output folder
            max_videos: Maximum number of videos to process
            include_timestamps: Whether to include timestamps in transcripts
        """
        print(f"\n{'='*60}")
        print(f"Processing channel: {creator_name}")
        print(f"URL: {channel_url}")
        print(f"{'='*60}\n")
        
        # Get video list
        videos = self.get_channel_videos_yt_dlp(channel_url, max_videos)
        
        if not videos:
            print("No videos found!")
            return
        
        successful = 0
        failed = 0
        
        for i, video in enumerate(videos, 1):
            video_id = video['video_id']
            title = video['title']
            
            print(f"\n[{i}/{len(videos)}] Processing: {title[:60]}...")
            
            # Get metadata
            metadata = self.get_video_metadata(video_id)
            
            # Fetch transcript
            transcript = self.fetch_transcript(video_id)
            
            if transcript:
                # Format and save
                formatted = self.format_transcript(transcript, include_timestamps)
                self.save_transcript(creator_name, title, video_id, formatted, metadata)
                successful += 1
            else:
                failed += 1
        
        print(f"\n{'='*60}")
        print(f"Complete! Successfully downloaded: {successful}/{len(videos)} transcripts")
        print(f"Failed/No transcript available: {failed}")
        print(f"Output directory: {self.output_base_dir / self.sanitize_filename(creator_name)}")
        print(f"{'='*60}\n")


def main():
    """Main entry point."""
    # Configuration
    CHANNEL_URL = "https://www.youtube.com/@RealCandaceO/streams"
    CREATOR_NAME = "Candace Owens"
    MAX_VIDEOS = 50  # Adjust as needed
    
    # Initialize fetcher
    fetcher = YouTubeTranscriptFetcher(output_base_dir="assets")
    
    # Process the channel
    fetcher.process_channel(
        channel_url=CHANNEL_URL,
        creator_name=CREATOR_NAME,
        max_videos=MAX_VIDEOS,
        include_timestamps=True
    )


if __name__ == "__main__":
    main()
