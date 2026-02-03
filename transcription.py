"""YouTube download and Whisper transcription functions."""
from yt_dlp import YoutubeDL
import os
import re
import logging
import config

logger = logging.getLogger(__name__)

def sanitize_filename(filename):
    """Remove problematic characters from filename.
    
    Args:
        filename: Original filename
        
    Returns:
        Sanitized filename safe for all OS
    """
    # Remove or replace problematic characters
    filename = re.sub(r'[<>:"/\\|?*]', '', filename)
    # Replace multiple spaces with single space
    filename = re.sub(r'\s+', ' ', filename)
    # Trim and limit length
    filename = filename.strip()[:200]
    return filename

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
        # Download best audio format directly (m4a, webm, opus, etc.) without conversion
        # Whisper can handle various audio formats, no need to convert to mp3
        format_string = 'bestaudio[ext=m4a]/bestaudio/best'
        logger.info("Optimisation: Téléchargement audio uniquement (plus rapide)")
    else:
        format_string = 'best[ext=mp4]'
    
    ydl_opts = {
        'format': format_string,
        'outtmpl': f'{upload_folder}/%(title)s.%(ext)s',
        'quiet': False,
        'no_warnings': False,
        'restrictfilenames': True,  # Use ASCII-only filenames
        # Don't convert audio - Whisper can handle m4a, webm, opus directly
        # This saves memory and processing time
        'postprocessors': [],
    }
    
    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(video_link, download=True)
            
            # Get the actual extension of downloaded file
            # Can be m4a, webm, opus, mp4, etc.
            ext = info.get('ext', 'unknown')
            
            # Get the actual filename that yt-dlp created
            sanitized_title = sanitize_filename(info['title'])
            
            # Try to find the actual downloaded file
            # Search for recently created files in upload folder
            media_file = None
            for filename in os.listdir(upload_folder):
                full_path = os.path.join(upload_folder, filename)
                # Check if it's a media file (not directory)
                if os.path.isfile(full_path):
                    # Get file extension
                    file_ext = filename.rsplit('.', 1)[-1].lower()
                    # Check if it's an audio/video file
                    if file_ext in ['mp3', 'mp4', 'm4a', 'webm', 'opus', 'ogg', 'wav', 'flac']:
                        # Use the most recently modified file
                        if media_file is None or os.path.getmtime(full_path) > os.path.getmtime(media_file):
                            media_file = full_path
            
            if media_file and os.path.exists(media_file):
                logger.info(f"Download completed: {media_file}")
                return media_file
            else:
                # Fallback: construct expected filename
                media_file = os.path.join(upload_folder, f"{sanitized_title}.{ext}")
                if not os.path.exists(media_file):
                    # List available files for debugging
                    available = os.listdir(upload_folder)
                    logger.error(f"Downloaded file not found. Available files: {available}")
                    raise FileNotFoundError(f"Could not find downloaded file. Expected: {media_file}")
        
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


