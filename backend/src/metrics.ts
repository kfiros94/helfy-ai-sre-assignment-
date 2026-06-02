import { Registry, Counter, Histogram, collectDefaultMetrics } from 'prom-client';

// Create a custom registry
export const register = new Registry();

// Collect default metrics (CPU, memory, etc.)
collectDefaultMetrics({ register });

// HTTP request metrics
export const httpRequestsTotal = new Counter({
  name: 'shop_http_requests_total',
  help: 'Total number of HTTP requests',
  labelNames: ['method', 'route', 'status_code'],
  registers: [register],
});

export const httpRequestDuration = new Histogram({
  name: 'shop_http_request_duration_seconds',
  help: 'Duration of HTTP requests in seconds',
  labelNames: ['method', 'route', 'status_code'],
  buckets: [0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1, 2, 5],
  registers: [register],
});

// Checkout domain metrics
export const checkoutAttemptsTotal = new Counter({
  name: 'shop_checkout_attempts_total',
  help: 'Total number of checkout attempts',
  labelNames: ['result', 'error_code'],
  registers: [register],
});

export const checkoutDuration = new Histogram({
  name: 'shop_checkout_duration_seconds',
  help: 'Duration of checkout operations in seconds',
  labelNames: ['result'],
  buckets: [0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5],
  registers: [register],
});

// Payment domain metrics
export const paymentAttemptsTotal = new Counter({
  name: 'shop_payment_attempts_total',
  help: 'Total number of payment attempts',
  labelNames: ['result', 'provider', 'error_code'],
  registers: [register],
});

export const paymentDuration = new Histogram({
  name: 'shop_payment_duration_seconds',
  help: 'Duration of payment operations in seconds',
  labelNames: ['result', 'provider'],
  buckets: [0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10],
  registers: [register],
});

// Related products domain metrics
export const relatedProductsDuration = new Histogram({
  name: 'shop_related_products_duration_seconds',
  help: 'Duration of related products query in seconds',
  buckets: [0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10],
  registers: [register],
});
