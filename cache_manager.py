"""Cache management for transcriptions."""
import os
import json
import hashlib
import time
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class TranscriptionCache:
    """Manage transcription cache to avoid re-processing same videos."""
    
    def __init__(self, cache_folder='cache', max_age_days=30):
        """Initialize cache manager.
        
        Args:
            cache_folder: Directory to store cache files
            max_age_days: Number of days before cache expires
        """
        self.cache_folder = cache_folder
        self.max_age_days = max_age_days
        self.transcriptions_dir = os.path.join(cache_folder, 'transcriptions')
        self.metadata_dir = os.path.join(cache_folder, 'metadata')
        
        # Create cache directories
        os.makedirs(self.transcriptions_dir, exist_ok=True)
        os.makedirs(self.metadata_dir, exist_ok=True)
        
        logger.info(f"Cache initialized: {cache_folder} (max age: {max_age_days} days)")
    
    def _get_cache_key(self, identifier):
        """Generate cache key from video identifier.
        
        Args:
            identifier: Video URL or filename
            
        Returns:
            MD5 hash as cache key
        """
        return hashlib.md5(identifier.encode()).hexdigest()
    
    def _get_cache_paths(self, cache_key):
        """Get paths for cache files.
        
        Args:
            cache_key: Cache identifier
            
        Returns:
            Tuple of (transcription_path, metadata_path)
        """
        trans_path = os.path.join(self.transcriptions_dir, f"{cache_key}.json")
        meta_path = os.path.join(self.metadata_dir, f"{cache_key}.json")
        return trans_path, meta_path
    
    def _is_cache_valid(self, metadata_path):
        """Check if cache is still valid (not expired).
        
        Args:
            metadata_path: Path to metadata file
            
        Returns:
            True if cache is valid, False otherwise
        """
        if not os.path.exists(metadata_path):
            return False
        
        try:
            with open(metadata_path, 'r', encoding='utf-8') as f:
                metadata = json.load(f)
            
            created_time = datetime.fromisoformat(metadata.get('created_at'))
            age = datetime.now() - created_time
            
            is_valid = age.days < self.max_age_days
            
            if not is_valid:
                logger.debug(f"Cache expired (age: {age.days} days)")
            
            return is_valid
            
        except Exception as e:
            logger.warning(f"Error checking cache validity: {e}")
            return False
    
    def get(self, identifier):
        """Retrieve cached transcription.
        
        Args:
            identifier: Video URL or filename
            
        Returns:
            Tuple of (transcription, segments) if found, None otherwise
        """
        cache_key = self._get_cache_key(identifier)
        trans_path, meta_path = self._get_cache_paths(cache_key)
        
        # Check if cache exists and is valid
        if not self._is_cache_valid(meta_path):
            return None
        
        try:
            with open(trans_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            logger.info(f"✓ Cache HIT for: {identifier[:50]}...")
            return data['transcription'], data['segments']
            
        except Exception as e:
            logger.warning(f"Error reading cache: {e}")
            return None
    
    def set(self, identifier, transcription, segments):
        """Store transcription in cache.
        
        Args:
            identifier: Video URL or filename
            transcription: Full transcription text
            segments: List of segment dictionaries
        """
        cache_key = self._get_cache_key(identifier)
        trans_path, meta_path = self._get_cache_paths(cache_key)
        
        try:
            # Save transcription data
            with open(trans_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'transcription': transcription,
                    'segments': segments
                }, f, ensure_ascii=False, indent=2)
            
            # Save metadata
            with open(meta_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'identifier': identifier,
                    'created_at': datetime.now().isoformat(),
                    'segment_count': len(segments),
                    'char_count': len(transcription)
                }, f, indent=2)
            
            logger.info(f"✓ Transcription cached: {identifier[:50]}...")
            
        except Exception as e:
            logger.error(f"Error writing cache: {e}")
    
    def clear_expired(self):
        """Remove expired cache files."""
        removed_count = 0
        
        for filename in os.listdir(self.metadata_dir):
            meta_path = os.path.join(self.metadata_dir, filename)
            
            if not self._is_cache_valid(meta_path):
                cache_key = filename.replace('.json', '')
                trans_path = os.path.join(self.transcriptions_dir, f"{cache_key}.json")
                
                try:
                    if os.path.exists(trans_path):
                        os.remove(trans_path)
                    os.remove(meta_path)
                    removed_count += 1
                except Exception as e:
                    logger.error(f"Error removing expired cache: {e}")
        
        if removed_count > 0:
            logger.info(f"Removed {removed_count} expired cache entries")
        
        return removed_count
    
    def get_stats(self):
        """Get cache statistics.
        
        Returns:
            Dictionary with cache stats
        """
        cache_count = len(os.listdir(self.transcriptions_dir))
        total_size = 0
        
        for filename in os.listdir(self.transcriptions_dir):
            filepath = os.path.join(self.transcriptions_dir, filename)
            total_size += os.path.getsize(filepath)
        
        return {
            'cached_items': cache_count,
            'total_size_mb': round(total_size / (1024 * 1024), 2),
            'cache_folder': self.cache_folder
        }
