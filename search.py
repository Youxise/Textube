"""Elasticsearch indexing and search functions."""
import hashlib
import logging
import config

logger = logging.getLogger(__name__)

def index_transcription(es, index_name, segments, video_identifier):
    """Index transcription segments into Elasticsearch.
    
    Args:
        es: Elasticsearch client
        index_name: Name of the index
        segments: List of segment dictionaries with text, start, end
        video_identifier: Unique identifier for the video/audio source
    """
    logger.info(f"Indexing {len(segments)} segments for video: {video_identifier}")
    
    for i, segment in enumerate(segments):
        # Create unique ID based on video + segment position
        doc_id = hashlib.md5(f"{video_identifier}_{i}".encode()).hexdigest()
        
        doc = {
            'text': segment['text'],
            'start_time': segment['start'],
            'end_time': segment['end'],
            'video_id': video_identifier
        }
        
        # Use ID to avoid duplicates (will update if exists)
        es.index(index=index_name, id=doc_id, body=doc)
    
    logger.info(f"Successfully indexed {len(segments)} segments")

def search_transcriptions(es, index_name, sentence, max_results=None):
    """Search for a sentence in indexed transcriptions.
    
    Args:
        es: Elasticsearch client
        index_name: Name of the index to search
        sentence: Search query string
        max_results: Maximum number of results (default from config)
    
    Returns:
        List of matching segments with highlights
    """
    max_results = max_results or config.MAX_SEARCH_RESULTS
    
    query = {
        "size": max_results,  # Limit results
        "query": {
            "bool": {
                "should": [
                    # Strategy 1: Fuzzy with stemming and stop words
                    {
                        "multi_match": {
                            "query": sentence,
                            "fields": ["text"],
                            "fuzziness": "AUTO",
                            "analyzer": "custom_analyzer",
                            "operator": "and",
                            "boost": 2.0  # Higher relevance
                        }
                    },
                    # Strategy 2: Fuzzy with lowercase only
                    {
                        "multi_match": {
                            "query": sentence,
                            "fields": ["text"],
                            "fuzziness": "AUTO",
                            "analyzer": "simple_analyzer",
                            "operator": "and",
                            "boost": 1.5
                        }
                    },
                    # Strategy 3: Exact phrase match (highest priority)
                    {
                        "match_phrase": {
                            "text": {
                                "query": sentence,
                                "boost": 3.0
                            }
                        }
                    }
                ],
                "minimum_should_match": 1
            }
        },
        "highlight": {
            "fields": {
                "text": {
                    "pre_tags": ["<em>"],
                    "post_tags": ["</em>"],
                    "fragment_size": 150,
                    "number_of_fragments": 3
                }
            }
        },
        "sort": [
            "_score",  # Sort by relevance first
            {"start_time": {"order": "asc"}}  # Then by chronological order
        ]
    }

    try:
        response = es.search(index=index_name, body=query)
        hits = response['hits']['hits']
        
        logger.info(f"Search found {len(hits)} results (max: {max_results})")

        # Collect matching segments
        results = []
        for hit in hits:
            highlighted_text = hit.get('highlight', {}).get('text', [])
            
            results.append({
                "text": hit['_source']['text'],
                "start_time": hit['_source']['start_time'],
                "end_time": hit['_source']['end_time'],
                "video_id": hit['_source'].get('video_id', 'unknown'),
                "score": hit['_score'],
                "highlighted": highlighted_text[0] if highlighted_text else hit['_source']['text']
            })
        
        return results
    
    except Exception as e:
        logger.error(f"Search failed: {str(e)}")
        return []

def create_index_with_analyzers(es, index_name):
    """Create Elasticsearch index with custom analyzers.
    
    Args:
        es: Elasticsearch client
        index_name: Name of the index to create
    """
    # Check if index already exists
    if es.indices.exists(index=index_name):
        logger.info(f"Index '{index_name}' already exists. Skipping creation.")
        return

    index_body = {
        "settings": {
            "number_of_shards": 1,
            "number_of_replicas": 0,
            "analysis": {
                "analyzer": {
                    "simple_analyzer": {
                        "type": "custom",
                        "tokenizer": "standard",
                        "filter": ["lowercase"]
                    },
                    "custom_analyzer": {
                        "type": "custom",
                        "tokenizer": "standard",
                        "filter": [
                            "lowercase",
                            "stop",
                            "stemmer"
                        ]
                    }
                }
            }
        },
        "mappings": {
            "properties": {
                "text": {
                    "type": "text",
                    "analyzer": "custom_analyzer",
                    "fields": {
                        "simple": {
                            "type": "text",
                            "analyzer": "simple_analyzer"
                        },
                        "exact": {
                            "type": "keyword"
                        }
                    }
                },
                "start_time": {
                    "type": "float"
                },
                "end_time": {
                    "type": "float"
                },
                "video_id": {
                    "type": "keyword"
                }
            }
        }
    }

    try:
        es.indices.create(index=index_name, body=index_body)
        logger.info(f"Index '{index_name}' created with custom analyzers.")
    except Exception as e:
        logger.error(f"Failed to create index: {str(e)}")
        raise
