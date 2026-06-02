# eCommerce SRE Observability Stack

A fully instrumented eCommerce application with metrics, structured logging, dashboards, and AI-powered observability. This project demonstrates production-ready SRE practices including Prometheus metrics, Elasticsearch logging, Grafana dashboards, and an AI assistant that can investigate incidents using real observability data.

## Architecture Overview

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│   Frontend  │────▶│   Backend    │────▶│    MySQL    │
│  (React)    │     │  (Express)   │     │  (3307:3306)│
│  Port 5173  │     │  Port 4000   │     └─────────────┘
└─────────────┘     └──────┬───────┘
                           │
                    ┌──────┴───────┬──────────────┬────────────────┐
                    ▼              ▼              ▼                ▼
              ┌──────────┐   ┌──────────┐  ┌──────────┐   ┌──────────────┐
              │Prometheus│   │ Grafana  │  │Elastic-  │   │ AI Observer  │
              │Port 9090 │   │Port 3000 │  │ search   │   │ Port 8081    │
              │          │   │          │  │Port 9200 │   │              │
              └──────────┘   └──────────┘  └──────────┘   └──────────────┘
                   │              │              │                │
                   └──────────────┴──────────────┴────────────────┘
                          Observability Layer
```

## Services and Ports

| Service | Port(s) | Description |
|---------|---------|-------------|
| Frontend | 5173 | React + Vite UI |
| Backend | 4000 | Express API + `/metrics` endpoint |
| MySQL | 3307:3306 | Database (host port 3307 to avoid conflicts) |
| Prometheus | 9090 | Metrics collection and querying |
| Grafana | 3000 | Dashboards (pre-provisioned "Shop SRE Overview") |
| Elasticsearch | 9200 | Log storage and search |
| AI Observer | 8081:8080 | AI-powered incident investigation |

## Quick Start

### Prerequisites

- Docker and Docker Compose
- OpenRouter API key (for AI Observer)

### 1. Set Up Environment Variables

Create a `.env` file in the project root:

```bash
# Required for AI Observer
OPENROUTER_API_KEY=your_api_key_here
OPENROUTER_MODEL=anthropic/claude-3.5-sonnet

# Optional: Increase payment failure rate for testing (default 0.08)
PAYMENT_FAILURE_RATE=0.08
```

**Important:** Never commit `.env` to git. It's already in `.gitignore`.

### 2. Start All Services

```bash
docker compose up -d
```

Wait 30-60 seconds for all services to initialize.

### 3. Verify Services

```bash
# Check all containers are running
docker compose ps

# Backend health
curl http://localhost:4000/healthz

# Prometheus targets
curl http://localhost:9090/api/v1/targets

# Elasticsearch
curl http://localhost:9200/_cluster/health

# AI Observer health
curl http://localhost:8081/health
```

### 4. Access UIs

- **Frontend:** http://localhost:5173
  - Demo credentials: `demo@shop.local` / `demopass`
- **Prometheus:** http://localhost:9090
- **Grafana:** http://localhost:3000
  - Credentials: `admin` / `admin`
  - Pre-loaded dashboard: "Shop SRE Overview"

## Using the Application

### Generate Demo Traffic

**Browse and purchase:**
1. Open http://localhost:5173
2. Login with `demo@shop.local` / `demopass`
3. Browse products, add to cart
4. Checkout and complete payment

**Generate HTTP errors (404s):**
```bash
curl http://localhost:4000/api/nonexistent
```

**Generate payment failures:**
```bash
# Temporarily increase failure rate
docker compose stop backend
# Edit .env: PAYMENT_FAILURE_RATE=0.5
docker compose up -d backend
# Now ~50% of payments will fail
```

## Observability Tools

### Prometheus Metrics

**Access:** http://localhost:9090

**Example queries:**
```promql
# Request rate by status code
sum(rate(shop_http_requests_total[5m])) by (status_code)

# Payment success rate
sum(rate(shop_payment_attempts_total{result="success"}[5m])) 
/ 
sum(rate(shop_payment_attempts_total[5m]))

# P95 payment latency
histogram_quantile(0.95, 
  sum(rate(shop_payment_duration_seconds_bucket[5m])) by (le)
)

