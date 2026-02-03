"""Export utilities for transcriptions."""
import json
from datetime import datetime


def format_time_srt(seconds):
    """Convert seconds to SRT timestamp format (HH:MM:SS,mmm)."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds % 1) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def export_to_txt(segments, include_timestamps=True):
    """Export transcription to plain text.
    
    Args:
        segments: List of segment dictionaries
        include_timestamps: Include timestamps in output
        
    Returns:
        Plain text string
    """
    lines = []
    
    if include_timestamps:
        for segment in segments:
            # Support both 'start'/'end' and 'start_time'/'end_time' keys
            start = segment.get('start_time', segment.get('start', 0))
            end = segment.get('end_time', segment.get('end', 0))
            timestamp = f"[{start:.2f}s - {end:.2f}s]"
            lines.append(f"{timestamp} {segment['text']}")
    else:
        lines = [segment['text'] for segment in segments]
    
    return '\n'.join(lines)


def export_to_json(segments, video_id=None):
    """Export transcription to JSON format.
    
    Args:
        segments: List of segment dictionaries
        video_id: Optional video identifier
        
    Returns:
        JSON string
    """
    data = {
        'video_id': video_id,
        'export_date': datetime.now().isoformat(),
        'segment_count': len(segments),
        'segments': segments
    }
    
    return json.dumps(data, ensure_ascii=False, indent=2)


def export_to_srt(segments):
    """Export transcription to SRT subtitle format.
    
    Args:
        segments: List of segment dictionaries
        
    Returns:
        SRT formatted string
    """
    lines = []
    
    for i, segment in enumerate(segments, 1):
        # Support both 'start'/'end' and 'start_time'/'end_time' keys
        start = segment.get('start_time', segment.get('start', 0))
        end = segment.get('end_time', segment.get('end', 0))
        
        # Subtitle number
        lines.append(str(i))
        
        # Timestamps
        start_str = format_time_srt(start)
        end_str = format_time_srt(end)
        lines.append(f"{start_str} --> {end_str}")
        
        # Text
        lines.append(segment['text'])
        
        # Empty line between subtitles
        lines.append('')
    
    return '\n'.join(lines)


def export_to_vtt(segments):
    """Export transcription to WebVTT subtitle format.
    
    Args:
        segments: List of segment dictionaries
        
    Returns:
        VTT formatted string
    """
    lines = ['WEBVTT', '']
    
    for segment in segments:
        # Support both 'start'/'end' and 'start_time'/'end_time' keys
        start = segment.get('start_time', segment.get('start', 0))
        end = segment.get('end_time', segment.get('end', 0))
        
        # VTT uses dots instead of commas for milliseconds
        start_str = format_time_srt(start).replace(',', '.')
        end_str = format_time_srt(end).replace(',', '.')
        
        lines.append(f"{start_str} --> {end_str}")
        lines.append(segment['text'])
        lines.append('')
    
    return '\n'.join(lines)
