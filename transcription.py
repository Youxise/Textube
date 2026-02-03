"""YouTube download and Whisper transcription functions."""
from yt_dlp import YoutubeDL
import os
import logging
import config

logger = logging.getLogger(__name__)

def download_youtube_video(upload_folder, video_link):
    """Download YouTube video/audio using yt-dlp.
    
    Args:
        upload_folder: Directory to save downloaded file
        video_link: YouTube video URL
    
    Returns:
        Path to downloaded file
    
    Raises:
        Exception: If download fails
    """
    logger.info(f"Starting YouTube download: {video_link}")
    
    # Optimize: Download audio only for faster processing
    if config.YOUTUBE_DOWNLOAD_AUDIO_ONLY:
        format_string = 'bestaudio/best'
        logger.info("Optimisation: Téléchargement audio uniquement (plus rapide)")
    else:
        format_string = 'best[ext=mp4]'
    
    ydl_opts = {
        'format': format_string,
        'outtmpl': f'{upload_folder}/%(title)s.%(ext)s',
        'quiet': False,
        'no_warnings': False,
        # Convert to common audio format if needed
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }] if config.YOUTUBE_DOWNLOAD_AUDIO_ONLY else [],
    }
    
    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(video_link, download=True)
            
            # Handle audio-only downloads (extension changes to mp3)
            if config.YOUTUBE_DOWNLOAD_AUDIO_ONLY:
                ext = 'mp3'
            else:
                ext = info['ext']
            
            media_file = os.path.join(upload_folder, f"{info['title']}.{ext}")
        
        logger.info(f"Download completed: {media_file}")
        return media_file
    
    except Exception as e:
        logger.error(f"YouTube download failed: {str(e)}")
        raise

def transcribe_media(model, media_path):
    """Transcribe media file using Whisper.
    
    Args:
        model: Loaded Whisper model
        media_path: Path to media file
    
    Returns:
        Tuple of (full_transcription, segments_list)
        - full_transcription: Complete transcribed text
        - segments_list: List of dicts with text, start, end timestamps
    
    Raises:
        Exception: If transcription fails
    """
    logger.info(f"Starting Whisper transcription: {os.path.basename(media_path)}")
    logger.info(f"Using device: {config.WHISPER_DEVICE}, FP16: {config.WHISPER_FP16}")
    
    try:
        # Transcribe with Whisper with optimizations
        result = model.transcribe(
            media_path,
            fp16=config.WHISPER_FP16,  # Use FP16 for GPU acceleration
            verbose=False  # Reduce console output
        )
        
        # Get full transcription
        transcription = result['text']
        
        # Extract segments with precise timestamps from Whisper
        segments = []
        for segment in result['segments']:
            segments.append({
                'text': segment['text'].strip(),
                'start': segment['start'],
                'end': segment['end']
            })
        
        logger.info(f"Transcription completed: {len(segments)} segments, {len(transcription)} characters")
        return transcription, segments
    
    except Exception as e:
        logger.error(f"Transcription failed: {str(e)}")
        raise


