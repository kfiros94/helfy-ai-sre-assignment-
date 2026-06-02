#!/usr/bin/env python3
"""
AI Observability Service for Shop Backend
Answers natural-language SRE questions using Prometheus and Elasticsearch
"""

import os
import sys
import json
import requests
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from flask import Flask, request, jsonify

# Configuration
OPENROUTER_API_KEY = os.getenv('OPENROUTER_API_KEY', '')
OPENROUTER_MODEL = os.getenv('OPENROUTER_MODEL', 'anthropic/claude-3.5-sonnet')
PROMETHEUS_URL = os.getenv('PROMETHEUS_URL', 'http://prometheus:9090')
ELASTICSEARCH_URL = os.getenv('ELASTICSEARCH_URL', 'http://elasticsearch:9200')

MAX_TOOL_CALLS = 4

# Metric catalog
METRIC_CATALOG = """
Available Metrics:
- shop_http_requests_total: Total HTTP requests by method, route, status_code
- shop_http_request_duration_seconds: HTTP request duration histogram by method, route, status_code
- shop_checkout_attempts_total: Checkout attempts by result, error_code
- shop_checkout_duration_seconds: Checkout duration histogram by result
- shop_payment_attempts_total: Payment attempts by result, provider, error_code
- shop_payment_duration_seconds: Payment duration histogram by result, provider
- shop_related_products_duration_seconds: Related products query duration histogram

Log Events:
- http_request: All HTTP requests with method, route, status_code, duration_ms
- checkout_succeeded/checkout_failed: Checkout events with order_id, total_cents, error_code
- payment_succeeded/payment_failed: Payment events with provider, order_id, amount_cents, error_code
- related_products_query: Product query with product_id, result_count, duration_ms
- slow_query: Queries exceeding 1000ms threshold
"""


def format_prometheus_result(result: List[Dict[str, Any]]) -> str:
    """Format Prometheus results in a compact, readable way"""
    if not result:
        return "No results"
    
    lines = []
    for item in result:
        metric = item.get('metric', {})
        value = item.get('value', 'N/A')
        
        # Try to parse value as float for better formatting
        try:
            value_float = float(value)
            if value_float == 0:
                continue  # Skip zero values
            value_str = f"{value_float:.2f}" if value_float < 1000 else f"{int(value_float)}"
        except (ValueError, TypeError):
            value_str = str(value)
        
        # Format metric labels
        labels = ', '.join([f"{k}={v}" for k, v in metric.items() if k != '__name__'])
        if labels:
            lines.append(f"  {labels}: {value_str}")
        else:
            lines.append(f"  value: {value_str}")
    
    return '\n'.join(lines) if lines else "All values are 0 or empty"


def format_log_entries(logs: List[Dict[str, Any]], max_entries: int = 10) -> str:
    """Format log entries in a compact way"""
    if not logs:
        return "No log entries found"
    
    lines = []
    for i, log in enumerate(logs[:max_entries]):
        timestamp = log.get('timestamp', 'N/A')
        level = log.get('level', 'info')
        event = log.get('event', log.get('message', 'N/A'))
        
        # Extract key fields
        details = []
        if 'status_code' in log:
            details.append(f"status={log['status_code']}")
        if 'error_code' in log:
            details.append(f"error={log['error_code']}")
        if 'route' in log:
            details.append(f"route={log['route']}")
        if 'provider' in log:
            details.append(f"provider={log['provider']}")
        
        detail_str = f" ({', '.join(details)})" if details else ""
        lines.append(f"  [{timestamp}] {level}: {event}{detail_str}")
    
    if len(logs) > max_entries:
        lines.append(f"  ... and {len(logs) - max_entries} more entries")
    
    return '\n'.join(lines)