# Checkout failures by error code
sum(rate(shop_checkout_attempts_total{result="failure"}[5m])) by (error_code)
```

See [docs/metric-catalog.md](docs/metric-catalog.md) for complete metric documentation.

### Grafana Dashboards

**Access:** http://localhost:3000 (admin/admin)

The **"Shop SRE Overview"** dashboard includes:
- Request rate and error rate
- Payment success rate and latency (p50, p95, p99)
- Checkout success rate
- Slow query detection
- HTTP status code breakdown

### Elasticsearch Logs

**Access:** http://localhost:9200

**Search recent errors:**
```bash
curl -X POST "http://localhost:9200/shop-logs/_search?pretty" -H 'Content-Type: application/json' -d'
{
  "size": 10,
  "sort": [{"timestamp": {"order": "desc"}}],
  "query": {
    "bool": {
      "should": [
        {"term": {"level": "error"}},
        {"range": {"status_code": {"gte": 400}}}
      ]
    }
  }
}
'
```

**Search payment failures:**
```bash
curl -X POST "http://localhost:9200/shop-logs/_search?pretty" -H 'Content-Type: application/json' -d'
{
  "size": 10,
  "query": {
    "term": {"event": "payment_failed"}
  }
}
'
```

### AI Observer

The AI Observer is an LLM-powered assistant that investigates incidents using Prometheus and Elasticsearch.

#### CLI Usage

```bash
# Ask about anomalies
docker compose exec ai-observer python main.py "Is anything unusual happening?"

# Specific questions
docker compose exec ai-observer python main.py "Are there any payment failures?"
docker compose exec ai-observer python main.py "Show me HTTP errors in the last 15 minutes"
```

#### HTTP API Usage

```bash
# POST to /ask endpoint
curl -X POST http://localhost:8081/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "Is anything unusual happening?"}'
```

#### Example Outputs

**Clean state (no anomalies):**
```
Running deterministic preflight checks...

=== EVIDENCE SUMMARY (last 15 minutes) ===

1. HTTP Errors (4xx/5xx):
  EMPTY - No HTTP errors detected

2. Payment Failures:
  EMPTY - No payment failures detected

3. Checkout Failures:
  EMPTY - No checkout failures detected

4. Recent Error/Warning Logs:
  EMPTY - No error or warning logs found

==================================================

Analyzing with AI...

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

**After generating 404 errors:**
```
Running deterministic preflight checks...

=== EVIDENCE SUMMARY (last 15 minutes) ===

1. HTTP Errors (4xx/5xx):
  route=/api/nonexistent, status_code=404: 4

2. Payment Failures:
  EMPTY - No payment failures detected

3. Checkout Failures:
  EMPTY - No checkout failures detected

4. Recent Error/Warning Logs:
  Found 4 error/warning entries:
  [2026-06-02T13:05:23.456Z] info: http_request (status=404, route=/api/nonexistent)
  [2026-06-02T13:05:22.123Z] info: http_request (status=404, route=/api/nonexistent)
  ...

==================================================

Analyzing with AI...

FINAL ANSWER:
- Summary: Minor HTTP 404 anomaly detected on /api/nonexistent endpoint
- Evidence checked:
  * HTTP errors (4xx/5xx): 4 requests to /api/nonexistent returned 404
  * Payment failures: EMPTY - No payment failures detected
  * Checkout failures: EMPTY - No checkout failures detected
  * Error logs: 4 HTTP 404 entries for /api/nonexistent
- Likely cause: Client requests to non-existent API endpoint
- Suggested action: Investigate client code or API documentation; no immediate escalation required as core business functions (payments, checkout) are unaffected
```

## Key Features

### Custom Metrics

The backend exposes Prometheus metrics at `/metrics`:

- **shop_http_requests_total**: Counter of HTTP requests by method, route, status_code
- **shop_http_request_duration_seconds**: Histogram of request latency
- **shop_checkout_attempts_total**: Counter of checkout attempts by result, error_code
- **shop_payment_attempts_total**: Counter of payment attempts by result, provider, error_code
- **shop_payment_duration_seconds**: Histogram of payment latency
- **shop_related_products_duration_seconds**: Histogram of slow query latency

See [docs/metric-catalog.md](docs/metric-catalog.md) for details.

### Structured Logging

All logs are JSON-formatted and sent to Elasticsearch:

- HTTP requests with method, route, status_code, duration_ms
- Checkout events (success/failure) with order_id, error_code
- Payment events (success/failure) with provider, amount_cents, error_code
- Slow queries (>1000ms) with query details

### AI-Powered Investigation

The AI Observer:
1. **Runs deterministic preflight checks** for HTTP errors, payment failures, checkout failures, and error logs
2. **Builds evidence summary** with explicit "EMPTY" markers for clean data
3. **Sends evidence to LLM** with strict rules against hallucination
4. **Returns structured answer** with summary, evidence, likely cause, and suggested action

**Key safeguards:**
- Never invents metrics, logs, or services not in evidence
- Explicitly states when results are empty
- Conservative: says "No clear anomaly detected" when data is clean
- Only mentions services that exist (backend, mysql, prometheus, elasticsearch, grafana)

## Known Tradeoffs

### Architecture Decisions

1. **Direct Elasticsearch ingestion**: Backend sends logs directly to Elasticsearch instead of using Filebeat/Fluentd. Simpler for demo, but less resilient in production.

