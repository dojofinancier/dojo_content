"""
Generate SEO Articles using Supabase Context + GPT-5-mini

This script generates SEO-optimized articles by:
1. Retrieving relevant context from Supabase using semantic search
2. Generating full articles using GPT-5-mini
3. Extracting and validating metadata

Usage:
    python core/execution/seo_articles/generate_articles.py --course ccvm_2 --topic "Actions Privilégiées"
    python core/execution/seo_articles/generate_articles.py --course negp --limit 5
"""

import argparse
import atexit
import csv
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dotenv import load_dotenv

# Try to import psutil for process checking
try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False
    print("Warning: psutil not available. Lock file checking will be limited.")

# Load environment variables
load_dotenv()

from openai import OpenAI
from supabase import create_client, Client

from cost_tracker import CostTracker, get_tracker


# Initialize clients
client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
supabase: Client = create_client(
    os.getenv('SUPABASE_URL'),
    os.getenv('SUPABASE_KEY')
)


def load_prompt_template(base_path: Path) -> str:
    """Load the article generation prompt template."""
    prompt_path = base_path / 'core' / 'prompts' / 'seo_articles' / 'generate_article.txt'
    with open(prompt_path, 'r', encoding='utf-8') as f:
        return f.read()


def get_embedding(text: str, tracker: CostTracker, context: Optional[Dict] = None) -> List[float]:
    """Generate embedding for semantic search."""
    response = client.embeddings.create(
        model="text-embedding-3-small",
        input=text
    )
    
    # Track tokens with detailed logging
    tokens = response.usage.total_tokens
    tracker.add_usage(
        'text-embedding-3-small',
        tokens,
        0,
        call_type='embedding',
        context=context
    )
    
    return response.data[0].embedding


def search_supabase_context(
    keyword: str,
    course: str,
    module: Optional[int],
    tracker: CostTracker,
    top_k: int = 7,
    article_index: Optional[int] = None
) -> str:
    """
    Search Supabase for relevant context using semantic search.
    
    Args:
        keyword: Target keyword to search for
        course: Course name (e.g., 'ccvm_2', 'negp')
        module: Optional module number to filter by
        tracker: Cost tracker instance
        top_k: Number of chunks to retrieve
    
    Returns:
        Concatenated context text from relevant chunks
    """
    # Generate embedding for search query
    query = f"{keyword} finance canadienne"
    embedding = get_embedding(
        query, 
        tracker,
        context={'article_index': article_index, 'keyword': keyword, 'course': course, 'module': module}
    )
    
    # Build the RPC call for semantic search
    # Note: This assumes a Supabase function 'match_chunks' exists
    # If not, we'll use a direct query approach
    
    try:
        # Try using match_chunks RPC if available
        # Signature: match_chunks(query_embedding, match_course, match_module, match_threshold, match_count)
        result = supabase.rpc(
            'match_chunks',
            {
                'query_embedding': embedding,
                'match_course': course,
                'match_module': module,
                'match_threshold': 0.5,
                'match_count': top_k
            }
        ).execute()
        
        if result.data:
            chunks = [item['chunk_text'] for item in result.data]
            return "\n\n---\n\n".join(chunks)
    except Exception as e:
        print(f"  Note: match_chunks RPC not available, using direct query: {e}")
    
    # Fallback: Direct query with filter
    try:
        query_builder = supabase.table('chunks').select('chunk_text, module_num')
        
        if course:
            query_builder = query_builder.eq('course', course)
        
        if module:
            query_builder = query_builder.eq('module_num', module)
        
        result = query_builder.limit(top_k * 2).execute()
        
        if result.data:
            chunks = [item['chunk_text'] for item in result.data[:top_k]]
            return "\n\n---\n\n".join(chunks)
    except Exception as e:
        print(f"  Warning: Could not retrieve context: {e}")
    
    return ""


