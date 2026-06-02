import { Router } from 'express';
import { pool } from '../db.js';
import { asyncHandler, HttpError } from '../util.js';
import { relatedProductsDuration } from '../metrics.js';
import { logEvent } from '../logger.js';

const router = Router();

router.get(
  '/',
  asyncHandler(async (req, res) => {
    const { search, category, sort } = req.query as {
      search?: string;
      category?: string;
      sort?: string;
    };
    const clauses: string[] = [];
    const params: (string | number)[] = [];

    if (search) {
      clauses.push('(LOWER(name) LIKE ? OR LOWER(description) LIKE ?)');
      const needle = `%${search.toLowerCase()}%`;
      params.push(needle, needle);
    }
    if (category) {
      clauses.push('category = ?');
      params.push(category);
    }

    const where = clauses.length ? `WHERE ${clauses.join(' AND ')}` : '';
    const order = sort === 'price' ? 'ORDER BY price_cents ASC' : 'ORDER BY id DESC';

    const [rows] = await pool.execute<any[]>(
      `SELECT id, sku, name, category, price_cents, stock FROM products ${where} ${order} LIMIT 200`,
      params
    );
    res.json({ products: rows });
  })
);

router.get(
  '/:id',
  asyncHandler(async (req, res) => {
    const [[row]] = await pool.execute<any[]>(
      'SELECT id, sku, name, description, category, price_cents, stock FROM products WHERE id = ?',
      [req.params['id']!]
    );
    if (!row) throw new HttpError(404, 'not_found');
    res.json({ product: row });
  })
);

// Intentionally non-trivial: "customers also bought" via self-join across orders.
// No supporting indexes — a realistic slow query worth observing.
router.get(
  '/:id/related',
  asyncHandler(async (req, res) => {
    const start = Date.now();
    const product_id = req.params['id']!;
    
    const [rows] = await pool.execute<any[]>(
      `
      SELECT p.id, p.name, p.price_cents, COUNT(*) AS co_purchase_count
      FROM order_items oi1
      JOIN order_items oi2 ON oi1.order_id = oi2.order_id AND oi1.product_id != oi2.product_id
      JOIN products p ON p.id = oi2.product_id
      WHERE oi1.product_id = ?
      GROUP BY p.id, p.name, p.price_cents
      ORDER BY co_purchase_count DESC
      LIMIT 5
      `,
      [product_id]
    );
    
    const duration_ms = Date.now() - start;
    const duration = duration_ms / 1000;
    relatedProductsDuration.observe(duration);
    
    // Log related products query
    const resultCount = (rows as any[]).length;
    const SLOW_QUERY_THRESHOLD_MS = 1000; // 1 second
    
    logEvent({
      level: duration_ms > SLOW_QUERY_THRESHOLD_MS ? 'warn' : 'info',
      event: duration_ms > SLOW_QUERY_THRESHOLD_MS ? 'slow_query' : 'related_products_query',
      product_id,
      result_count: resultCount,
      duration_ms,
    });
    
    res.json({ related: rows });
  })
);

export default router;