# Tools implementation
def query_prometheus(query: str) -> Dict[str, Any]:
    """Query Prometheus instant query API"""
    try:
        url = f"{PROMETHEUS_URL}/api/v1/query"
        response = requests.get(url, params={'query': query}, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        if data['status'] != 'success':
            return {'error': 'Prometheus query failed', 'details': data}
        
        result = data['data']['result']
        # Simplify output
        simplified = []
        for item in result:
            simplified.append({
                'metric': item.get('metric', {}),
                'value': item.get('value', [None, None])[1]
            })
        
        formatted = format_prometheus_result(simplified)
        return {
            'success': True, 
            'result_count': len(simplified), 
            'results': simplified,
            'formatted': formatted
        }
    except Exception as e:
        return {'error': str(e)}


def search_logs(query: str, size: int = 10) -> Dict[str, Any]:
    """Search Elasticsearch logs"""
    try:
        url = f"{ELASTICSEARCH_URL}/shop-logs/_search"
        body = {
            "size": size,
            "sort": [{"timestamp": {"order": "desc"}}],
            "query": {
                "query_string": {
                    "query": query,
                    "default_field": "*"
                }
            }
        }
        
        response = requests.post(url, json=body, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        hits = data.get('hits', {}).get('hits', [])
        logs = [hit['_source'] for hit in hits]
        
        formatted = format_log_entries(logs, max_entries=10)
        return {
            'success': True, 
            'count': len(logs), 
            'logs': logs,
            'formatted': formatted
        }
    except Exception as e:
        return {'error': str(e)}


def list_recent_errors(minutes: int = 15) -> Dict[str, Any]:
    """List recent errors and warnings from logs"""
    try:
        url = f"{ELASTICSEARCH_URL}/shop-logs/_search"
        now = datetime.utcnow()
        since = now - timedelta(minutes=minutes)
        
        body = {
            "size": 50,
            "sort": [{"timestamp": {"order": "desc"}}],
            "query": {
                "bool": {
                    "must": [
                        {
                            "range": {
                                "timestamp": {
                                    "gte": since.isoformat() + "Z"
                                }
                            }
                        }
                    ],
                    "should": [
                        {"term": {"level": "error"}},
                        {"term": {"level": "warn"}},
                        {"range": {"status_code": {"gte": 400}}},
                        {"exists": {"field": "error_code"}}
                    ],
                    "minimum_should_match": 1
                }
            }
        }
        
        response = requests.post(url, json=body, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        hits = data.get('hits', {}).get('hits', [])
        errors = [hit['_source'] for hit in hits]
        
        formatted = format_log_entries(errors, max_entries=20)
        return {
            'success': True, 
            'count': len(errors), 
            'errors': errors,
            'formatted': formatted
        }
    except Exception as e:
        return {'error': str(e)}


def get_metric_catalog() -> Dict[str, Any]:
    """Return catalog of available metrics and log events"""
    return {'success': True, 'catalog': METRIC_CATALOG}


def run_preflight_checks(minutes: int = 15) -> Dict[str, Any]:
    """Run deterministic preflight checks for common anomalies"""
    results = {
        'http_errors': None,
        'payment_failures': None,
        'checkout_failures': None,
        'error_logs': None
    }
    
    # Check HTTP errors
    http_errors = query_prometheus(
        f'sum(increase(shop_http_requests_total{{status_code=~"4..|5.."}}[{minutes}m])) by (route, status_code)'
    )
    results['http_errors'] = http_errors
    
    # Check payment failures
    payment_failures = query_prometheus(
        f'sum(increase(shop_payment_attempts_total{{result="failure"}}[{minutes}m])) by (provider, error_code)'
    )
    results['payment_failures'] = payment_failures
    
    # Check checkout failures
    checkout_failures = query_prometheus(
        f'sum(increase(shop_checkout_attempts_total{{result="failure"}}[{minutes}m])) by (error_code)'
    )
    results['checkout_failures'] = checkout_failures
    
    # Check recent errors in logs
    recent_errors = list_recent_errors(minutes)
    results['error_logs'] = recent_errors
    
    return results


def build_evidence_summary(preflight_results: Dict[str, Any], minutes: int = 15) -> str:
    """Convert preflight check results into a compact evidence summary"""
    lines = []
    lines.append(f"=== EVIDENCE SUMMARY (last {minutes} minutes) ===\n")
    
    # HTTP Errors
    lines.append("1. HTTP Errors (4xx/5xx):")
    http_errors = preflight_results.get('http_errors', {})
    if http_errors.get('success'):
        formatted = http_errors.get('formatted', 'No results')
        if formatted == "All values are 0 or empty" or formatted == "No results":
            lines.append("  EMPTY - No HTTP errors detected")
        else:
            lines.append(formatted)
    else:
        lines.append(f"  ERROR - Could not query: {http_errors.get('error', 'Unknown')}")
    
    # Payment Failures
    lines.append("\n2. Payment Failures:")
    payment_failures = preflight_results.get('payment_failures', {})
    if payment_failures.get('success'):
        formatted = payment_failures.get('formatted', 'No results')
        if formatted == "All values are 0 or empty" or formatted == "No results":
            lines.append("  EMPTY - No payment failures detected")
        else:
            lines.append(formatted)
    else:
        lines.append(f"  ERROR - Could not query: {payment_failures.get('error', 'Unknown')}")
    
    # Checkout Failures
    lines.append("\n3. Checkout Failures:")
    checkout_failures = preflight_results.get('checkout_failures', {})
    if checkout_failures.get('success'):
        formatted = checkout_failures.get('formatted', 'No results')
        if formatted == "All values are 0 or empty" or formatted == "No results":
            lines.append("  EMPTY - No checkout failures detected")
        else:
            lines.append(formatted)
    else:
        lines.append(f"  ERROR - Could not query: {checkout_failures.get('error', 'Unknown')}")
    
    # Error Logs
    lines.append("\n4. Recent Error/Warning Logs:")
    error_logs = preflight_results.get('error_logs', {})
    if error_logs.get('success'):
        count = error_logs.get('count', 0)
        if count == 0:
            lines.append("  EMPTY - No error or warning logs found")
        else:
            lines.append(f"  Found {count} error/warning entries:")
            lines.append(error_logs.get('formatted', 'No details'))
    else:
        lines.append(f"  ERROR - Could not query: {error_logs.get('error', 'Unknown')}")
    
    lines.append("\n" + "="*50)
    
    return '\n'.join(lines)


# Tool registry
TOOLS = {
    'query_prometheus': query_prometheus,
    'search_logs': search_logs,
    'list_recent_errors': list_recent_errors,
    'get_metric_catalog': get_metric_catalog,
}

TOOL_DESCRIPTIONS = [
    {
        "name": "query_prometheus",
        "description": "Query Prometheus metrics using PromQL. Returns metric values.",
        "parameters": {
            "query": "PromQL query string (e.g., 'sum(rate(shop_http_requests_total[15m])) by (status_code)')"
        }
    },
    {
        "name": "search_logs",
        "description": "Search Elasticsearch logs with a query string. Returns recent matching logs.",
        "parameters": {
            "query": "Search query (e.g., 'event:payment_failed', 'error_code:payment_declined')",
            "size": "Number of results to return (default 10)"
        }
    },
    {
        "name": "list_recent_errors",
        "description": "List recent errors, warnings, and HTTP errors from logs.",
        "parameters": {
            "minutes": "Time window in minutes (default 15)"
        }
    },
    {
        "name": "get_metric_catalog",
        "description": "Get a catalog of available metrics and log events to understand what data is available.",
        "parameters": {}
    }
]


def call_openrouter(messages: List[Dict[str, str]]) -> Dict[str, Any]:
    """Call OpenRouter API"""
    if not OPENROUTER_API_KEY:
        raise ValueError("OPENROUTER_API_KEY environment variable is required")
    
    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    
    payload = {
        "model": OPENROUTER_MODEL,
        "messages": messages,
    }
    
    response = requests.post(url, headers=headers, json=payload, timeout=60)
    response.raise_for_status()
    return response.json()


def run_investigation(question: str) -> str:
    """Run an AI-powered investigation using tool loop"""
    
    # Always run preflight checks first for deterministic evidence
    print("Running deterministic preflight checks...\n")
    preflight_data = run_preflight_checks(15)
    evidence_summary = build_evidence_summary(preflight_data, 15)
    print(evidence_summary)
    print("\nAnalyzing with AI...\n")
    
    system_prompt = f"""You are an expert SRE assistant for an eCommerce shop backend. You help on-call engineers investigate issues.

CRITICAL RULES - YOU MUST STRICTLY FOLLOW THESE:
1. NEVER invent metrics, logs, services, or root causes that are not explicitly shown in the evidence
2. ONLY use values and information found in the evidence summary provided
3. If evidence shows "EMPTY" or "No results" or "All values are 0", you MUST state that explicitly
4. If a result is empty, say "No [X] detected" - do not speculate about causes
5. Do NOT mention services that do not exist in this project
   - Services that exist: backend, mysql, prometheus, elasticsearch, grafana, ai-observer
   - Do NOT mention: redis, kafka, rabbitmq, microservices, API gateway, load balancer, etc.
6. If all evidence is clean (all EMPTY), your answer MUST be: "No clear anomaly detected"
7. ONLY claim issues (spikes, failures, errors) if the evidence explicitly shows non-zero values
8. Always cite actual numeric values from the evidence in your answer
9. Do not use tools unless you need additional specific information beyond the preflight checks
10. Be conservative - if unsure, say "No clear anomaly detected"

Available tools (use only if needed for additional investigation):
{json.dumps(TOOL_DESCRIPTIONS, indent=2)}

When you need to use a tool, respond with EXACTLY this JSON format on a single line:
{{"tool": "tool_name", "args": {{"param": "value"}}}}

REQUIRED FINAL ANSWER FORMAT:
FINAL ANSWER:
- Summary: [One sentence: anomaly detected or no anomaly detected]
- Evidence checked:
  * HTTP errors (4xx/5xx): [state exactly what evidence shows - "EMPTY" or specific counts]
  * Payment failures: [state exactly what evidence shows - "EMPTY" or specific counts]
  * Checkout failures: [state exactly what evidence shows - "EMPTY" or specific counts]
  * Error logs: [state exactly what evidence shows - "EMPTY" or specific counts]
- Likely cause: [ONLY if evidence supports it, otherwise say "N/A - no anomaly detected"]
- Suggested action: [Specific action if issue found, otherwise "No action needed - system operating normally"]

Current question: {question}
"""
    
    initial_context = f"""{question}

EVIDENCE SUMMARY (from deterministic preflight checks):
{evidence_summary}

Based ONLY on the evidence above, provide your FINAL ANSWER. Do not invent or assume anything not shown in the evidence."""
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": initial_context}
    ]
    
    conversation_log = []
    tool_calls = 0
    
    while tool_calls < MAX_TOOL_CALLS:
        try:
            response = call_openrouter(messages)
            assistant_message = response['choices'][0]['message']['content']
            
            conversation_log.append(f"\n[Assistant]: {assistant_message}")
            messages.append({"role": "assistant", "content": assistant_message})
            
            # Check if this is a tool call
            if assistant_message.strip().startswith('{') and '"tool"' in assistant_message:
                try:
                    # Extract JSON (handle potential markdown code blocks)
                    json_str = assistant_message.strip()
                    if '```' in json_str:
                        json_str = json_str.split('```')[1]
                        if json_str.startswith('json'):
                            json_str = json_str[4:]
                    json_str = json_str.strip()
                    
                    tool_call = json.loads(json_str)
                    tool_name = tool_call.get('tool')
                    tool_args = tool_call.get('args', {})
                    
                    if tool_name in TOOLS:
                        conversation_log.append(f"\n[Tool Call]: {tool_name}({tool_args})")
                        result = TOOLS[tool_name](**tool_args)
                        
                        # Use formatted output for better readability
                        if 'formatted' in result:
                            result_str = f"Result: {result.get('formatted')}"
                        else:
                            result_str = json.dumps(result, indent=2)
                        
                        conversation_log.append(f"\n[Tool Result]: {result_str}")
                        
                        messages.append({"role": "user", "content": f"Tool result:\n{result_str}"})
                        tool_calls += 1
                        continue
                except json.JSONDecodeError:
                    pass
            
            # Check if this is a final answer
            if 'FINAL ANSWER' in assistant_message.upper():
                return assistant_message
            
            # If not a tool call or final answer, prompt for final answer
            messages.append({"role": "user", "content": "Please provide your FINAL ANSWER based ONLY on the evidence shown above. Do not invent or assume anything not in the tool results."})
                
        except Exception as e:
            error_msg = f"Error during investigation: {str(e)}"
            conversation_log.append(f"\n[Error]: {error_msg}")
            return f"Investigation failed: {error_msg}\n\nConversation log:\n{''.join(conversation_log)}"
    
    return f"Investigation reached maximum tool calls ({MAX_TOOL_CALLS}). Partial results:\n{''.join(conversation_log)}"


# Flask server for HTTP API
app = Flask(__name__)

@app.route('/ask', methods=['POST'])
def ask():
    """HTTP endpoint for asking questions"""
    data = request.get_json()
    question = data.get('question', '')
    
    if not question:
        return jsonify({'error': 'question parameter is required'}), 400
    
    try:
        answer = run_investigation(question)
        return jsonify({'question': question, 'answer': answer})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({'status': 'ok', 'service': 'ai-observer'})


def main():
    """Main entry point"""
    if not OPENROUTER_API_KEY:
        print("ERROR: OPENROUTER_API_KEY environment variable is required", file=sys.stderr)
        print("Please set it in your .env file or environment", file=sys.stderr)
        sys.exit(1)
    
    # Check if running as server or CLI
    if len(sys.argv) > 1 and sys.argv[1] == '--server':
        print(f"Starting AI Observer HTTP server on port 8080...")
        print(f"Using model: {OPENROUTER_MODEL}")
        print(f"Prometheus: {PROMETHEUS_URL}")
        print(f"Elasticsearch: {ELASTICSEARCH_URL}")
        app.run(host='0.0.0.0', port=8080)
    elif len(sys.argv) > 1:
        # CLI mode
        question = ' '.join(sys.argv[1:])
        print(f"Question: {question}\n")
        print("Investigating...\n")
        answer = run_investigation(question)
        print("\n" + "="*50)
        print(answer)
    else:
        print("Usage:")
        print("  CLI mode: python main.py \"your question here\"")
        print("  Server mode: python main.py --server")
        sys.exit(1)


if __name__ == '__main__':
    main()
