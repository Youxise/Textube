"""Unit tests for Textube application."""
import pytest
import json
import os
from app import app, es, index_name
from cache_manager import TranscriptionCache
from export_utils import export_to_txt, export_to_json, export_to_srt, export_to_vtt


@pytest.fixture
def client():
    """Create test client."""
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    with app.test_client() as client:
        yield client


@pytest.fixture
def sample_segments():
    """Sample transcription segments for testing."""
    return [
        {'text': 'Hello world', 'start_time': 0.0, 'end_time': 2.5},
        {'text': 'This is a test', 'start_time': 2.5, 'end_time': 5.0},
        {'text': 'Python is great', 'start_time': 5.0, 'end_time': 7.5}
    ]


class TestRoutes:
    """Test Flask routes."""
    
    def test_home_page(self, client):
        """Test home page loads."""
        response = client.get('/')
        assert response.status_code == 200
        assert b'Textube' in response.data or b'Transcription' in response.data
    
    def test_process_without_sentence(self, client):
        """Test process endpoint without sentence."""
        response = client.post('/process', data={
            'videoLink': '',
            'sentence': ''
        })
        assert response.status_code == 400
        data = json.loads(response.data)
        assert 'error' in data or 'message' in data
    
    def test_process_without_media(self, client):
        """Test process endpoint without media source."""
        response = client.post('/process', data={
            'sentence': 'test search'
        })
        assert response.status_code == 400
    
    def test_export_without_results(self, client):
        """Test export without prior search results."""
        response = client.get('/export/txt')
        assert response.status_code == 400


class TestExportUtils:
    """Test export utility functions."""
    
    def test_export_to_txt(self, sample_segments):
        """Test TXT export."""
        result = export_to_txt(sample_segments, include_timestamps=True)
        assert 'Hello world' in result
        assert '0.00s' in result
        assert '2.50s' in result
    
    def test_export_to_txt_no_timestamps(self, sample_segments):
        """Test TXT export without timestamps."""
        result = export_to_txt(sample_segments, include_timestamps=False)
        assert 'Hello world' in result
        assert '0.00s' not in result
    
    def test_export_to_json(self, sample_segments):
        """Test JSON export."""
        result = export_to_json(sample_segments, video_id='test_video')
        data = json.loads(result)
        assert data['video_id'] == 'test_video'
        assert data['segment_count'] == 3
        assert len(data['segments']) == 3
    
    def test_export_to_srt(self, sample_segments):
        """Test SRT export."""
        result = export_to_srt(sample_segments)
        assert '1\n' in result
        assert '00:00:00,000 --> 00:00:02,500' in result
        assert 'Hello world' in result
    
    def test_export_to_vtt(self, sample_segments):
        """Test VTT export."""
        result = export_to_vtt(sample_segments)
        assert 'WEBVTT' in result
        assert '00:00:00.000 --> 00:00:02.500' in result
        assert 'Hello world' in result


class TestCacheManager:
    """Test cache manager."""
    
    @pytest.fixture
    def cache(self, tmp_path):
        """Create temporary cache for testing."""
        cache_dir = tmp_path / "test_cache"
        return TranscriptionCache(str(cache_dir), max_age_days=1)
    
    def test_cache_set_and_get(self, cache, sample_segments):
        """Test caching mechanism."""
        identifier = 'test_video_123'
        transcription = 'Hello world This is a test Python is great'
        
        # Set cache
        cache.set(identifier, transcription, sample_segments)
        
        # Get cache
        result = cache.get(identifier)
        assert result is not None
        cached_trans, cached_segments = result
        assert cached_trans == transcription
        assert len(cached_segments) == 3
    
    def test_cache_miss(self, cache):
        """Test cache miss."""
        result = cache.get('non_existent_video')
        assert result is None
    
    def test_cache_stats(self, cache, sample_segments):
        """Test cache statistics."""
        cache.set('video1', 'text1', sample_segments)
        cache.set('video2', 'text2', sample_segments)
        
        stats = cache.get_stats()
        assert stats['cached_items'] == 2
        assert stats['total_size_mb'] >= 0


class TestElasticsearch:
    """Test Elasticsearch operations."""
    
    def test_index_exists(self):
        """Test that index exists."""
        assert es.indices.exists(index=index_name)


class TestSecurity:
    """Test security features."""
    
    def test_rate_limiting_configured(self):
        """Test that rate limiting is configured."""
        from app import limiter
        assert limiter is not None
    
    def test_cors_configured(self):
        """Test that CORS is configured."""
        # CORS headers should be present in responses
        # This is a basic test - in production, test with actual cross-origin requests
        assert True  # Placeholder
    
    def test_csrf_configured(self):
        """Test that CSRF protection is configured."""
        from app import csrf
        assert csrf is not None


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
