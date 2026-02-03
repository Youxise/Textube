import os
import logging
import whisper
from flask import Flask, request, render_template, jsonify, send_file, session
from flask_socketio import SocketIO, emit
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_cors import CORS
from flask_wtf.csrf import CSRFProtect
from werkzeug.utils import secure_filename
from elasticsearch import Elasticsearch
from dotenv import load_dotenv
import io

from search import search_transcriptions, index_transcription, create_index_with_analyzers
from transcription import download_youtube_video, transcribe_media
from cache_manager import TranscriptionCache
from export_utils import export_to_txt, export_to_json, export_to_srt, export_to_vtt
import config

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format=config.LOG_FORMAT
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Load configuration
app.config.from_object(config)
app.config['UPLOAD_FOLDER'] = config.UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = config.MAX_CONTENT_LENGTH

# Ensure upload folder exists
os.makedirs(config.UPLOAD_FOLDER, exist_ok=True)

# Initialize extensions
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')
CORS(app, origins=config.CORS_ORIGINS)
csrf = CSRFProtect(app)
limiter = Limiter(
    app=app,
    key_func=get_remote_address,
    default_limits=[config.RATELIMIT_DEFAULT],
    storage_uri=config.RATELIMIT_STORAGE_URL
)

logger.info("✓ Flask extensions initialized: SocketIO, CORS, CSRF, Rate Limiting")

import time
import requests
from elasticsearch import Elasticsearch

def wait_for_elasticsearch(url=None, timeout=None):
    """Wait for Elasticsearch to be ready."""
    url = url or config.ELASTICSEARCH_URL
    timeout = timeout or config.ELASTICSEARCH_MAX_WAIT_TIME
    
    logger.info(f"Waiting for Elasticsearch at {url}...")
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        try:
            response = requests.get(url, timeout=5)
            if response.status_code == 200:
                logger.info("✓ Elasticsearch is ready!")
                return True
        except Exception as e:
            elapsed = int(time.time() - start_time)
            logger.debug(f"Waiting for Elasticsearch... ({elapsed}s)")
            time.sleep(5)
    
    raise ConnectionError(f"Elasticsearch not ready after {timeout} seconds")

# Wait for Elasticsearch
wait_for_elasticsearch()

# Initialize cache system
if config.ENABLE_CACHE:
    cache = TranscriptionCache(
        cache_folder=config.CACHE_FOLDER,
        max_age_days=config.CACHE_MAX_AGE_DAYS
    )
    # Clean expired cache on startup
    cache.clear_expired()
    stats = cache.get_stats()
    logger.info(f"Cache stats: {stats['cached_items']} items, {stats['total_size_mb']} MB")
else:
    cache = None
    logger.info("Cache disabled")

# Initialize Whisper model with optimizations
logger.info(f"Loading Whisper model: {config.WHISPER_MODEL} (device: {config.WHISPER_DEVICE})")
import torch
device = config.WHISPER_DEVICE if config.WHISPER_DEVICE == 'cuda' and torch.cuda.is_available() else 'cpu'
if device == 'cpu' and config.WHISPER_DEVICE == 'cuda':
    logger.warning("CUDA requested but not available, falling back to CPU")

model = whisper.load_model(config.WHISPER_MODEL, device=device)
logger.info(f"Whisper model loaded successfully on {device}")

# Initialize Elasticsearch client
es = Elasticsearch(
    [config.ELASTICSEARCH_URL],
    request_timeout=config.ELASTICSEARCH_TIMEOUT
)
index_name = config.ELASTICSEARCH_INDEX

@app.route('/')
def home():
    return render_template('index.html')

