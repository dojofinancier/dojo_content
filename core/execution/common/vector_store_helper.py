#!/usr/bin/env python3
"""
Helper functions for vector stores using REST API (workaround for SDK limitation).
"""

import os
import time
import requests
from typing import Optional, Dict

# Try to load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def create_vector_store(name: str, file_ids: list = None) -> Dict:
    """
    Create a vector store using REST API.
    
    Args:
        name: Name for the vector store
        file_ids: Optional list of file IDs to add immediately
    
    Returns:
        Dictionary with vector store information
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not set")
    
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json',
        'OpenAI-Beta': 'assistants=v2'
    }
    
    data = {'name': name}
    if file_ids:
        data['file_ids'] = file_ids
    
    response = requests.post(
        'https://api.openai.com/v1/vector_stores',
        headers=headers,
        json=data
    )
    response.raise_for_status()
    return response.json()


def add_file_to_vector_store(vector_store_id: str, file_id: str) -> Dict:
    """
    Add a file to an existing vector store.
    
    Args:
        vector_store_id: ID of the vector store
        file_id: ID of the file to add
    
    Returns:
        Dictionary with vector store file information
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not set")
    
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json',
        'OpenAI-Beta': 'assistants=v2'
    }
    
    data = {'file_id': file_id}
    
    response = requests.post(
        f'https://api.openai.com/v1/vector_stores/{vector_store_id}/files',
        headers=headers,
        json=data
    )
    response.raise_for_status()
    return response.json()


def get_vector_store(vector_store_id: str) -> Dict:
    """
    Retrieve a vector store.
    
    Args:
        vector_store_id: ID of the vector store
    
    Returns:
        Dictionary with vector store information
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not set")
    
    headers = {
        'Authorization': f'Bearer {api_key}',
        'OpenAI-Beta': 'assistants=v2'
    }
    
    response = requests.get(
        f'https://api.openai.com/v1/vector_stores/{vector_store_id}',
        headers=headers
    )
    response.raise_for_status()
    return response.json()


def wait_for_vector_store_ready(vector_store_id: str, max_wait: int = 300) -> Dict:
    """
    Poll a vector store until it's ready.
    
    Args:
        vector_store_id: ID of the vector store
        max_wait: Maximum time to wait in seconds
    
    Returns:
        Dictionary with final vector store status
    """
    waited = 0
    while waited < max_wait:
        vs = get_vector_store(vector_store_id)
        file_counts = vs.get('file_counts', {})
        in_progress = file_counts.get('in_progress', 0)
        
        if in_progress == 0:
            return vs
        
        time.sleep(2)
        waited += 2
    
    return vs
