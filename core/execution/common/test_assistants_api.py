#!/usr/bin/env python3
"""
Test script to diagnose Assistants API issues.
"""

import os
import json
import time
import openai
import sys
from pathlib import Path
from openai import OpenAI

# Add execution directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))
from vector_store_helper import create_vector_store, wait_for_vector_store_ready

# Try to load dotenv if available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    print("Error: OPENAI_API_KEY not set")
    print("Please set it as an environment variable or in a .env file")
    exit(1)

client = OpenAI(api_key=api_key)

# Get a file_id from config
with open('courses/negp/config/chapter_file_ids.json", 'r') as f:
    file_ids = json.load(f)

file_id = file_ids["1"]
print(f"Testing with file_id: {file_id}")

# Test 1: Create vector store using REST API helper
print("\n=== Test 1: Creating vector store ===")
try:
    vector_store = create_vector_store(
        name="Test Vector Store",
        file_ids=[file_id]
    )
    vector_store_id = vector_store['id']
    print(f"Vector store created: {vector_store_id}")
    
    # Poll until ready
    print("Waiting for vector store to be ready...")
    vs = wait_for_vector_store_ready(vector_store_id, max_wait=300)
    file_counts = vs.get('file_counts', {})
    completed = file_counts.get('completed', 0)
    print(f"Vector store ready: {vector_store_id} ({completed} files processed)")
except Exception as e:
    print(f"ERROR creating vector store: {e}")
    import traceback
    traceback.print_exc()
    exit(1)

# Test 2: Create assistant
print("\n=== Test 2: Creating assistant ===")
try:
    # Try different models - gpt-5-mini might not be supported
    models_to_try = ["gpt-4o", "gpt-4-turbo", "gpt-4o-mini", "gpt-5-mini"]
    assistant = None
    assistant_id = None
    
    for model in models_to_try:
        try:
            print(f"  Trying model: {model}...")
            assistant = client.beta.assistants.create(
                name="Test MCQ Generator",
                instructions="You are an expert in creating MCQ questions. Use file_search to find relevant content. Always respond in valid JSON.",
                model=model,
                tools=[{"type": "file_search"}],
                tool_resources={
                    "file_search": {
                        "vector_store_ids": [vector_store_id]
                    }
                }
            )
            print(f"  Success with model: {model}")
            assistant_id = assistant.id
            break
        except Exception as e:
            print(f"  Failed with {model}: {e}")
            continue
    
    if not assistant:
        print("ERROR: Could not create assistant with any model")
        exit(1)
    print(f"Assistant created: {assistant.id}")
    assistant_id = assistant.id
except Exception as e:
    print(f"ERROR creating assistant: {e}")
    import traceback
    traceback.print_exc()
    exit(1)

# Test 3: Create thread and run
print("\n=== Test 3: Creating thread and run ===")
try:
    thread = client.beta.threads.create(
        messages=[{
            "role": "user",
            "content": "Use file_search to find content about portfolio management. Then generate 1 MCQ question in JSON format: {\"questions\": [{\"question\": \"...\", \"correct_answer_text\": \"...\", \"concept_tested\": \"...\", \"justification\": \"...\"}]}"
        }]
    )
    print(f"Thread created: {thread.id}")
    
    run = client.beta.threads.runs.create(
        thread_id=thread.id,
        assistant_id=assistant_id
    )
    print(f"Run created: {run.id}, status: {run.status}")
    
    # Poll for completion
    max_wait = 60
    waited = 0
    while run.status in ['queued', 'in_progress']:
        time.sleep(2)
        waited += 2
        run = client.beta.threads.runs.retrieve(
            thread_id=thread.id,
            run_id=run.id
        )
        print(f"  Status: {run.status} (waited {waited}s)")
        if waited > max_wait:
            print("  Timeout!")
            break
    
    print(f"\nFinal run status: {run.status}")
    
    if run.status == 'failed':
        if hasattr(run, 'last_error') and run.last_error:
            print(f"Error: {run.last_error}")
        else:
            print("Error: Run failed but no error details")
    
    if run.status == 'completed':
        messages = client.beta.threads.messages.list(thread_id=thread.id)
        for message in messages.data:
            if message.role == 'assistant':
                print(f"\nAssistant response:")
                for content in message.content:
                    if content.type == 'text':
                        print(content.text.value[:500])
                        break
    
except Exception as e:
    print(f"ERROR in thread/run: {e}")
    import traceback
    traceback.print_exc()
