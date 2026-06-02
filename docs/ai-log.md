# AI Observer Documentation

Comprehensive guide to the AI-powered observability assistant.

## Overview

The AI Observer is an LLM-powered service that investigates incidents by querying Prometheus metrics and Elasticsearch logs. It provides natural-language answers to SRE questions like "Is anything unusual happening?" or "Why are payments failing?"

## Architecture

```
┌─────────────┐
│   User      │
│  Question   │
└──────┬──────┘
       │
       ▼
┌─────────────────────────────────────────┐
│         AI Observer Service             │
│  ┌───────────────────────────────────┐  │
│  │  1. Preflight Checks              │  │
│  │     - HTTP errors                 │  │
│  │     - Payment failures            │  │
│  │     - Checkout failures           │  │
│  │     - Error logs                  │  │
│  └───────────────────────────────────┘  │
│  ┌───────────────────────────────────┐  │
│  │  2. Evidence Summary              │  │
│  │     - Format results              │  │
│  │     - Mark empty results          │  │
│  └───────────────────────────────────┘  │
│  ┌───────────────────────────────────┐  │
│  │  3. LLM Analysis                  │  │
│  │     - Send evidence to LLM        │  │
│  │     - Apply strict rules          │  │
│  │     - Generate structured answer  │  │
│  └───────────────────────────────────┘  │
└────┬──────────────────────────┬─────────┘
     │                          │
     ▼                          ▼
┌──────────┐              ┌──────────────┐
│Prometheus│              │Elasticsearch │
│  Metrics │              │     Logs     │
└──────────┘              └──────────────┘
```

## Key Features

### 1. Deterministic Preflight Checks

Before invoking the LLM, the AI Observer runs deterministic checks for common issues:

- **HTTP Errors**: 4xx and 5xx status codes by route
- **Payment Failures**: Failed payments by provider and error code
- **Checkout Failures**: Failed checkouts by error code
- **Error Logs**: Recent error and warning logs from Elasticsearch

This ensures the LLM has concrete evidence to work with.

### 2. Explicit Empty Markers

When no issues are detected, the evidence summary explicitly states "EMPTY" rather than omitting the section. This prevents the LLM from hallucinating problems.

Example:
```
1. HTTP Errors (4xx/5xx):
  EMPTY - No HTTP errors detected

2. Payment Failures:
  EMPTY - No payment failures detected
```

### 3. Anti-Hallucination Rules

The AI Observer uses strict system prompts to prevent hallucination:

- **Never invent** metrics, logs, or services not in evidence
- **Only use** values explicitly shown in evidence
- **State "EMPTY"** when results are empty
- **Do not speculate** about causes without evidence
- **Only mention** services that exist (backend, mysql, prometheus, elasticsearch, grafana)
- **Be conservative**: Say "No clear anomaly detected" when unsure

### 4. Structured Output Format

All answers follow a consistent format:

```
FINAL ANSWER:
- Summary: [One sentence: anomaly detected or no anomaly detected]
- Evidence checked:
  * HTTP errors (4xx/5xx): [exact evidence]
  * Payment failures: [exact evidence]
  * Checkout failures: [exact evidence]
  * Error logs: [exact evidence]
- Likely cause: [only if evidence supports it]
- Suggested action: [specific action or "No action needed"]
```

## Usage

### CLI Mode

Run investigations from the command line:

```bash
# Basic question
docker compose exec ai-observer python main.py "Is anything unusual happening?"

# Specific investigation
docker compose exec ai-observer python main.py "Are there any payment failures?"

# Time-based query
docker compose exec ai-observer python main.py "Show me HTTP errors in the last 15 minutes"
```

### HTTP API Mode

The AI Observer also runs as an HTTP service on port 8081:

```bash
# POST to /ask endpoint
curl -X POST http://localhost:8081/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "Is anything unusual happening?"}'

# Health check
curl http://localhost:8081/health
```

### Response Format

```json
{
  "question": "Is anything unusual happening?",
  "answer": "FINAL ANSWER:\n- Summary: No clear anomaly detected\n..."
}
```

