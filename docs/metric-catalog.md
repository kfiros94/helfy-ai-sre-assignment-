# Metric Catalog

Complete reference for all Prometheus metrics exposed by the eCommerce shop backend.

## Metrics Endpoint

All metrics are exposed at: `http://localhost:4000/metrics`

Prometheus scrapes this endpoint every 15 seconds (configured in `observability/prometheus/prometheus.yml`).

## HTTP Request Metrics

### shop_http_requests_total

**Type:** Counter  
**Description:** Total number of HTTP requests received by the backend  
**Labels:**
- `method`: HTTP method (GET, POST, DELETE, etc.)
- `route`: API route pattern (e.g., `/api/products`, `/api/checkout`)
- `status_code`: HTTP status code (200, 404, 500, etc.)

**Example queries:**
```promql
# Total request rate
sum(rate(shop_http_requests_total[5m]))

# Request rate by status code
sum(rate(shop_http_requests_total[5m])) by (status_code)

# Error rate (4xx and 5xx)
sum(rate(shop_http_requests_total{status_code=~"4..|5.."}[5m]))

# Error rate by route
sum(rate(shop_http_requests_total{status_code=~"4..|5.."}[5m])) by (route)
```

### shop_http_request_duration_seconds

**Type:** Histogram  
**Description:** Duration of HTTP requests in seconds  
**Labels:**
- `method`: HTTP method
- `route`: API route pattern
- `status_code`: HTTP status code

**Buckets:** 0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1, 2, 5 seconds

**Example queries:**
```promql
# P95 latency across all requests
histogram_quantile(0.95, 
  sum(rate(shop_http_request_duration_seconds_bucket[5m])) by (le)
)

# P99 latency by route
histogram_quantile(0.99, 
  sum(rate(shop_http_request_duration_seconds_bucket[5m])) by (route, le)
)

# Average request duration
rate(shop_http_request_duration_seconds_sum[5m]) 
/ 
rate(shop_http_request_duration_seconds_count[5m])
```

## Checkout Metrics

### shop_checkout_attempts_total

**Type:** Counter  
**Description:** Total number of checkout attempts  
**Labels:**
- `result`: Outcome of checkout (`success` or `failure`)
- `error_code`: Error code if failed (e.g., `empty_cart`, `invalid_cart`, or empty string for success)

**Example queries:**
```promql
# Checkout success rate
sum(rate(shop_checkout_attempts_total{result="success"}[5m])) 
/ 
sum(rate(shop_checkout_attempts_total[5m]))

# Checkout failure rate by error code
sum(rate(shop_checkout_attempts_total{result="failure"}[5m])) by (error_code)

# Total checkout attempts per minute
sum(rate(shop_checkout_attempts_total[1m])) * 60
```

### shop_checkout_duration_seconds

**Type:** Histogram  
**Description:** Duration of checkout operations in seconds  
**Labels:**
- `result`: Outcome of checkout (`success` or `failure`)

**Buckets:** 0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5 seconds

**Example queries:**
```promql
# P95 checkout latency
histogram_quantile(0.95, 
  sum(rate(shop_checkout_duration_seconds_bucket[5m])) by (le)
)

# Average checkout duration for successful checkouts
rate(shop_checkout_duration_seconds_sum{result="success"}[5m]) 
/ 
rate(shop_checkout_duration_seconds_count{result="success"}[5m])
```

## Payment Metrics

### shop_payment_attempts_total

**Type:** Counter  
**Description:** Total number of payment attempts  
**Labels:**
- `result`: Outcome of payment (`success` or `failure`)
- `provider`: Payment provider (e.g., `mock_provider`)
- `error_code`: Error code if failed (e.g., `payment_declined`, `insufficient_funds`, or empty string for success)

**Example queries:**
```promql
# Payment success rate
sum(rate(shop_payment_attempts_total{result="success"}[5m])) 
/ 
sum(rate(shop_payment_attempts_total[5m]))

# Payment failure rate by error code
sum(rate(shop_payment_attempts_total{result="failure"}[5m])) by (error_code)

# Payment attempts by provider
sum(rate(shop_payment_attempts_total[5m])) by (provider, result)
```

### shop_payment_duration_seconds

**Type:** Histogram  
**Description:** Duration of payment operations in seconds  
**Labels:**
- `result`: Outcome of payment (`success` or `failure`)
- `provider`: Payment provider