def generate_article(
    title: str,
    keyword: str,
    course: str,
    module: int,
    context: str,
    prompt_template: str,
    tracker: CostTracker,
    model: str = "gpt-5-mini",
    article_index: Optional[int] = None
) -> Tuple[Optional[Dict], str]:
    """
    Generate a complete SEO article using GPT.
    
    Args:
        title: Proposed article title
        keyword: Target keyword
        course: Course name
        module: Module number
        context: Retrieved context from Supabase
        prompt_template: The prompt template to use
        tracker: Cost tracker instance
        model: Model to use (gpt-5-mini or gpt-5-nano)
    
    Returns:
        Tuple of (article_dict, error_message)
    """
    # Format the prompt
    prompt = prompt_template.format(
        title=title,
        target_keyword=keyword,
        course=course.upper().replace('_', ' '),
        module=module,
        context=context if context else "(Aucun contexte spécifique disponible - génère un article informatif basé sur tes connaissances)"
    )
    
    try:
        # Build API params - GPT-5 models don't support temperature
        api_params = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": "Tu es un expert en finance canadienne et création de contenu SEO. Réponds uniquement en JSON valide."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "max_completion_tokens": 6000
        }
        
        # Only add temperature for non-GPT-5 models
        if not model.startswith('gpt-5'):
            api_params["temperature"] = 0.7
        
        response = client.chat.completions.create(**api_params)
        
        # Track tokens with detailed logging
        input_tokens = response.usage.prompt_tokens
        output_tokens = response.usage.completion_tokens
        tracker.add_usage(
            model,
            input_tokens,
            output_tokens,
            call_type='chat',
            context={
                'article_index': article_index,
                'keyword': keyword,
                'course': course,
                'module': module,
                'title': title,
                'context_words': len(context.split()) if context else 0
            }
        )
        
        # Parse response
        content = response.choices[0].message.content.strip()
        
        # Try to extract JSON from response
        # Sometimes the model wraps it in ```json ... ```
        json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        if json_match:
            content = json_match.group(1)
        
        # Parse JSON
        article = json.loads(content)
        
        # Validate required fields
        required_fields = ['h1', 'meta_description', 'content', 'word_count']
        missing = [f for f in required_fields if f not in article]
        if missing:
            return None, f"Missing required fields: {missing}"
        
        return article, ""
        
    except json.JSONDecodeError as e:
        return None, f"JSON parse error: {e}"
    except Exception as e:
        return None, f"Generation error: {e}"


def count_words(text: str) -> int:
    """Count words in text, excluding markdown syntax."""
    # Remove markdown syntax
    clean = re.sub(r'[#*`\[\]()]', '', text)
    clean = re.sub(r'\s+', ' ', clean)
    return len(clean.split())


def validate_article(article: Dict, keyword: str) -> Tuple[bool, List[str]]:
    """
    Validate article quality (rule-based).
    
    Returns:
        Tuple of (is_valid, list_of_issues)
    """
    issues = []
    
    # Word count check
    content = article.get('content', '')
    actual_word_count = count_words(content)
    
    if actual_word_count < 800:
        issues.append(f"Too short: {actual_word_count} words (min 800)")
    elif actual_word_count < 1200:
        issues.append(f"Warning: {actual_word_count} words (target 1500-2000)")
    
    # Structure checks
    h2_count = len(re.findall(r'^## ', content, re.MULTILINE))
    if h2_count < 4:
        issues.append(f"Not enough H2 sections: {h2_count} (min 4)")
    
    h3_count = len(re.findall(r'^### ', content, re.MULTILINE))
    if h3_count < h2_count:
        issues.append(f"Not enough H3 sections: {h3_count} (need at least {h2_count})")
    
    # Meta description check
    meta_desc = article.get('meta_description', '')
    if len(meta_desc) < 80:
        issues.append(f"Meta description too short: {len(meta_desc)} (min 80)")
    elif len(meta_desc) < 120 or len(meta_desc) > 180:
        issues.append(f"Warning: Meta description length {len(meta_desc)} (target 140-165)")
    
    # H1 check
    h1 = article.get('h1', '')
    if not h1 or len(h1) < 20:
        issues.append("H1 too short or missing")
    
    # Keyword presence (basic check)
    keyword_lower = keyword.lower()
    content_lower = content.lower()
    if keyword_lower not in content_lower:
        issues.append(f"Target keyword '{keyword}' not found in content")
    
    # Check for placeholders
    placeholder_patterns = [
        r'\[.*?\]',  # [placeholder text]
        r'\{.*?\}',  # {placeholder}
        r'TODO',
        r'FIXME',
        r'INSERT'
    ]
    for pattern in placeholder_patterns:
        if re.search(pattern, content, re.IGNORECASE):
            issues.append(f"Possible placeholder found: {pattern}")
            break
    
    is_valid = len([i for i in issues if not i.startswith('Warning')]) == 0
    return is_valid, issues


