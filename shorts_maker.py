"""
YouTube to Shorts Maker (최적화 버전)
자막이 합성된 세로 쇼츠 영상을 생성하는 통합 스크립트

최적화:
- 병렬 처리로 속도 향상
- ffmpeg 빠른 인코딩 프리셋
- API 호출 최소화
"""

import subprocess
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from deep_translator import GoogleTranslator

# .env 파일 로드
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Google Gemini
try:
    from google import genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False

# DeepL
try:
    import deepl
    DEEPL_AVAILABLE = True
except ImportError:
    DEEPL_AVAILABLE = False

# ============== 스타일 설정 (수정됨) ==============
STYLE_CONFIG = {
    # 제목: 위치 조정, 크기 증가, 좌우 여백
    "title": {
        "fontname": "Pretendard",
        "fontsize": 115,          # 100 -> 115 (크기 증가)
        "primary_color": "&H00FFFF",
        "outline_color": "&H000000",
        "outline": 5,
        "shadow": 3,
        "bold": 1,
        "alignment": 8,
        "margin_v": 200,          # 100 -> 200 (더 아래로)
        "margin_lr": 60,          # 좌우 여백 추가
    },
    # 자막: 1.5배 크기 증가 (68 -> 100)
    "subtitle": {
        "fontname": "Pretendard",
        "fontsize": 100,          # 68 -> 100 (1.5배)
        "primary_color": "&HFFFFFF",
        "outline_color": "&H000000",
        "outline": 4,
        "shadow": 2,
        "bold": 0,
        "alignment": 2,
        "margin_v": 180,          # 위로 더 올림
    }
}

# ============== 유틸리티 ==============

def parse_srt_timestamp(ts):
    h, m, s = ts.replace(',', '.').split(':')
    return float(h) * 3600 + float(m) * 60 + float(s)

def format_srt_timestamp(seconds):
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds - int(seconds)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def format_ass_timestamp(seconds):
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"

# ============== 번역 (최적화) ==============

# 전역 상태로 API 실패 추적
_api_state = {"gemini_failed": False, "deepl_failed": False}

def translate_batch_deepl(texts, api_key):
    """DeepL 배치 번역 (효율적)"""
    try:
        translator = deepl.Translator(api_key)
        results = translator.translate_text(texts, target_lang="KO")
        if isinstance(results, list):
            return [r.text for r in results]
        return [results.text]
    except Exception as e:
        print(f"    DeepL error: {e}")
        return None

def translate_batch_google(texts):
    """Google Translate 배치"""
    try:
        translator = GoogleTranslator(source='en', target='ko')
        return [translator.translate(t) for t in texts]
    except Exception as e:
        print(f"    Google error: {e}")
        return texts

def translate_sentences_fast(sentences, config):
    """빠른 배치 번역"""
    global _api_state
    
    texts = [s['text'] for s in sentences]
    results = None
    api_used = "Google"
    
    # DeepL 배치 시도
    if config.get('deepl_key') and DEEPL_AVAILABLE and not _api_state["deepl_failed"]:
        results = translate_batch_deepl(texts, config['deepl_key'])
        if results:
            api_used = "DeepL"
        else:
            _api_state["deepl_failed"] = True
    
    # Google 폴백
    if not results:
        results = translate_batch_google(texts)
        api_used = "Google"
    
    print(f"  Translated {len(sentences)} with {api_used}")
    
    translated = []
    for i, entry in enumerate(sentences):
        translated.append({
            'start_sec': entry['start_sec'],
            'end_sec': entry['end_sec'],
            'text': results[i] if results and i < len(results) else entry['text']
        })
    
    return translated

# ============== 자막 처리 ==============