## Configuration

### Environment Variables

Set in `.env` file:

```bash
# Required: OpenRouter API key
OPENROUTER_API_KEY=your_api_key_here

# Optional: Model selection (default: anthropic/claude-3.5-sonnet)
OPENROUTER_MODEL=anthropic/claude-3.5-sonnet

# Internal URLs (set automatically in docker-compose.yml)
PROMETHEUS_URL=http://prometheus:9090
ELASTICSEARCH_URL=http://elasticsearch:9200
```

### Supported Models

The AI Observer uses OpenRouter, which supports many models:

- `anthropic/claude-3.5-sonnet` (recommended, default)
- `openai/gpt-4`
- `openai/gpt-4-turbo`
- `google/gemini-pro`

See https://openrouter.ai/models for full list.

### Time Windows

Default time window is 15 minutes. This can be adjusted in the code:

```python
# In main.py
preflight_data = run_preflight_checks(15)  # 15 minutes
```

## Example Scenarios

### Scenario 1: Clean System

**Question:** "Is anything unusual happening?"

**Evidence:**
```
1. HTTP Errors (4xx/5xx):
  EMPTY - No HTTP errors detected

2. Payment Failures:
  EMPTY - No payment failures detected

3. Checkout Failures:
  EMPTY - No checkout failures detected

4. Recent Error/Warning Logs:
  EMPTY - No error or warning logs found
```

**Answer:**
```
FINAL ANSWER:
- Summary: No clear anomaly detected
- Evidence checked:
  * HTTP errors (4xx/5xx): EMPTY - No HTTP errors detected
  * Payment failures: EMPTY - No payment failures detected
  * Checkout failures: EMPTY - No checkout failures detected
  * Error logs: EMPTY - No error or warning logs found
- Likely cause: N/A - no anomaly detected
- Suggested action: No action needed - system operating normally
```

### Scenario 2: HTTP 404 Errors

**Question:** "Are there any errors?"

**Evidence:**
```
1. HTTP Errors (4xx/5xx):
  route=/api/nonexistent, status_code=404: 12

2. Payment Failures:
  EMPTY - No payment failures detected

3. Checkout Failures:
  EMPTY - No checkout failures detected

4. Recent Error/Warning Logs:
  Found 12 error/warning entries:
  [2026-06-02T13:05:23.456Z] info: http_request (status=404, route=/api/nonexistent)
  ...
```

**Answer:**
```
FINAL ANSWER:
- Summary: HTTP 404 errors detected on /api/nonexistent endpoint
- Evidence checked:
  * HTTP errors (4xx/5xx): 12 requests to /api/nonexistent returned 404
  * Payment failures: EMPTY - No payment failures detected
  * Checkout failures: EMPTY - No checkout failures detected
  * Error logs: 12 HTTP 404 entries for /api/nonexistent
- Likely cause: Client requests to non-existent API endpoint
- Suggested action: Investigate client code or API documentation; no immediate escalation required as core business functions are unaffected
```

### Scenario 3: Payment Failures

**Question:** "Why are payments failing?"

**Evidence:**
```
1. HTTP Errors (4xx/5xx):
  EMPTY - No HTTP errors detected

2. Payment Failures:
  provider=mock_provider, error_code=payment_declined: 8
  provider=mock_provider, error_code=insufficient_funds: 3

3. Checkout Failures:
  EMPTY - No checkout failures detected

4. Recent Error/Warning Logs:
  Found 11 error/warning entries:
  [2026-06-02T13:10:15.789Z] info: payment_failed (provider=mock_provider, error=payment_declined)
  ...
```

**Answer:**
```
FINAL ANSWER:
- Summary: Payment failures detected with multiple error codes
- Evidence checked:
  * HTTP errors (4xx/5xx): EMPTY - No HTTP errors detected
  * Payment failures: 11 failures (8 payment_declined, 3 insufficient_funds)
  * Checkout failures: EMPTY - No checkout failures detected
  * Error logs: 11 payment failure entries
- Likely cause: Payment provider declining transactions (payment_declined: 8, insufficient_funds: 3)
- Suggested action: Review payment provider configuration and check for increased decline rates; investigate if this is expected behavior or a provider issue
```

