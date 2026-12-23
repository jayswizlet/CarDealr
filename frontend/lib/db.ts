import { Pool } from "pg";

const LOCAL = "postgresql://postgres:postgres@localhost:5432/cardealr"; // docker-compose.yml

function createPool() {
  const url = process.env.DATABASE_URL ?? (process.env.NODE_ENV === "production" ? undefined : LOCAL);
  if (!url) throw new Error("DATABASE_URL is not set");
  const pool = new Pool({ connectionString: url, max: 3, connectionTimeoutMillis: 10_000 });
  // The hosted database sleeps when idle and drops connections. Without a listener that would crash the
  // server; with one, the pool just opens a new connection next time.
  pool.on("error", (e) => console.error("Idle database connection closed:", e.message));
  return pool;
}

// Next.js reloads modules during development; reuse one pool instead of opening more each time.
const globals = globalThis as unknown as { pool?: Pool };

export async function query<T>(sql: string, params: unknown[] = []): Promise<T[]> {
  globals.pool ??= createPool();
  return (await globals.pool.query(sql, params)).rows as T[];
}
