from faster_whisper import WhisperModel
import os

def format_timestamp(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

def transcribe_to_srt(video_path, output_path):
    print(f"Loading model...")
    model = WhisperModel("small", device="cpu", compute_type="int8")
    
    print(f"Transcribing {video_path}...")
    segments, info = model.transcribe(video_path, language="en")
    
    print(f"Detected language: {info.language} (probability: {info.language_probability:.2f})")
    
    with open(output_path, "w", encoding="utf-8") as f:
        for i, segment in enumerate(segments, 1):
            start = format_timestamp(segment.start)
            end = format_timestamp(segment.end)
            text = segment.text.strip()
            f.write(f"{i}\n")
            f.write(f"{start} --> {end}\n")
            f.write(f"{text}\n\n")
            print(f"[{start} --> {end}] {text}")
    
    print(f"\nSRT saved to {output_path}")

if __name__ == "__main__":
    video_path = "output/AI_2026.mp4"
    output_path = "output/AI_2026.srt"
    transcribe_to_srt(video_path, output_path)