# Route to handle video/audio processing
@app.route('/process', methods=['POST'])
@limiter.limit("5 per hour")  # Rate limit: 5 transcriptions per hour
@csrf.exempt  # Exempt CSRF for this endpoint (handle with tokens if needed)
def process_video():
    """Process video/audio file and perform transcription search."""
    video_link = request.form.get('videoLink', '').strip()
    uploaded_file = request.files.get('mp4Upload')
    sentence = request.form.get('sentence', '').strip()
    use_websocket = request.form.get('use_websocket', 'false').lower() == 'true'

    # Validation
    if not sentence:
        logger.warning("Search request without sentence")
        return jsonify({
            'status': 'error', 
            'message': 'Veuillez fournir un texte à rechercher.'
        }), 400

    if not video_link and not uploaded_file:
        logger.warning("Search request without media source")
        return jsonify({
            'status': 'error',
            'message': 'Veuillez fournir un lien YouTube ou uploader un fichier.'
        }), 400

    media_file = None
    filename = None

    try:
        # Process YouTube link
        if video_link:
            logger.info(f"Downloading YouTube video: {video_link}")
            if use_websocket:
                socketio.emit('progress', {'stage': 'download', 'percent': 10, 'message': 'Téléchargement de la vidéo...'})
            try:
                media_file = download_youtube_video(config.UPLOAD_FOLDER, video_link)
                filename = os.path.basename(media_file)
                logger.info(f"Video downloaded successfully: {filename}")
                if use_websocket:
                    socketio.emit('progress', {'stage': 'download', 'percent': 30, 'message': 'Téléchargement terminé'})
            except Exception as e:
                logger.error(f"YouTube download failed: {str(e)}")
                return jsonify({
                    'status': 'error',
                    'message': f'Erreur lors du téléchargement: {str(e)}'
                }), 500
        
        # Process uploaded file
        elif uploaded_file:
            filename = secure_filename(uploaded_file.filename)
            logger.info(f"Processing uploaded file: {filename}")
            
            # Validate extension
            if '.' not in filename:
                return jsonify({
                    'status': 'error',
                    'message': 'Fichier sans extension détectée.'
                }), 400
                
            ext = filename.rsplit('.', 1)[1].lower()
            if ext not in config.ALLOWED_EXTENSIONS:
                return jsonify({
                    'status': 'error',
                    'message': f'Format non autorisé. Formats acceptés: {", ".join(config.ALLOWED_EXTENSIONS)}'
                }), 400
            
            # Validate file size
            uploaded_file.seek(0, os.SEEK_END)
            file_size = uploaded_file.tell()
            max_size_mb = config.MAX_CONTENT_LENGTH / (1024 * 1024)
            
            if file_size > config.MAX_CONTENT_LENGTH:
                return jsonify({
                    'status': 'error',
                    'message': f'Fichier trop volumineux (max {int(max_size_mb)} MB)'
                }), 400
            
            uploaded_file.seek(0)
            media_file = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            uploaded_file.save(media_file)
            logger.info(f"File uploaded successfully: {filename} ({file_size / 1024 / 1024:.2f} MB)")

        # Transcribe the media file
        video_id = video_link if video_link else filename
        
        # Try to get from cache first
        if cache:
            cached_result = cache.get(video_id)
            if cached_result:
                transcription, segments = cached_result
                logger.info(f"⚡ Using cached transcription ({len(segments)} segments)")
                if use_websocket:
                    socketio.emit('progress', {'stage': 'cache', 'percent': 60, 'message': 'Transcription récupérée du cache'})
            else:
                if use_websocket:
                    socketio.emit('progress', {'stage': 'transcription', 'percent': 40, 'message': 'Transcription en cours...'})
                logger.info(f"Starting transcription for: {filename}")
                transcription, segments = transcribe_media(model, media_file)
                # Save to cache
                cache.set(video_id, transcription, segments)
                logger.info(f"Transcription completed and cached: {len(segments)} segments")
                if use_websocket:
                    socketio.emit('progress', {'stage': 'transcription', 'percent': 70, 'message': 'Transcription terminée'})
        else:
            if use_websocket:
                socketio.emit('progress', {'stage': 'transcription', 'percent': 40, 'message': 'Transcription en cours...'})
            logger.info(f"Starting transcription for: {filename}")
            transcription, segments = transcribe_media(model, media_file)
            logger.info(f"Transcription completed: {len(segments)} segments")
            if use_websocket:
                socketio.emit('progress', {'stage': 'transcription', 'percent': 70, 'message': 'Transcription terminée'})
        
        logger.debug(f"Full transcription: {transcription[:200]}...")

        # Index the transcription in Elasticsearch
        if use_websocket:
            socketio.emit('progress', {'stage': 'indexing', 'percent': 80, 'message': 'Indexation...'})
        logger.info(f"Indexing {len(segments)} segments with video_id: {video_id}")
        index_transcription(es, index_name, segments, video_id)
        logger.info("Indexing completed successfully")

        # Search for the sentence
        if use_websocket:
            socketio.emit('progress', {'stage': 'search', 'percent': 90, 'message': 'Recherche...'})
        logger.info(f"Searching for: '{sentence}'")
        results = search_transcriptions(es, index_name, sentence)
        logger.info(f"Search completed: {len(results)} results found")
        
        if use_websocket:
            socketio.emit('progress', {'stage': 'complete', 'percent': 100, 'message': 'Terminé !'})

        if results:
            logger.debug(f"First result: {results[0]}")
        else:
            logger.warning("No results found for the search query")
        
        # Store results in session for export
        session['last_results'] = {
            'results': results,
            'query': sentence,
            'video_id': video_id
        }

        # Render results
        return render_template('index.html', results=results, search_query=sentence, video_id=video_id)

    except Exception as e:
        logger.error(f"Unexpected error in process_video: {str(e)}", exc_info=True)
        return jsonify({
            'status': 'error',
            'message': f'Erreur lors du traitement: {str(e)}'
        }), 500
    
    finally:
        # Clean up temporary file
        if media_file and os.path.exists(media_file):
            try:
                os.remove(media_file)
                logger.info(f"Temporary file deleted: {media_file}")
            except Exception as e:
                logger.error(f"Failed to delete temporary file: {e}")

