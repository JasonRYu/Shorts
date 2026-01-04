"""YouTube에서 자막 가져오기"""
from youtube_transcript_api import YouTubeTranscriptApi

video_id = 'qgBKgBX2upQ'

try:
    # 새 API 사용
    ytt_api = YouTubeTranscriptApi()
    transcript_list = ytt_api.list(video_id)
    transcript = None
    target_lang = None
    
    # 영어 자막 우선
    for t in transcript_list:
        if t.language_code.startswith('en'):
            target_lang = t.language_code
            print(f'Found: {t.language} ({t.language_code})')
            break
    
    if not target_lang:
        # 첫 번째 자막 사용
        target_lang = transcript_list[0].language_code
        print(f'Using: {transcript_list[0].language}')
    
    # fetch with video_id and language
    transcript = ytt_api.fetch(video_id, languages=[target_lang])
    
    # SRT 형식으로 저장
    def format_time(seconds):
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        ms = int((seconds - int(seconds)) * 1000)
        return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'
    
    with open('output/tesla.srt', 'w', encoding='utf-8') as f:
        for i, entry in enumerate(transcript.snippets, 1):
            start = entry.start
            end = start + entry.duration
            text = entry.text.replace('\n', ' ')
            f.write(f"{i}\n{format_time(start)} --> {format_time(end)}\n{text}\n\n")
    
    print(f'Saved: output/tesla.srt ({len(transcript.snippets)} entries)')
    
    # 영상 길이 확인
    if transcript.snippets:
        last = transcript.snippets[-1]
        total_sec = last.start + last.duration
        print(f'Video duration: {int(total_sec//60)}m {int(total_sec%60)}s')
        
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f'Error: {e}')

