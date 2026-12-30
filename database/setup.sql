CREATE TABLE IF NOT EXISTS codefusion_attempts (
  id TEXT NOT NULL PRIMARY KEY,
  register_no TEXT NOT NULL UNIQUE,
  token_hash TEXT NOT NULL UNIQUE,
  student TEXT NOT NULL,
  state TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'submitted')),
  score INTEGER NOT NULL DEFAULT 0,
  qualified INTEGER NOT NULL DEFAULT 0 CHECK (qualified IN (0, 1)),
  version INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  submitted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_attempts_created_at ON codefusion_attempts (created_at);
CREATE INDEX IF NOT EXISTS idx_attempts_status ON codefusion_attempts (status);