**Buckets:** 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10 seconds

**Example queries:**
```promql
# P95 payment latency
histogram_quantile(0.95, 
  sum(rate(shop_payment_duration_seconds_bucket[5m])) by (le)
)

# P99 payment latency by result
histogram_quantile(0.99, 
  sum(rate(shop_payment_duration_seconds_bucket[5m])) by (result, le)
)

# Average payment duration
rate(shop_payment_duration_seconds_sum[5m]) 
/ 
rate(shop_payment_duration_seconds_count[5m])
```

## Product Query Metrics

### shop_related_products_duration_seconds

**Type:** Histogram  
**Description:** Duration of "related products" query in seconds (intentionally slow query for demo purposes)  
**Labels:** None

**Buckets:** 0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10 seconds

**Example queries:**
```promql
# P95 related products query latency
histogram_quantile(0.95, 
  sum(rate(shop_related_products_duration_seconds_bucket[5m])) by (le)
)

# Percentage of slow queries (>1s)
sum(rate(shop_related_products_duration_seconds_bucket{le="1"}[5m])) 
/ 
sum(rate(shop_related_products_duration_seconds_count[5m]))
```

## Default Metrics

The backend also exposes standard Node.js metrics via `prom-client`:

- `process_cpu_user_seconds_total`: User CPU time
- `process_cpu_system_seconds_total`: System CPU time
- `process_resident_memory_bytes`: Resident memory size
- `process_heap_bytes`: Heap size
- `nodejs_eventloop_lag_seconds`: Event loop lag
- `nodejs_active_handles_total`: Active handles
- `nodejs_active_requests_total`: Active requests

## Label Cardinality Guidelines

**Safe labels** (low cardinality):
- `method`: Limited to HTTP methods (GET, POST, etc.)
- `route`: Limited to API route patterns (not including dynamic IDs)
- `status_code`: Limited to HTTP status codes
- `result`: Binary (success/failure)
- `provider`: Limited to payment providers
- `error_code`: Limited to predefined error codes

**Avoid high-cardinality labels:**
- ❌ User IDs
- ❌ Order IDs
- ❌ Product IDs
- ❌ Email addresses
- ❌ Timestamps
- ❌ IP addresses

High-cardinality labels can cause Prometheus performance issues and excessive memory usage.

## Alerting Examples

Example Prometheus alerting rules (not included in this demo):

```yaml
groups:
  - name: shop_alerts
    rules:
      - alert: HighErrorRate
        expr: |
          sum(rate(shop_http_requests_total{status_code=~"5.."}[5m])) 
          / 
          sum(rate(shop_http_requests_total[5m])) > 0.05
        for: 5m
        annotations:
          summary: "High error rate detected (>5%)"
      
      - alert: LowPaymentSuccessRate
        expr: |
          sum(rate(shop_payment_attempts_total{result="success"}[5m])) 
          / 
          sum(rate(shop_payment_attempts_total[5m])) < 0.90
        for: 10m
        annotations:
          summary: "Payment success rate below 90%"
      
      - alert: SlowCheckout
        expr: |
          histogram_quantile(0.95, 
            sum(rate(shop_checkout_duration_seconds_bucket[5m])) by (le)
          ) > 2
        for: 5m
        annotations:
          summary: "P95 checkout latency above 2 seconds"
```

## Grafana Dashboard Panels

The pre-provisioned "Shop SRE Overview" dashboard includes panels for:

1. **Request Rate**: Total requests per second
2. **Error Rate**: 4xx and 5xx errors per second
3. **Request Latency**: P50, P95, P99 latencies
4. **Payment Success Rate**: Percentage of successful payments
5. **Payment Latency**: P50, P95, P99 payment latencies
6. **Checkout Success Rate**: Percentage of successful checkouts
7. **Slow Queries**: Related products queries exceeding 1 second
8. **HTTP Status Codes**: Breakdown by status code

Access the dashboard at: http://localhost:3000 (admin/admin)

## Metric Retention

- **Prometheus retention**: 15 days (default)
- **Scrape interval**: 15 seconds
- **Evaluation interval**: 15 seconds

To change retention, modify the Prometheus command in `docker-compose.yml`:
```yaml
command:
  - '--storage.tsdb.retention.time=30d'  # 30 days retention
```