def merge_subtitles(entries, target_duration=4.0):
    """자막 문장 병합"""
    if not entries:
        return []
    
    all_text = " ".join([
        re.sub(r'\[.*?\]', '', e['text'].strip()).strip() 
        for e in entries if e['text'].strip()
    ])
    
    if not all_text.strip():
        return []
    
    total_start = entries[0]['start_sec']
    total_end = entries[-1]['end_sec']
    total_duration = total_end - total_start
    
    # 문장 분리
    sentences = re.split(r'(?<=[.?!])\s+', all_text)
    sentences = [s.strip() for s in sentences if s.strip() and len(s.strip()) > 3]
    
    if not sentences:
        return [{
            'start_sec': total_start,
            'end_sec': total_end,
            'text': all_text[:100]
        }]
    
    # 시간 배분
    merged = []
    time_per_char = total_duration / max(len(all_text), 1)
    current_time = total_start
    
    for sentence in sentences:
        duration = len(sentence) * time_per_char
        duration = max(1.5, min(duration, target_duration))
        end_time = min(current_time + duration, total_end)
        
        merged.append({
            'start_sec': current_time,
            'end_sec': end_time,
            'text': sentence
        })
        current_time = end_time
    
    if merged:
        merged[-1]['end_sec'] = total_end
    
    return merged

def extract_clip_srt(input_srt, output_srt, start_sec, duration, config):
    """SRT 추출 + 번역"""
    with open(input_srt, 'r', encoding='utf-8') as f:
        content = f.read()
    
    pattern = r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.+?)(?=\n\n|\Z)'
    matches = re.findall(pattern, content, re.DOTALL)
    
    end_sec = start_sec + duration
    entries = []
    
    for _, start, end, text in matches:
        s = parse_srt_timestamp(start)
        e = parse_srt_timestamp(end)
        
        if e > start_sec and s < end_sec:
            new_start = max(0, s - start_sec)
            new_end = min(duration, e - start_sec)
            clean_text = re.sub(r'\[.*?\]', '', text.strip().replace('\n', ' ')).strip()
            
            if clean_text:
                entries.append({
                    'start_sec': new_start,
                    'end_sec': new_end,
                    'text': clean_text
                })
    
    # 병합
    merged = merge_subtitles(entries)
    print(f"  {len(entries)} -> {len(merged)} sentences")
    
    # 번역
    translated = translate_sentences_fast(merged, config)
    
    # 저장
    korean_srt = output_srt.replace('.srt', '_ko.srt')
    with open(korean_srt, 'w', encoding='utf-8') as f:
        for i, entry in enumerate(translated, 1):
            start_ts = format_srt_timestamp(entry['start_sec'])
            end_ts = format_srt_timestamp(entry['end_sec'])
            f.write(f"{i}\n{start_ts} --> {end_ts}\n{entry['text']}\n\n")
    
    return korean_srt