2. **Elasticsearch security disabled**: Running with `xpack.security.enabled=false` for local development. Production should enable authentication.

3. **Grafana dashboard optimized for low traffic**: Panels use short time windows (5m) suitable for demo. Production would use longer windows.

4. **Best-effort logging**: Logs are sent asynchronously without retry. Production should use a proper log shipper with buffering.

5. **MySQL instead of SQLite**: Switched from SQLite to MySQL for better observability and production-like setup.

### Port Mappings

- **MySQL uses host port 3307** (instead of 3306) to avoid conflicts with local MySQL installations
- **AI Observer uses host port 8081** (instead of 8080) because 8080 is commonly used by other services

## Troubleshooting

### AI Observer Not Working

**Problem:** AI Observer returns errors or doesn't start

**Solutions:**

1. **Check API key is set:**
   ```bash
   docker compose exec ai-observer env | grep OPENROUTER
   ```

2. **Recreate container after changing .env:**
   ```bash
   docker compose rm -sf ai-observer
   docker compose up -d ai-observer
   ```

3. **Check logs:**
   ```bash
   docker compose logs ai-observer
   ```

### PowerShell Command Issues

**Problem:** Commands with `&&` don't work in PowerShell

**Solution:** Use `;` instead or run commands separately:
```powershell
# Instead of: command1 && command2
command1 ; command2

# Or run separately:
command1
command2
```

### MySQL Connection Refused

**Problem:** Backend can't connect to MySQL

**Solution:** Ensure MySQL is fully initialized:
```bash
docker compose logs mysql
# Wait for "ready for connections" message
docker compose restart backend
```

### Prometheus Not Scraping Metrics

**Problem:** Prometheus shows backend target as "down"

**Solution:**
1. Check backend is running: `curl http://localhost:4000/metrics`
2. Check Prometheus config: `docker compose exec prometheus cat /etc/prometheus/prometheus.yml`
3. Restart Prometheus: `docker compose restart prometheus`

### Grafana Dashboard Not Loading

**Problem:** Dashboard shows "No data" or datasource errors

**Solution:**
1. Check Prometheus datasource in Grafana: Settings → Data Sources
2. Verify UID matches dashboard: Should be `prometheus-ds`
3. Re-provision if needed:
   ```bash
   docker compose restart grafana
   ```

## Development

### Adding New Metrics

See [docs/guidelines.md](docs/guidelines.md) for best practices on:
- Adding metrics safely
- Avoiding high-cardinality labels
- Adding structured logs
- Extending Grafana dashboards

### Project Structure

```
.
├── docker-compose.yml           # All services orchestration
├── .env                         # Environment variables (not in git)
├── .env.example                 # Template for .env
├── backend/
│   ├── src/
│   │   ├── index.ts            # Express app + metrics endpoint
│   │   ├── metrics.ts          # Prometheus metrics definitions
│   │   ├── logger.ts           # Structured logging to Elasticsearch
│   │   └── routes/             # API routes with instrumentation
│   └── Dockerfile
├── frontend/                    # React UI (unchanged from starter)
├── observability/
│   ├── prometheus/
│   │   └── prometheus.yml      # Scrape config
│   └── grafana/
│       └── provisioning/       # Auto-loaded datasources + dashboards
├── ai-observer/
│   ├── main.py                 # AI investigation service
│   ├── requirements.txt
│   └── Dockerfile
└── docs/
    ├── metric-catalog.md       # Complete metrics documentation
    ├── guidelines.md           # Development best practices
    └── ai-log.md              # AI usage and decisions log
```

## API Reference

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | /healthz | — | Health check |
| GET | /metrics | — | Prometheus metrics |
| POST | /api/auth/signup | — | Create account, returns JWT |
| POST | /api/auth/login | — | Login, returns JWT |
| GET | /api/products | — | List products (supports `?search=` and `?category=`) |
| GET | /api/products/:id | — | Get single product |
| GET | /api/products/:id/related | — | "Customers also bought" (intentionally slow) |
| GET | /api/cart | JWT | Get current user's cart |
| POST | /api/cart/items | JWT | Add item to cart |
| DELETE | /api/cart/items/:productId | JWT | Remove item from cart |
| POST | /api/checkout | JWT | Convert cart to order |
| GET | /api/checkout/:orderId | JWT | Get order details |
| POST | /api/payment | JWT | Pay an order (mock provider) |

## Documentation

- [Metric Catalog](docs/metric-catalog.md) - Complete metrics reference
- [Development Guidelines](docs/guidelines.md) - Best practices for instrumentation
- [AI Usage Log](docs/ai-log.md) - AI assistance and decisions made during development
- [Initial Blueprint](initial.md) - Instructions for recreating this project

## License

MIT