def process_single_topic(
    topic_data: Dict,
    prompt_template: str,
    tracker: CostTracker,
    model: str = "gpt-5-mini",
    article_index: Optional[int] = None
) -> Tuple[Optional[Dict], str]:
    """
    Process a single topic and generate an article.
    
    Args:
        topic_data: Dictionary with title, target_keyword, course, module
        prompt_template: The prompt template
        tracker: Cost tracker
        model: Model to use
    
    Returns:
        Tuple of (article_dict, error_message)
    """
    title = topic_data['title']
    keyword = topic_data['target_keyword']
    course = topic_data['course']
    module = topic_data.get('module', 0)
    
    # Safe print for Windows console
    keyword_safe = keyword.encode('ascii', 'replace').decode('ascii')
    print(f"\n  Generating article for: {keyword_safe}")
    print(f"    Course: {course}, Module: {module}")
    
    # Step 1: Get context from Supabase
    print("    Retrieving context...")
    context = search_supabase_context(keyword, course, module, tracker, article_index=article_index)
    context_length = len(context.split()) if context else 0
    print(f"    Retrieved {context_length} words of context")
    
    # Step 2: Generate article
    print(f"    Generating article with {model}...")
    start_time = time.time()
    article, error = generate_article(
        title=title,
        keyword=keyword,
        course=course,
        module=module,
        context=context,
        prompt_template=prompt_template,
        tracker=tracker,
        model=model,
        article_index=article_index
    )
    gen_time = time.time() - start_time
    
    if error:
        print(f"    ERROR: {error}")
        return None, error
    
    print(f"    Generated in {gen_time:.1f}s")
    
    # Step 3: Validate
    print("    Validating...")
    is_valid, issues = validate_article(article, keyword)
    
    if issues:
        for issue in issues:
            prefix = "[WARN]" if issue.startswith('Warning') else "[FAIL]"
            issue_safe = issue.encode('ascii', 'replace').decode('ascii')
            print(f"      {prefix} {issue_safe}")
    
    if is_valid:
        print("    [OK] Article validated")
        # Add metadata
        article['target_keyword'] = keyword
        article['course'] = course
        article['source_module'] = module
        article['slug'] = topic_data.get('slug', '')
        article['actual_word_count'] = count_words(article.get('content', ''))
        return article, ""
    else:
        return None, f"Validation failed: {'; '.join(issues)}"


def load_topics_from_csv(csv_path: Path) -> List[Dict]:
    """Load topics from CSV file."""
    topics = []
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            topics.append({
                'title': row['title'],
                'slug': row['slug'],
                'target_keyword': row['target_keyword'],
                'course': row['course'],
                'module': int(row['module']) if row.get('module') else 0
            })
    return topics


def save_articles_json(articles: List[Dict], output_path: Path):
    """Save generated articles to JSON file."""
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(articles, f, ensure_ascii=False, indent=2)
    print(f"\nSaved {len(articles)} articles to: {output_path}")


