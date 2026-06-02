import { config } from './config.js';

export interface LogEvent {
  timestamp: string;
  level: 'info' | 'warn' | 'error';
  event: string;
  service: string;
  [key: string]: any;
}

const ELASTICSEARCH_URL = process.env.ELASTICSEARCH_URL || '';
const ELASTICSEARCH_INDEX = 'shop-logs';

/**
 * Log an event to stdout (JSON) and attempt to index it in Elasticsearch.
 * This is best-effort and non-blocking - failures won't crash the app.
 */
export async function logEvent(eventData: Omit<LogEvent, 'timestamp' | 'service'>): Promise<void> {
  const logEntry = {
    ...eventData,
    timestamp: new Date().toISOString(),
    service: 'shop-backend',
  } as LogEvent;

  // Always log to stdout
  console.log(JSON.stringify(logEntry));

  // Attempt to index in Elasticsearch (best-effort, non-blocking)
  if (ELASTICSEARCH_URL) {
    indexToElasticsearch(logEntry).catch((err) => {
      // Log error but don't throw - we don't want ES failures to break the app
      console.error(JSON.stringify({
        timestamp: new Date().toISOString(),
        level: 'warn',
        event: 'elasticsearch_index_failed',
        service: 'shop-backend',
        error: err.message,
      }));
    });
  }
}

/**
 * Index a log event to Elasticsearch.
 * Uses fire-and-forget approach with timeout.
 */
async function indexToElasticsearch(logEntry: LogEvent): Promise<void> {
  const url = `${ELASTICSEARCH_URL}/${ELASTICSEARCH_INDEX}/_doc`;
  
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 2000); // 2 second timeout

  try {
    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(logEntry),
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new Error(`ES returned ${response.status}`);
    }
  } finally {
    clearTimeout(timeoutId);
  }
}