## Available Tools

The AI Observer has access to these tools (used only if preflight checks are insufficient):

### 1. query_prometheus

Query Prometheus metrics using PromQL.

```python
query_prometheus(query="sum(rate(shop_http_requests_total[5m])) by (status_code)")
```

### 2. search_logs

Search Elasticsearch logs with query string syntax.

```python
search_logs(query="event:payment_failed", size=10)
```

### 3. list_recent_errors

List recent errors, warnings, and HTTP errors.

```python
list_recent_errors(minutes=15)
```

### 4. get_metric_catalog

Get catalog of available metrics and log events.

```python
get_metric_catalog()
```

## Troubleshooting

### AI Observer Not Starting

**Problem:** Container fails to start or exits immediately

**Solution:**
```bash
# Check logs
docker compose logs ai-observer

# Verify API key is set
docker compose exec ai-observer env | grep OPENROUTER

# Recreate container
docker compose rm -sf ai-observer
docker compose up -d ai-observer
```

### API Key Errors

**Problem:** "OPENROUTER_API_KEY environment variable is required"

**Solution:**
1. Ensure `.env` file exists in project root
2. Verify `OPENROUTER_API_KEY=your_key_here` is set
3. Restart the container: `docker compose restart ai-observer`

### Connection Errors

**Problem:** "Connection refused" to Prometheus or Elasticsearch

**Solution:**
```bash
# Check services are running
docker compose ps

# Check network connectivity
docker compose exec ai-observer curl http://prometheus:9090/api/v1/targets
docker compose exec ai-observer curl http://elasticsearch:9200/_cluster/health

# Restart services
docker compose restart prometheus elasticsearch ai-observer
```

### Empty or Incorrect Responses

**Problem:** AI Observer returns "No data" or incorrect analysis

**Solution:**
1. Verify metrics are being collected:
   ```bash
   curl http://localhost:4000/metrics | grep shop_
   ```

2. Verify logs are being indexed:
   ```bash
   curl http://localhost:9200/shop-logs/_count
   ```

3. Generate test traffic:
   ```bash
   # Generate some requests
   for i in {1..10}; do curl http://localhost:4000/api/products; done
   
   # Wait 30 seconds for metrics to be scraped
   sleep 30
   
   # Try again
   docker compose exec ai-observer python main.py "Is anything unusual happening?"
   ```

### Rate Limiting

**Problem:** OpenRouter API rate limits exceeded

**Solution:**
- Wait for rate limit to reset (usually 1 minute)
- Consider upgrading OpenRouter plan for higher limits
- Reduce frequency of AI Observer queries

## Performance Considerations

### Query Costs

Each AI Observer investigation:
- Runs 4 Prometheus queries (preflight checks)
- Runs 1 Elasticsearch query (error logs)
- Makes 1-4 LLM API calls (depending on tool usage)

**Cost per query:** ~$0.01-0.05 (depending on model and response length)

### Response Time

Typical response times:
- Preflight checks: 100-500ms
- LLM analysis: 2-10 seconds
- Total: 2-10 seconds

### Caching

The AI Observer does not cache results. Each query runs fresh checks. For production use, consider:
- Caching preflight check results for 30-60 seconds
- Rate limiting user queries
- Pre-computing common investigations

## Security Considerations

### API Key Protection

- Never commit `.env` to git (already in `.gitignore`)
- Use environment-specific API keys
- Rotate keys regularly
- Use read-only API keys if available

### Network Isolation

The AI Observer:
- Runs in the same Docker network as other services
- Only exposes port 8081 to host
- Cannot access external services except OpenRouter API

### Data Privacy

The AI Observer sends to OpenRouter:
- Metric values (counts, rates, latencies)
- Log entries (events, error codes, timestamps)
- **Does NOT send:** User passwords, API keys, personal data