def check_lock_file(lock_path: Path) -> Tuple[bool, Optional[str]]:
    """
    Check if a lock file exists and if the process is still running.
    
    Returns:
        Tuple of (is_locked, error_message)
        - is_locked: True if another instance is running
        - error_message: Description of why it's locked (if locked)
    """
    if not lock_path.exists():
        return False, None
    
    try:
        with open(lock_path, 'r', encoding='utf-8') as f:
            lock_data = json.load(f)
        
        pid = lock_data.get('pid')
        timestamp = lock_data.get('timestamp')
        course = lock_data.get('course', 'unknown')
        
        # Check if process is still running
        if PSUTIL_AVAILABLE:
            try:
                process = psutil.Process(pid)
                if process.is_running():
                    # Process is running - this is a real lock
                    start_time = datetime.fromisoformat(timestamp)
                    runtime = datetime.now() - start_time
                    return True, (
                        f"Another instance is already running!\n"
                        f"  Process ID: {pid}\n"
                        f"  Course: {course}\n"
                        f"  Started: {start_time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                        f"  Runtime: {runtime}\n"
                        f"  Lock file: {lock_path}\n"
                        f"\nTo stop it, run: Stop-Process -Id {pid} -Force"
                    )
            except psutil.NoSuchProcess:
                # Process doesn't exist - stale lock
                return False, None
            except psutil.AccessDenied:
                # Can't check process - assume it's running to be safe
                return True, (
                    f"Lock file exists but cannot verify process status.\n"
                    f"  Lock file: {lock_path}\n"
                    f"  PID: {pid}\n"
                    f"  Started: {timestamp}\n"
                    f"\nIf you're sure no instance is running, delete the lock file:\n"
                    f"  Remove-Item '{lock_path}'"
                )
        else:
            # psutil not available - check if it's our own process
            if pid == os.getpid():
                # It's our own lock (shouldn't happen, but handle gracefully)
                return False, None
            else:
                # Can't verify - assume it's running to be safe
                return True, (
                    f"Lock file exists (psutil not available for verification).\n"
                    f"  Lock file: {lock_path}\n"
                    f"  PID: {pid}\n"
                    f"  Started: {timestamp}\n"
                    f"\nIf you're sure no instance is running, delete the lock file:\n"
                    f"  Remove-Item '{lock_path}'\n"
                    f"\nOr install psutil for better lock checking: pip install psutil"
                )
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        # Corrupted lock file - treat as stale
        return False, None
    
    return False, None


def create_lock_file(lock_path: Path, course: str):
    """Create a lock file with current process information."""
    lock_data = {
        'pid': os.getpid(),
        'timestamp': datetime.now().isoformat(),
        'course': course,
        'script': 'generate_articles.py'
    }
    with open(lock_path, 'w', encoding='utf-8') as f:
        json.dump(lock_data, f, indent=2)
    
    # Register cleanup function
    def remove_lock():
        if lock_path.exists():
            try:
                lock_path.unlink()
            except Exception:
                pass  # Ignore errors during cleanup
    
    atexit.register(remove_lock)