# Export routes
@app.route('/export/<format_type>')
def export_results(format_type):
    """Export last search results in various formats."""
    if 'last_results' not in session:
        return jsonify({'error': 'No results to export'}), 400
    
    data = session['last_results']
    results = data['results']
    video_id = data.get('video_id', 'unknown')
    
    if format_type == 'txt':
        content = export_to_txt(results, include_timestamps=True)
        mimetype = 'text/plain'
        filename = f'transcription_{video_id}.txt'
    
    elif format_type == 'json':
        content = export_to_json(results, video_id)
        mimetype = 'application/json'
        filename = f'transcription_{video_id}.json'
    
    elif format_type == 'srt':
        content = export_to_srt(results)
        mimetype = 'text/plain'
        filename = f'transcription_{video_id}.srt'
    
    elif format_type == 'vtt':
        content = export_to_vtt(results)
        mimetype = 'text/vtt'
        filename = f'transcription_{video_id}.vtt'
    
    else:
        return jsonify({'error': 'Invalid format'}), 400
    
    # Create in-memory file
    buffer = io.BytesIO(content.encode('utf-8'))
    buffer.seek(0)
    
    return send_file(
        buffer,
        mimetype=mimetype,
        as_attachment=True,
        download_name=filename
    )

# WebSocket event handlers
@socketio.on('connect')
def handle_connect():
    logger.info('Client connected to WebSocket')
    emit('connected', {'message': 'Connected to server'})

@socketio.on('disconnect')
def handle_disconnect():
    logger.info('Client disconnected from WebSocket')

if __name__ == '__main__':
    # Create the index with analyzers (run this once)
    create_index_with_analyzers(es, index_name)
    es.indices.get(index=index_name)

    # Run the Flask app with SocketIO
    socketio.run(app, debug=True, host='0.0.0.0', port=5000, allow_unsafe_werkzeug=True)
