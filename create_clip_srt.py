import re

def parse_timestamp(ts):
    """Convert SRT timestamp to seconds"""
    h, m, s = ts.replace(',', '.').split(':')
    return float(h) * 3600 + float(m) * 60 + float(s)

def format_timestamp(seconds):
    """Convert seconds to SRT timestamp"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds - int(seconds)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def extract_clip_srt(input_srt, output_srt, start_time, duration):
    """Extract subtitles for a clip with time offset"""
    with open(input_srt, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Parse SRT entries
    pattern = r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.+?)(?=\n\n|\Z)'
    matches = re.findall(pattern, content, re.DOTALL)
    
    start_sec = parse_timestamp(start_time.replace(',', '.'))
    end_sec = start_sec + duration
    
    new_entries = []
    idx = 1
    
    for _, start, end, text in matches:
        s = parse_timestamp(start)
        e = parse_timestamp(end)
        
        # Check if this entry overlaps with our clip
        if e > start_sec and s < end_sec:
            # Adjust times relative to clip start
            new_start = max(0, s - start_sec)
            new_end = min(duration, e - start_sec)
            
            new_entries.append(f"{idx}\n{format_timestamp(new_start)} --> {format_timestamp(new_end)}\n{text.strip()}\n")
            idx += 1
    
    with open(output_srt, 'w', encoding='utf-8') as f:
        f.write('\n'.join(new_entries))
    
    print(f"Created {output_srt} with {idx-1} entries")

# Create SRT files for each clip
clips = [
    ("00:00:28,000", 46, "shorts_final/clip_1.srt"),
    ("00:06:21,000", 53, "shorts_final/clip_2.srt"),
    ("00:09:30,000", 52, "shorts_final/clip_3.srt"),
]

for start, duration, output in clips:
    extract_clip_srt("output/AI_2026.srt", output, start, duration)

print("\nAll clip SRT files created!")