def remove_lock_file(lock_path: Path):
    """Remove lock file if it exists."""
    if lock_path.exists():
        try:
            lock_path.unlink()
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(
        description='Generate SEO articles from course topics'
    )
    parser.add_argument('--course', required=True, help='Course name (ccvm_2, negp)')
    parser.add_argument('--topic', help='Generate for a specific topic keyword')
    parser.add_argument('--limit', type=int, help='Limit number of articles to generate')
    parser.add_argument('--model', default='gpt-5-mini', choices=['gpt-5-mini', 'gpt-5-nano'],
                        help='Model to use for generation')
    parser.add_argument('--base-path', help='Base path to project')
    parser.add_argument('--test-topics', action='store_true', help='Use test topics file (topics_test_10.csv)')
    
    args = parser.parse_args()
    
    # Determine base path
    if args.base_path:
        base_path = Path(args.base_path)
    else:
        script_path = Path(__file__).resolve()
        base_path = script_path.parent.parent.parent.parent
    
    print(f"Base path: {base_path}")
    print(f"Course: {args.course}")
    print(f"Model: {args.model}")
    
    # Check for existing lock file (prevent concurrent runs)
    output_dir = base_path / 'courses' / args.course / 'output' / 'seo_articles'
    output_dir.mkdir(parents=True, exist_ok=True)
    lock_path = output_dir / f'.generate_articles_{args.course}.lock'
    
    is_locked, lock_message = check_lock_file(lock_path)
    if is_locked:
        print("\n" + "=" * 70)
        print("ERROR: Script is already running!")
        print("=" * 70)
        print(lock_message)
        print("\nExiting to prevent duplicate API calls and costs.")
        return 1
    
    # Create lock file
    create_lock_file(lock_path, args.course)
    print(f"Lock file created: {lock_path}")
    
    # Load prompt template
    prompt_template = load_prompt_template(base_path)
    
    # Initialize tracker
    tracker = CostTracker()
    
    # Load topics (allow override with test file)
    if '--test-topics' in sys.argv:
        topics_path = base_path / 'courses' / args.course / 'output' / 'seo_articles' / 'topics_test_10.csv'
        if not topics_path.exists():
            topics_path = base_path / 'courses' / args.course / 'output' / 'seo_articles' / f'topics_{args.course}.csv'
    else:
        topics_path = base_path / 'courses' / args.course / 'output' / 'seo_articles' / f'topics_{args.course}.csv'
    
    if not topics_path.exists():
        print(f"Topics file not found: {topics_path}")
        print("Run extract_topics.py first to generate topics.")
        remove_lock_file(lock_path)
        return 1
    
    topics = load_topics_from_csv(topics_path)
    print(f"Loaded {len(topics)} topics from {topics_path}")
    
    # Filter by specific topic if provided
    if args.topic:
        topics = [t for t in topics if args.topic.lower() in t['target_keyword'].lower()]
        if not topics:
            print(f"No topics found matching: {args.topic}")
            remove_lock_file(lock_path)
            return 1
    
    print(f"Processing {len(topics)} topics...")
    
    # Record start time for completion notification
    generation_start_time = datetime.now()
    print(f"\n{'='*70}")
    print(f"GENERATION STARTED: {generation_start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*70}\n")
    
    # Setup output path (output_dir already created above)
    output_path = output_dir / f'articles_{args.course}.json'
    
    # Load existing articles if resuming
    articles = []
    existing_slugs = set()
    if output_path.exists():
        try:
            with open(output_path, 'r', encoding='utf-8') as f:
                articles = json.load(f)
            existing_slugs = {a.get('slug', '') for a in articles}
            print(f"Resuming: Found {len(articles)} existing articles")
        except Exception as e:
            print(f"Could not load existing articles: {e}")
    
    # Filter out topics that already exist
    new_topics = []
    for topic in topics:
        topic_slug = topic.get('slug', '')
        if not topic_slug or topic_slug not in existing_slugs:
            new_topics.append(topic)
        else:
            kw_safe = topic['target_keyword'][:50].encode('ascii', 'replace').decode('ascii')
            print(f"  Skipping (already exists): {kw_safe}")
    
    print(f"\nFound {len(new_topics)} new topics to generate (out of {len(topics)} total)")
    
    # Apply limit to NEW topics only
    if args.limit:
        new_topics = new_topics[:args.limit]
        print(f"Limiting to {args.limit} new articles")
    
    if not new_topics:
        print("\nNo new topics to generate. All requested topics already exist.")
        remove_lock_file(lock_path)
        return 0
    
    print(f"Generating {len(new_topics)} new articles...\n")
    
    failed = []
    
    for i, topic in enumerate(new_topics, 1):
        # This should not happen since we filtered above, but keep as safety check
        topic_slug = topic.get('slug', '')
        if topic_slug and topic_slug in existing_slugs:
            kw_safe = topic['target_keyword'][:50].encode('ascii', 'replace').decode('ascii')
            print(f"\n[{i}/{len(new_topics)}] SKIP (already exists): {kw_safe}")
            continue
        
        # Safe print for Windows console
        keyword_display = topic['target_keyword'].encode('ascii', 'replace').decode('ascii')
        print(f"\n[{i}/{len(new_topics)}] {keyword_display}")
        sys.stdout.flush()  # Ensure progress is visible immediately
        
        article, error = process_single_topic(
            topic,
            prompt_template,
            tracker,
            model=args.model,
            article_index=i
        )
        
        if article:
            articles.append(article)
            existing_slugs.add(article.get('slug', ''))
            
            # Save incrementally every 5 articles
            if len(articles) % 5 == 0:
                save_articles_json(articles, output_path)
                print(f"    [CHECKPOINT] Saved {len(articles)} articles")
        else:
            failed.append({
                'topic': topic['target_keyword'],
                'error': error
            })
        
        # Rate limiting
        if i < len(new_topics):
            time.sleep(1.5)
    
    # Final save
    if articles:
        save_articles_json(articles, output_path)
    
    if failed:
        failed_path = output_dir / f'failed_{args.course}.json'
        with open(failed_path, 'w', encoding='utf-8') as f:
            json.dump(failed, f, ensure_ascii=False, indent=2)
        print(f"Saved {len(failed)} failed topics to: {failed_path}")
    
    # Save detailed cost log
    cost_log_path = output_dir / f'cost_log_{args.course}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
    tracker.save_log(str(cost_log_path))
    print(f"\nSaved detailed cost log to: {cost_log_path}")
    
    # Calculate runtime
    generation_end_time = datetime.now()
    total_runtime = generation_end_time - generation_start_time
    
    # Get cost breakdown for completion marker
    tokens = tracker.get_token_summary()
    costs = tracker.get_cost_breakdown()
    
    # Create completion marker file
    completion_marker = output_dir / f'.generation_complete_{args.course}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.txt'
    with open(completion_marker, 'w', encoding='utf-8') as f:
        f.write(f"Generation completed: {generation_end_time.isoformat()}\n")
        f.write(f"Articles generated: {len(articles)}\n")
        f.write(f"Articles failed: {len(failed)}\n")
        f.write(f"Total runtime: {total_runtime}\n")
        f.write(f"Output file: {output_path}\n")
        f.write(f"\nCost Summary:\n")
        f.write(f"  Total cost: ${costs['total']:.6f}\n")
        f.write(f"  Total tokens: {tokens['total']:,}\n")
        if tokens['gpt5_mini_input'] > 0 or tokens['gpt5_mini_output'] > 0:
            f.write(f"  GPT-5-mini: {tokens['gpt5_mini_input']:,} in + {tokens['gpt5_mini_output']:,} out = ${costs['gpt5_mini_total']:.6f}\n")
        if tokens['embedding'] > 0:
            f.write(f"  Embeddings: {tokens['embedding']:,} tokens = ${costs['embedding']:.6f}\n")
        if len(articles) > 0:
            cost_per_article = costs['total'] / len(articles)
            f.write(f"  Cost per article: ${cost_per_article:.6f}\n")
    
    # Calculate how many new articles were actually generated this run
    articles_before = len(articles) - (len(new_topics) - len(failed))
    new_articles_count = len(articles) - articles_before
    
    # Print summary
    print("\n" + "=" * 70)
    print("GENERATION SUMMARY")
    print("=" * 70)
    print(f"  New topics processed: {len(new_topics)}")
    print(f"  New articles generated: {new_articles_count}")
    print(f"  Failed: {len(failed)}")
    print(f"  Total articles in file: {len(articles)}")
    
    if articles:
        avg_words = sum(a.get('actual_word_count', 0) for a in articles) / len(articles)
        print(f"  Average word count: {avg_words:.0f}")
    
    # Print cost summary (will be shown again in completion details with more detail)
    tracker.print_summary()
    
    # Print per-article statistics
    if tracker.api_calls:
        chat_calls = [c for c in tracker.api_calls if c['call_type'] == 'chat']
        embedding_calls = [c for c in tracker.api_calls if c['call_type'] == 'embedding']
        if chat_calls:
            avg_input = sum(c['input_tokens'] for c in chat_calls) / len(chat_calls)
            avg_output = sum(c['output_tokens'] for c in chat_calls) / len(chat_calls)
            print(f"\n  Per-article token usage (from {len(chat_calls)} articles):")
            print(f"    Average input:  {avg_input:,.0f} tokens")
            print(f"    Average output: {avg_output:,.0f} tokens")
            print(f"    Average total:  {avg_input + avg_output:,.0f} tokens")
        if embedding_calls:
            avg_embedding = sum(c['input_tokens'] for c in embedding_calls) / len(embedding_calls)
            print(f"\n  Per-article embedding usage (from {len(embedding_calls)} calls):")
            print(f"    Average: {avg_embedding:,.0f} tokens")
    
    # Print completion message with clear visual indicators
    # Use ASCII-safe characters for Windows console compatibility
    print("\n\n")
    # Print multiple times to ensure visibility
    for _ in range(3):
        print("=" * 70)
        print(" " * 20 + "[*] GENERATION COMPLETE! [*]")
        print("=" * 70)
        print()
        sys.stdout.flush()
    print("=" * 70)
    print("COMPLETION DETAILS")
    print("=" * 70)
    print(f"  Started:     {generation_start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Finished:    {generation_end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Total Runtime: {total_runtime}")
    print(f"  Articles Generated: {len(articles)}")
    print(f"  Articles Failed: {len(failed)}")
    print()
    print("=" * 70)
    print("TOKEN USAGE BY MODEL")
    print("(Token counts from actual API responses, costs calculated)")
    print("=" * 70)
    
    # GPT-5-nano breakdown
    if tokens['gpt5_nano_input'] > 0 or tokens['gpt5_nano_output'] > 0:
        print(f"\n  GPT-5-nano:")
        print(f"    Input:  {tokens['gpt5_nano_input']:>10,} tokens = ${costs['gpt5_nano_input']:.6f}")
        print(f"    Output: {tokens['gpt5_nano_output']:>10,} tokens = ${costs['gpt5_nano_output']:.6f}")
        print(f"    Subtotal:  {tokens['gpt5_nano_input'] + tokens['gpt5_nano_output']:>10,} tokens = ${costs['gpt5_nano_total']:.6f}")
    
    # GPT-5-mini breakdown
    if tokens['gpt5_mini_input'] > 0 or tokens['gpt5_mini_output'] > 0:
        print(f"\n  GPT-5-mini:")
        print(f"    Input:  {tokens['gpt5_mini_input']:>10,} tokens = ${costs['gpt5_mini_input']:.6f}")
        print(f"    Output: {tokens['gpt5_mini_output']:>10,} tokens = ${costs['gpt5_mini_output']:.6f}")
        print(f"    Subtotal:  {tokens['gpt5_mini_input'] + tokens['gpt5_mini_output']:>10,} tokens = ${costs['gpt5_mini_total']:.6f}")
    
    # Embedding breakdown
    if tokens['embedding'] > 0:
        print(f"\n  text-embedding-3-small:")
        print(f"    Tokens: {tokens['embedding']:>10,} tokens = ${costs['embedding']:.6f}")
    
    print()
    print("-" * 70)
    print(f"  GRAND TOTAL: {tokens['total']:>10,} tokens = ${costs['total']:.6f}")
    if len(articles) > 0:
        cost_per_article = costs['total'] / len(articles)
        print(f"  Cost per article: ${cost_per_article:.6f}")
    print("=" * 70)
    print()
    print("=" * 70)
    print("FILES")
    print("=" * 70)
    print(f"  Output File: {output_path}")
    print(f"  Cost Log:    {cost_log_path}")
    print(f"  Completion Marker: {completion_marker}")
    print("=" * 70)
    print()
    
    # Flush output BEFORE beep to ensure completion message is visible
    sys.stdout.flush()
    sys.stderr.flush()
    
    # System beep/notification (Windows) - play AFTER flushing output
    try:
        import winsound
        # Play a distinctive completion sound (two-tone beep)
        winsound.Beep(800, 300)   # Lower tone
        time.sleep(0.1)
        winsound.Beep(1000, 400)  # Higher tone
        time.sleep(0.1)
        winsound.Beep(1200, 300)  # Final higher tone for emphasis
    except (ImportError, Exception):
        # On non-Windows or if winsound not available, use print bell
        print("\a\a\a")  # ASCII bell character (may not work in all terminals)
    
    # Final flush after beep
    sys.stdout.flush()
    sys.stderr.flush()
    
    # Create a prominent completion summary file for easy visibility
    summary_file = output_dir / f'COMPLETION_SUMMARY_{args.course}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.txt'
    with open(summary_file, 'w', encoding='utf-8') as f:
        f.write("=" * 70 + "\n")
        f.write(" " * 20 + "GENERATION COMPLETE!\n")
        f.write("=" * 70 + "\n\n")
        f.write(f"Course: {args.course.upper()}\n")
        f.write(f"Completed: {generation_end_time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Runtime: {total_runtime}\n\n")
        f.write(f"Articles Generated: {len(articles)}\n")
        f.write(f"Articles Failed: {len(failed)}\n\n")
        f.write("=" * 70 + "\n")
        f.write("COST SUMMARY\n")
        f.write("=" * 70 + "\n")
        f.write(f"Total Cost: ${costs['total']:.6f}\n")
        f.write(f"Total Tokens: {tokens['total']:,}\n\n")
        if tokens['gpt5_mini_input'] > 0 or tokens['gpt5_mini_output'] > 0:
            f.write(f"GPT-5-mini:\n")
            f.write(f"  Input:  {tokens['gpt5_mini_input']:>10,} tokens = ${costs['gpt5_mini_input']:.6f}\n")
            f.write(f"  Output: {tokens['gpt5_mini_output']:>10,} tokens = ${costs['gpt5_mini_output']:.6f}\n")
            f.write(f"  Total:  ${costs['gpt5_mini_total']:.6f}\n\n")
        if tokens['embedding'] > 0:
            f.write(f"Embeddings: {tokens['embedding']:>10,} tokens = ${costs['embedding']:.6f}\n\n")
        if len(articles) > 0:
            cost_per_article = costs['total'] / len(articles)
            f.write(f"Cost per article: ${cost_per_article:.6f}\n")
        f.write("=" * 70 + "\n\n")
        f.write(f"Output File: {output_path}\n")
        f.write(f"Cost Log: {cost_log_path}\n")
        f.write(f"Completion Marker: {completion_marker}\n")
        f.write("=" * 70 + "\n")
    
    # Print location of summary file prominently
    print("\n" + "!" * 70)
    print("!" * 70)
    print(f"  COMPLETION SUMMARY SAVED TO: {summary_file.name}")
    print("!" * 70)
    print("!" * 70)
    sys.stdout.flush()
    
    # Lock file will be removed by atexit handler
    return 0


if __name__ == '__main__':
    # Determine lock path for cleanup (will be set in main)
    lock_path = None
    try:
        exit_code = main()
        sys.exit(exit_code if exit_code is not None else 0)
    except KeyboardInterrupt:
        print("\n\nInterrupted by user. Cleaning up...")
        # Lock file will be cleaned up by atexit handler
        sys.exit(1)
    except Exception as e:
        print(f"\n\nFatal error: {e}")
        import traceback
        traceback.print_exc()
        # Lock file will be cleaned up by atexit handler
        sys.exit(1)