Ensure logs don't contain sensitive information before enabling AI Observer in production.

## Extending the AI Observer

### Adding New Preflight Checks

Edit `ai-observer/main.py`:

```python
def run_preflight_checks(minutes: int = 15) -> Dict[str, Any]:
    results = {
        'http_errors': None,
        'payment_failures': None,
        'checkout_failures': None,
        'error_logs': None,
        'new_check': None,  # Add your check
    }
    
    # Add your Prometheus query
    new_check = query_prometheus(
        f'sum(increase(shop_new_metric_total[{minutes}m])) by (label)'
    )
    results['new_check'] = new_check
    
    return results
```

Then update `build_evidence_summary()` to include the new check in the output.

### Customizing System Prompt

Edit the `system_prompt` in `run_investigation()` to:
- Add domain-specific knowledge
- Adjust tone and verbosity
- Add custom rules or constraints
- Change output format

### Adding New Tools

Add to `TOOLS` dictionary:

```python
def my_custom_tool(param: str) -> Dict[str, Any]:
    """Your custom tool implementation"""
    try:
        # Your logic here
        return {'success': True, 'result': 'data'}
    except Exception as e:
        return {'error': str(e)}

TOOLS = {
    'query_prometheus': query_prometheus,
    'search_logs': search_logs,
    'list_recent_errors': list_recent_errors,
    'get_metric_catalog': get_metric_catalog,
    'my_custom_tool': my_custom_tool,  # Add here
}
```

Then add tool description to `TOOL_DESCRIPTIONS`.

## Best Practices

### 1. Ask Specific Questions

**Good:**
- "Are there any payment failures?"
- "Show me HTTP errors in the last 15 minutes"
- "What's the payment success rate?"

**Less effective:**
- "What's wrong?" (too vague)
- "Fix the system" (not a question)

### 2. Verify Evidence

Always check the evidence summary before trusting the AI's conclusion. The evidence is deterministic and reliable.

### 3. Use for Investigation, Not Automation

The AI Observer is designed for human-in-the-loop investigation, not automated remediation. Always verify findings before taking action.

### 4. Combine with Dashboards

Use Grafana dashboards for real-time monitoring and the AI Observer for deep-dive investigations when alerts fire.

### 5. Document Findings

When the AI Observer identifies an issue, document:
- The question asked
- The evidence found
- The action taken
- The outcome

This builds a knowledge base for future incidents.

## Limitations

### 1. Time Window

Default 15-minute window may miss:
- Intermittent issues
- Long-term trends
- Issues that occurred earlier

### 2. Metric Coverage

Only checks metrics that exist. If a service isn't instrumented, the AI Observer can't detect issues with it.

### 3. LLM Limitations

Despite safeguards, LLMs can:
- Misinterpret evidence
- Miss subtle patterns
- Provide overly conservative or aggressive recommendations

Always verify findings with raw data.

### 4. No Predictive Analysis

The AI Observer analyzes current state, not future trends. It won't predict issues before they occur.

### 5. Cost

Each query costs money (OpenRouter API fees). Not suitable for continuous polling.

## Future Enhancements

Potential improvements (not implemented):

- **Anomaly detection**: Automatic detection of unusual patterns
- **Historical comparison**: Compare current state to past baselines
- **Root cause analysis**: Multi-step investigation with hypothesis testing
- **Remediation suggestions**: Specific commands to fix issues
- **Slack/PagerDuty integration**: Send findings to incident channels
- **Caching**: Cache preflight results to reduce query costs
- **Streaming responses**: Stream LLM output for faster perceived response time

## References

- **OpenRouter**: https://openrouter.ai/
- **Prometheus Query API**: https://prometheus.io/docs/prometheus/latest/querying/api/
- **Elasticsearch Search API**: https://www.elastic.co/guide/en/elasticsearch/reference/current/search-search.html
- **LLM Best Practices**: https://platform.openai.com/docs/guides/prompt-engineering