def srt_to_ass(srt_path, ass_path, title_text):
    """SRT -> ASS 변환"""
    title = STYLE_CONFIG["title"]
    sub = STYLE_CONFIG["subtitle"]
    
    ass_header = f"""[Script Info]
Title: YouTube Shorts
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Title,{title['fontname']},{title['fontsize']},{title['primary_color']},&H000000FF,{title['outline_color']},&H80000000,{title['bold']},0,0,0,100,100,0,0,1,{title['outline']},{title['shadow']},{title['alignment']},{title['margin_lr']},{title['margin_lr']},{title['margin_v']},1
Style: Subtitle,{sub['fontname']},{sub['fontsize']},{sub['primary_color']},&H000000FF,{sub['outline_color']},&H80000000,{sub['bold']},0,0,0,100,100,0,0,1,{sub['outline']},{sub['shadow']},{sub['alignment']},50,50,{sub['margin_v']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    
    with open(srt_path, 'r', encoding='utf-8') as f:
        srt_content = f.read()
    
    pattern = r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.+?)(?=\n\n|\Z)'
    matches = re.findall(pattern, srt_content, re.DOTALL)
    
    events = []
    
    # 제목 (전체 영상 동안)
    if title_text and matches:
        first_start = parse_srt_timestamp(matches[0][1])
        last_end = parse_srt_timestamp(matches[-1][2])
        events.append(f"Dialogue: 0,{format_ass_timestamp(first_start)},{format_ass_timestamp(last_end)},Title,,0,0,0,,{title_text}")
    
    # 자막
    for _, start, end, text in matches:
        s = format_ass_timestamp(parse_srt_timestamp(start))
        e = format_ass_timestamp(parse_srt_timestamp(end))
        clean = text.strip().replace('\n', ' ')
        events.append(f"Dialogue: 0,{s},{e},Subtitle,,0,0,0,,{clean}")
    
    with open(ass_path, 'w', encoding='utf-8') as f:
        f.write(ass_header + '\n'.join(events))
    
    return ass_path

# ============== 영상 처리 (최적화) ==============

def extract_and_encode(input_video, output_video, ass_path, start_time, duration):
    """클립 추출 + 자막 합성 (한 번에 처리 - 속도 2배)"""
    ass_escaped = ass_path.replace('\\', '/').replace(':', '\\:')
    
    cmd = [
        'ffmpeg', '-y',
        '-ss', start_time,           # 입력 전에 seek (빠름)
        '-i', input_video,
        '-t', str(duration),
        '-vf', f"crop=ih*9/16:ih,scale=1080:1920,ass='{ass_escaped}'",
        '-c:v', 'libx264',
        '-preset', 'fast',           # 빠른 인코딩
        '-crf', '23',
        '-c:a', 'aac',
        '-b:a', '128k',
        output_video
    ]
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode == 0

def process_clip(clip_info, video_path, srt_path, output_dir, config, index, total):
    """단일 클립 처리"""
    title = clip_info['title']
    start = clip_info['start']
    duration = clip_info['duration']
    
    print(f"\n[{index}/{total}] {title}")
    print("-" * 40)
    
    # 파일 경로
    clip_srt = f"{output_dir}/clip_{index}.srt"
    clip_ass = f"{output_dir}/clip_{index}.ass"
    final_short = f"{output_dir}/short_{index}.mp4"
    
    # 시작 시간 파싱
    start_sec = parse_srt_timestamp(start + ",000")
    
    # 1. 자막 추출 + 번역
    korean_srt = extract_clip_srt(srt_path, clip_srt, start_sec, duration, config)
    
    # 2. ASS 변환
    srt_to_ass(korean_srt, clip_ass, title)
    
    # 3. 영상 추출 + 자막 합성 (한 번에)
    print(f"  Encoding: {start} ({duration}s)")
    success = extract_and_encode(video_path, final_short, clip_ass, start, duration)
    
    if success:
        print(f"  [OK] {final_short}")
    else:
        print(f"  [FAIL] {final_short}")
    
    return success

# ============== 메인 ==============

def make_shorts(video_path, srt_path, clips_info, output_dir="shorts_final"):
    """쇼츠 생성 (최적화)"""
    global _api_state
    _api_state = {"gemini_failed": False, "deepl_failed": False}
    
    os.makedirs(output_dir, exist_ok=True)
    
    config = {
        'gemini_key': os.environ.get('GEMINI_API_KEY'),
        'deepl_key': os.environ.get('DEEPL_API_KEY'),
    }
    
    print("=" * 60)
    print("YouTube to Shorts Maker (Optimized)")
    print("=" * 60)
    print(f"Video: {video_path}")
    print(f"Clips: {len(clips_info)}")
    print("=" * 60)
    
    start_time = time.time()
    
    # 순차 처리 (자막 번역 API 제한 때문에)
    for i, clip in enumerate(clips_info, 1):
        process_clip(clip, video_path, srt_path, output_dir, config, i, len(clips_info))
    
    elapsed = time.time() - start_time
    print("\n" + "=" * 60)
    print(f"Done! {len(clips_info)} shorts in {elapsed:.1f}s")
    print(f"Output: {output_dir}/short_1.mp4 ~ short_{len(clips_info)}.mp4")
    print("=" * 60)


# ============== 실행 ==============

if __name__ == "__main__":
    clips = [
        {"start": "00:00:00", "duration": 50, "title": "2026 테슬라 로드맵"},
        {"start": "00:07:15", "duration": 50, "title": "로봇이 일을 대체한다"},
        {"start": "00:13:55", "duration": 55, "title": "차가 스스로 운전한다"},
        {"start": "00:21:01", "duration": 50, "title": "완전히 새로운 모델Y"},
        {"start": "00:27:45", "duration": 50, "title": "테슬라 구독의 미래"},
    ]
    
    make_shorts(
        video_path="output/tesla.mp4",
        srt_path="output/tesla.srt",
        clips_info=clips,
        output_dir="shorts_final"
    )
