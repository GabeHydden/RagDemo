"""Utilities for Neo4j data type conversions"""
from typing import Any, Dict, Optional
from datetime import datetime


def convert_neo4j_datetime(dt: Any) -> Optional[datetime]:
    """Convert Neo4j DateTime to Python datetime
    
    Args:
        dt: Neo4j DateTime object or Python datetime
        
    Returns:
        Python datetime object or None
    """
    if dt is None:
        return None
    
    # If it's already a Python datetime, return it
    if isinstance(dt, datetime):
        return dt
    
    # If it has to_native method (Neo4j DateTime), convert it
    if hasattr(dt, 'to_native'):
        return dt.to_native()
    
    # If it's a string, try to parse it
    if isinstance(dt, str):
        try:
            return datetime.fromisoformat(dt)
        except:
            return None
    
    return None


def convert_neo4j_record(record: Any) -> Dict[str, Any]:
    """Convert Neo4j record with datetime fields to Python types
    
    Args:
        record: Neo4j Node object or dictionary from query result
        
    Returns:
        Dictionary with converted datetime fields
    """
    # List of common datetime fields to convert
    datetime_fields = [
        'created_at', 'updated_at', 'last_login', 
        'last_seen', 'deleted_at', 'published_at',
        'start_date', 'end_date', 'timestamp'
    ]
    
    # Handle Neo4j Node objects
    if hasattr(record, '_properties'):
        # It's a Neo4j Node, get properties
        result = dict(record._properties)
    elif hasattr(record, '__iter__') and not isinstance(record, (str, bytes)):
        # It's already a dict or dict-like object
        result = dict(record)
    else:
        # Fallback
        result = {}
    
    # Convert datetime fields
    for field in datetime_fields:
        if field in result:
            result[field] = convert_neo4j_datetime(result[field])
    
    # Handle special cases
    # Convert empty string to empty dict for settings
    if 'settings' in result and result['settings'] == '':
        result['settings'] = {}
    
    return result


def prepare_neo4j_properties(properties: Dict[str, Any]) -> Dict[str, Any]:
    """Prepare properties for Neo4j storage
    
    Converts Python types to Neo4j-compatible types:
    - Empty dicts/lists to empty strings
    - datetime objects remain as-is (Neo4j handles them)
    
    Args:
        properties: Dictionary of properties to store
        
    Returns:
        Dictionary with Neo4j-compatible values
    """
    result = {}
    
    for key, value in properties.items():
        if value is None:
            # Skip None values
            continue
        elif isinstance(value, (dict, list)) and not value:
            # Convert empty dicts/lists to empty string
            result[key] = ''
        elif isinstance(value, dict):
            # Convert non-empty dicts to JSON string
            import json
            result[key] = json.dumps(value)
        else:
            # Keep other values as-is
            result[key] = value
    
    return result