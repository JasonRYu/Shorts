from youtube_transcript_api import YouTubeTranscriptApi

def format_timestamp(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

def get_transcript_as_srt(video_id, output_path):
    print(f"Fetching transcript for {video_id}...")
    
    try:
        # Use new API style - instance based
        api = YouTubeTranscriptApi()
        transcript = api.fetch(video_id, languages=['en'])
        
        with open(output_path, "w", encoding="utf-8") as f:
            for i, entry in enumerate(transcript, 1):
                start = entry.start
                duration = entry.duration
                end = start + duration
                text = entry.text.replace('\n', ' ')
                
                start_ts = format_timestamp(start)
                end_ts = format_timestamp(end)
                
                f.write(f"{i}\n")
                f.write(f"{start_ts} --> {end_ts}\n")
                f.write(f"{text}\n\n")
                
                print(f"[{start_ts} --> {end_ts}] {text}")
        
        print(f"\nSRT saved to {output_path}")
        return True
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    video_id = "J6_nNjy3al8"
    output_path = "output/AI_2026.srt"
    get_transcript_as_srt(video_id, output_path)
