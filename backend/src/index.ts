import express, { type NextFunction, type Request, type Response } from 'express';
import cors from 'cors';
import { config } from './config.js';
import { initSchema } from './db.js';
import { HttpError } from './util.js';
import authRouter from './routes/auth.js';
import productsRouter from './routes/products.js';
import cartRouter from './routes/cart.js';
import checkoutRouter from './routes/checkout.js';
import paymentRouter from './routes/payment.js';
import ordersRouter from './routes/orders.js';
import { register, httpRequestsTotal, httpRequestDuration } from './metrics.js';
import { logEvent } from './logger.js'; // cmment 

const app = express();
app.use(cors());
app.use(express.json());

// HTTP request metrics and logging middleware
app.use((req: Request, res: Response, next: NextFunction) => {
  const start = Date.now();
  
  res.on('finish', () => {
    const duration_ms = Date.now() - start;
    const duration = duration_ms / 1000;
    const route = req.route?.path || req.path;
    const labels = {
      method: req.method,
      route,
      status_code: res.statusCode.toString(),
    };
    
    // Record metrics
    httpRequestsTotal.inc(labels);
    httpRequestDuration.observe(labels, duration);
    
    // Log HTTP request event
    logEvent({
      level: 'info',
      event: 'http_request',
      method: req.method,
      route,
      status_code: res.statusCode,
      duration_ms,
    });
  });
  
  next();
});

app.get('/healthz', (_req, res) => {
  res.json({ ok: true });
});

app.get('/metrics', async (_req, res) => {
  res.set('Content-Type', register.contentType);
  res.end(await register.metrics());
});

app.use('/api/auth', authRouter);
app.use('/api/products', productsRouter);
app.use('/api/cart', cartRouter);
app.use('/api/checkout', checkoutRouter);
app.use('/api/payment', paymentRouter);
app.use('/api/orders', ordersRouter);

app.use((req: Request, res: Response) => {
  res.status(404).json({ error: 'not_found', path: req.path });
});

app.use((err: unknown, _req: Request, res: Response, _next: NextFunction) => {
  if (err instanceof HttpError) {
    res.status(err.status).json({ error: err.code, message: err.message });
    return;
  }
  console.error('unhandled_error', err);
  res.status(500).json({ error: 'internal_error' });
});

(async () => {
  await initSchema();
  app.listen(config.port, () => {
    console.log(`backend listening on :${config.port}`);
  });
})();
