# Understanding Community - Project Scope

## Overview
A research project to collect and analyze YouTube transcripts from various content creators for community understanding and research purposes.

---

## Content Creators & Channels

### Currently Active (50 videos each unless noted)

| Creator | Channel URL | Folder Name | Notes |
|---------|-------------|-------------|-------|
| Candace Owens | @RealCandaceO/streams | `Candace Owens` | ✅ Complete |
| Ian Carroll | @Iancarrollshow/videos | `Ian Carroll` | Videos |
| Ian Carroll | @Iancarrollshow/streams | `Ian Carroll` | Live streams (same folder) |
| Tucker Carlson | @TuckerCarlson | `Tucker Carlson` | All content |
| Coach Colin | @coachcolin | `Coach Colin` | All content |
| Shawn Ryan | @ShawnRyanShow | `Shawn Ryan Show` | All content |
| Wolves and Finance | @WolvesAndFinance | `Wolves and Finance` | All content |
| White House | @WhiteHouse | `White House` | Official channel |
| **Charlie Kirk** | @RealCharlieKirk | **SPECIAL** | See below |

---

## Special Handling: Charlie Kirk Channel

⚠️ **CRITICAL DATE: September 10th, 2025**

The Charlie Kirk channel requires separation based on upload date:

| Date Range | Folder Name | Description |
|------------|-------------|-------------|
| Before Sept 10, 2025 | `The-Real-Charlie-Kirk-YT-Channel` | 6 months prior (March 10, 2025 - Sept 9, 2025) |
| After Sept 10, 2025 | `Post-CK-YouTube` | Sept 10, 2025 onwards |

**Reason:** Content/context changed significantly after September 10th, 2025. These must be analyzed separately.

---

## Future Expansion Plans

### Phase 2 Goals
- [ ] Extend all channels back to **January 2024** (at minimum 1 year of content)
- [ ] Increase video count beyond 50 per channel
- [ ] Add additional creators as needed

### Channels to Expand (Future)
| Channel | Current | Target | Priority |
|---------|---------|--------|----------|
| All channels | 50 videos | 1 year+ | Medium |
| Charlie Kirk | Date-separated | Full history | High |

---

## Technical Notes

### File Naming Convention
```
{sanitized_title}_{video_id}.txt
```

### Folder Structure
```
Understanding Community/
├── assets/
│   ├── Candace Owens/
│   ├── Ian Carroll/
│   ├── Tucker Carlson/
│   ├── Coach Colin/
│   ├── Shawn Ryan Show/
│   ├── Wolves and Finance/
│   ├── White House/
│   ├── The-Real-Charlie-Kirk-YT-Channel/   ← Pre-9/10/25
│   └── Post-CK-YouTube/                     ← Post-9/10/25
├── src/
│   └── transcript_fetcher.py
├── SCOPE.md
└── README.md
```

### Transcript Format
Each file contains:
- Title, Video ID, URL
- Download timestamp
- Upload date, Duration
- Live stream indicator (if applicable)
- Full timestamped transcript

---

## Run Commands

### Quick Run (All Channels) - Recommended
```powershell
cd "C:\Understanding Community"
.\venv\Scripts\Activate.ps1
python src/fetch_innertube.py
```
This uses the Android client API method which is most reliable.

### Resume After Interruption
The script automatically saves progress. Just run again and it will skip completed videos.

### Fresh Start (Ignore Progress)
```powershell
python src/fetch_innertube.py --fresh
```

### Alternative Methods (if rate limited)
```powershell
# Browser-like method
python src/fetch_browser_method.py

# Original API method  
python src/fetch_all_channels.py
```

---

## Rate Limiting Notes

YouTube may temporarily block requests if too many are made too quickly:
- The script has built-in delays (3+ seconds between requests)
- If rate limited (429 errors), script will pause automatically
- Rate limits typically clear after 15-30 minutes
- Using a VPN/different network can bypass rate limits

---

## Changelog

| Date | Action |
|------|--------|
| 2026-02-21 | Project created |
| 2026-02-21 | Added Candace Owens (50 streams) |
| 2026-02-21 | Added Ian Carroll, Tucker, Colin, Shawn Ryan, Wolves & Finance, White House, Charlie Kirk |

---

## Notes & Reminders

1. **Charlie Kirk separation is MANDATORY** - Never mix pre/post 9/10/25 content
2. **Rate limiting** - YouTube may throttle requests; run in batches if needed
3. **Some videos may not have transcripts** - Auto-captions must be enabled
4. **Future goal: January 2024** - Keep this in mind for Phase 2
