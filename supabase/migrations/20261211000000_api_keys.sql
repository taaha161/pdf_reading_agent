-- API keys let AI agents and scripts call the scan API without a browser session.
-- Only a SHA-256 hash of each key is stored; the plaintext is shown to the user once.
-- prefix = first characters of the key (e.g. "bsk_live_ab12") so users can tell keys apart.
CREATE TABLE IF NOT EXISTS public.api_keys (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id TEXT NOT NULL,
  name TEXT NOT NULL,
  prefix TEXT NOT NULL,
  key_hash TEXT NOT NULL UNIQUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  last_used_at TIMESTAMPTZ,
  revoked_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS api_keys_user_id_idx ON public.api_keys (user_id);

-- Backend-only table (accessed via DATABASE_URL); no client access.
ALTER TABLE public.api_keys ENABLE ROW LEVEL SECURITY;

COMMENT ON TABLE public.api_keys IS
  'User API keys for agent/programmatic access. key_hash = sha256 hex of the full key; revoked_at set = key no longer works.';
