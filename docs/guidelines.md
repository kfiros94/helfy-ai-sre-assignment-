# Development Guidelines

Best practices for maintaining and extending the observability stack.

## Table of Contents

- [Adding New Metrics](#adding-new-metrics)
- [Structured Logging](#structured-logging)
- [Grafana Dashboards](#grafana-dashboards)
- [Avoiding Common Pitfalls](#avoiding-common-pitfalls)
- [Testing Observability](#testing-observability)

## Adding New Metrics

### 1. Define the Metric

Add new metrics to `backend/src/metrics.ts`:

```typescript
import { Counter, Histogram, Gauge } from 'prom-client';

// Example: Track cart operations
export const cartOperationsTotal = new Counter({
  name: 'shop_cart_operations_total',
  help: 'Total number of cart operations',
  labelNames: ['operation', 'result'],  // Keep labels low-cardinality
  registers: [register],
});
```

### 2. Instrument Your Code

Use the metric in your route handlers:

```typescript
import { cartOperationsTotal } from '../metrics';

router.post('/api/cart/items', async (req, res) => {
  const startTime = Date.now();
  
  try {
    // Your business logic here
    await addItemToCart(userId, productId);
    
    // Record success
    cartOperationsTotal.inc({ operation: 'add_item', result: 'success' });
    
    res.json({ success: true });
  } catch (error) {
    // Record failure
    cartOperationsTotal.inc({ operation: 'add_item', result: 'failure' });
    
    res.status(500).json({ error: 'Failed to add item' });
  }
});
```

### 3. Choose the Right Metric Type

**Counter** - For values that only increase:
- Request counts
- Error counts
- Completed operations

**Histogram** - For measuring distributions:
- Request latency
- Response sizes
- Query durations

**Gauge** - For values that can go up or down:
- Active connections
- Queue size
- Memory usage

**Summary** - Similar to histogram but calculates quantiles on client side (less common)

### 4. Label Cardinality Rules

**✅ Good labels** (low cardinality):
```typescript
// Limited set of values
labelNames: ['method', 'status_code', 'result']
labelNames: ['operation', 'provider', 'error_code']
```

**❌ Bad labels** (high cardinality):
```typescript
// Unbounded values - will cause memory issues!
labelNames: ['user_id', 'order_id', 'product_id']
labelNames: ['email', 'ip_address', 'timestamp']
```

**Rule of thumb:** If a label can have more than 100 unique values, it's probably too high cardinality.

### 5. Naming Conventions

Follow Prometheus naming best practices:

- Use `shop_` prefix for all custom metrics
- Use `_total` suffix for counters
- Use `_seconds` suffix for durations
- Use `_bytes` suffix for sizes
- Use snake_case for metric names
- Use descriptive names: `shop_payment_attempts_total` not `shop_payments`

## Structured Logging

### 1. Log Format

All logs are JSON-formatted and sent to Elasticsearch. Use the logger from `backend/src/logger.ts`:

```typescript
import { logger } from '../logger';

// Basic log
logger.info('User logged in', { 
  user_id: userId, 
  email: userEmail 
});

// Error log
logger.error('Payment failed', { 
  error: error.message,
  order_id: orderId,
  provider: 'stripe'
});
```

### 2. Log Levels

- **error**: System errors, exceptions, failures
- **warn**: Degraded performance, retries, fallbacks
- **info**: Normal operations, business events
- **debug**: Detailed debugging information (not used in production)

### 3. Standard Fields

Include these fields for consistency:

```typescript
logger.info('event_name', {
  // Business context
  user_id: userId,
  order_id: orderId,
  
  // Technical context
  duration_ms: durationMs,
  status_code: statusCode,
  
  // Error context (if applicable)
  error_code: errorCode,
  error_message: error.message,
});
```

### 4. Event Naming

Use consistent event names:

- `http_request` - All HTTP requests
- `checkout_succeeded` / `checkout_failed` - Checkout events
- `payment_succeeded` / `payment_failed` - Payment events
- `slow_query` - Database queries exceeding threshold

### 5. Avoid Logging Sensitive Data

**Never log:**
- Passwords
- API keys
- Credit card numbers
- Personal identification numbers
- Full email addresses in production (use hashed IDs instead)

**Safe to log:**
- User IDs (internal identifiers)
- Order IDs
- Product IDs
- Error codes
- Durations and counts

## Grafana Dashboards

### 1. Adding a New Panel

Edit `observability/grafana/provisioning/dashboards/shop-overview.json`:

```json
{
  "title": "New Panel Title",
  "type": "graph",
  "targets": [
    {
      "expr": "sum(rate(shop_new_metric_total[5m]))",
      "legendFormat": "New Metric",
      "refId": "A"
    }
  ],
  "gridPos": {
    "h": 8,
    "w": 12,
    "x": 0,
    "y": 0
  }
}
```

### 2. Panel Types

- **Graph**: Time series data (request rates, latencies)
- **Stat**: Single value (current error rate, success rate)
- **Gauge**: Progress toward a threshold
- **Table**: Tabular data (top errors by route)
- **Heatmap**: Distribution over time

### 3. Time Windows

Use appropriate time windows for your use case:

- **High-traffic systems**: `[1m]` or `[5m]`
- **Low-traffic demos**: `[5m]` or `[15m]`
- **Long-term trends**: `[1h]` or `[1d]`

### 4. Dashboard Best Practices

- **Group related panels**: HTTP metrics together, payment metrics together
- **Use consistent colors**: Red for errors, green for success, blue for info
- **Add descriptions**: Help text explaining what each panel shows
- **Set appropriate Y-axis ranges**: Don't let outliers compress the graph
- **Use legends**: Make it clear what each line represents

### 5. Reloading Dashboards

After editing the JSON file:

```bash
# Restart Grafana to reload provisioned dashboards
docker compose restart grafana

# Or reload without restart (if supported)
curl -X POST http://admin:admin@localhost:3000/api/admin/provisioning/dashboards/reload
```

## Avoiding Common Pitfalls

### 1. Metric Explosion

**Problem:** Too many unique label combinations

```typescript
// ❌ BAD - Creates millions of time series
httpRequestsTotal.inc({ 
  user_id: userId,  // High cardinality!
  url: fullUrl      // High cardinality!
});

// ✅ GOOD - Limited label values
httpRequestsTotal.inc({ 
  method: 'GET',
  route: '/api/products',  // Pattern, not full URL
  status_code: '200'
});
```

### 2. Missing Error Handling

**Problem:** Metrics not recorded when errors occur

```typescript
// ❌ BAD - Metric only recorded on success
try {
  await processPayment();
  paymentAttemptsTotal.inc({ result: 'success' });
} catch (error) {
  // Forgot to record failure!
  throw error;
}

// ✅ GOOD - Always record the outcome
try {
  await processPayment();
  paymentAttemptsTotal.inc({ result: 'success' });
} catch (error) {
  paymentAttemptsTotal.inc({ result: 'failure' });
  throw error;
}
```

### 3. Blocking Logging

**Problem:** Synchronous logging blocks request handling

```typescript
// ✅ GOOD - Async logging (already implemented in logger.ts)
logger.info('event', { data });  // Non-blocking
```

The logger in this project sends logs asynchronously to Elasticsearch, so it won't block request processing.

### 4. Inconsistent Labels

**Problem:** Same metric with different label sets

```typescript
// ❌ BAD - Inconsistent labels
paymentAttemptsTotal.inc({ result: 'success' });
paymentAttemptsTotal.inc({ result: 'failure', error_code: 'declined' });
// Missing error_code on success!

// ✅ GOOD - Always use same labels
paymentAttemptsTotal.inc({ result: 'success', error_code: '' });
paymentAttemptsTotal.inc({ result: 'failure', error_code: 'declined' });
```

### 5. Forgetting to Register Metrics

**Problem:** Metrics not exported

```typescript
// ❌ BAD - Metric not registered
const myMetric = new Counter({
  name: 'shop_my_metric_total',
  help: 'My metric',
  // Missing: registers: [register]
});

// ✅ GOOD - Metric registered
const myMetric = new Counter({
  name: 'shop_my_metric_total',
  help: 'My metric',
  registers: [register],  // Important!
});
```

## Testing Observability

### 1. Verify Metrics Endpoint

```bash
# Check metrics are exposed
curl http://localhost:4000/metrics | grep shop_

# Check specific metric
curl http://localhost:4000/metrics | grep shop_payment_attempts_total
```

### 2. Verify Prometheus Scraping

```bash
# Check Prometheus targets
curl http://localhost:9090/api/v1/targets | jq

# Query a metric
curl 'http://localhost:9090/api/v1/query?query=shop_http_requests_total'
```

### 3. Verify Elasticsearch Logs

```bash
# Check logs are being indexed
curl http://localhost:9200/shop-logs/_count

# Search recent logs
curl -X POST "http://localhost:9200/shop-logs/_search?pretty" \
  -H 'Content-Type: application/json' \
  -d '{"size": 5, "sort": [{"timestamp": {"order": "desc"}}]}'
```

### 4. Generate Test Traffic

```bash
# Generate successful requests
for i in {1..10}; do
  curl http://localhost:4000/api/products
done

# Generate 404 errors
for i in {1..5}; do
  curl http://localhost:4000/api/nonexistent
done

# Generate payment failures (increase PAYMENT_FAILURE_RATE in .env first)
# Then make purchases through the UI
```

### 5. Verify Grafana Dashboard

1. Open http://localhost:3000
2. Login with admin/admin
3. Navigate to "Shop SRE Overview" dashboard
4. Verify panels show data
5. Check for "No data" errors

### 6. Test AI Observer

```bash
# Test with clean state
docker compose exec ai-observer python main.py "Is anything unusual happening?"

# Generate errors, then test again
curl http://localhost:4000/api/nonexistent
docker compose exec ai-observer python main.py "Are there any HTTP errors?"
```

## Performance Considerations

### 1. Metric Collection Overhead

- Each metric has minimal overhead (~microseconds)
- Histograms are more expensive than counters
- Keep total number of time series under 10,000 for small deployments

### 2. Logging Overhead

- Async logging minimizes impact
- Elasticsearch indexing happens in background
- Consider log sampling for very high-traffic endpoints (>1000 req/s)

### 3. Prometheus Scraping

- Default 15s scrape interval is good for most use cases
- Shorter intervals (5s) for critical metrics
- Longer intervals (60s) for low-priority metrics

### 4. Dashboard Query Load

- Use recording rules for expensive queries
- Avoid querying large time ranges in real-time panels
- Use appropriate step intervals (align with scrape interval)

## Extending the AI Observer

### 1. Adding New Preflight Checks

Edit `ai-observer/main.py` and add to `run_preflight_checks()`:

```python
def run_preflight_checks(minutes: int = 15) -> Dict[str, Any]:
    results = {
        # ... existing checks ...
        'new_check': None
    }
    
    # Add your new check
    new_check = query_prometheus(
        f'sum(increase(shop_new_metric_total[{minutes}m])) by (label)'
    )
    results['new_check'] = new_check
    
    return results
```

### 2. Updating Evidence Summary

Add your check to `build_evidence_summary()`:

```python
def build_evidence_summary(preflight_results: Dict[str, Any], minutes: int = 15) -> str:
    lines = []
    # ... existing summary ...
    
    # Add new check
    lines.append("\n5. New Check:")
    new_check = preflight_results.get('new_check', {})
    if new_check.get('success'):
        formatted = new_check.get('formatted', 'No results')
        if formatted == "All values are 0 or empty":
            lines.append("  EMPTY - No issues detected")
        else:
            lines.append(formatted)
    
    return '\n'.join(lines)
```

## Documentation

When adding new features, update:

1. **README.md**: User-facing documentation
2. **docs/metric-catalog.md**: New metrics and queries
3. **docs/guidelines.md**: Development best practices (this file)
4. **Code comments**: Inline documentation for complex logic

## Getting Help

- **Prometheus docs**: https://prometheus.io/docs/
- **Grafana docs**: https://grafana.com/docs/
- **Elasticsearch docs**: https://www.elastic.co/guide/
- **prom-client (Node.js)**: https://github.com/siimon/prom-client
