#!/usr/bin/env python3
"""
Test file retrieval and Chat Completions API with gpt-5-mini.
"""

import os
import json
from openai import OpenAI

# Try to load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    print("Error: OPENAI_API_KEY not set")
    exit(1)

client = OpenAI(api_key=api_key)

# Get a file_id from config
with open('courses/negp/config/chapter_file_ids.json", 'r') as f:
    file_ids = json.load(f)

file_id = file_ids["1"]
print(f"Testing with file_id: {file_id}")

# Test 1: Retrieve file content
print("\n=== Test 1: Retrieving file content ===")
try:
    file_content = client.files.retrieve_content(file_id)
    print(f"Retrieved {len(file_content)} characters")
    print(f"First 200 chars: {file_content[:200]}...")
except Exception as e:
    print(f"ERROR retrieving file: {e}")
    import traceback
    traceback.print_exc()
    exit(1)

# Test 2: Use Chat Completions API with gpt-5-mini
print("\n=== Test 2: Generating question with gpt-5-mini ===")
try:
    # Use a small chunk of the file content
    text_chunk = file_content[:4000]  # First 4000 chars
    
    prompt = f"""Générez 1 question à choix multiples en français basée sur ce contenu:

{text_chunk}

Retournez en JSON:
{{
  "questions": [
    {{
      "question": "Texte de la question",
      "correct_answer_text": "La bonne réponse",
      "concept_tested": "Concept testé",
      "justification": "Justification"
    }}
  ]
}}"""

    response = client.chat.completions.create(
        model="gpt-5-mini",
        messages=[
            {"role": "system", "content": "Vous êtes un expert en création de questions MCQ. Répondez uniquement en JSON valide."},
            {"role": "user", "content": prompt}
        ],
        response_format={"type": "json_object"}
    )
    
    content = response.choices[0].message.content
    result = json.loads(content)
    
    print(f"Success! Generated question:")
    if "questions" in result and len(result["questions"]) > 0:
        q = result["questions"][0]
        print(f"  Question: {q.get('question', '')[:100]}...")
        print(f"  Answer: {q.get('correct_answer_text', '')[:100]}...")
    else:
        print(f"  Result: {result}")
    
    print(f"\nToken usage: {response.usage.total_tokens} tokens")
    
except Exception as e:
    print(f"ERROR in Chat Completions: {e}")
    import traceback
    traceback.print_exc()
