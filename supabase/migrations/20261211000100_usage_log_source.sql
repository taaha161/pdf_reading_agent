-- Where each scan came from: web (the app), api (REST with an API key) or mcp (MCP server).
-- Lets us measure agent/API usage separately from the web app.
ALTER TABLE public.billing_usage_log
  ADD COLUMN IF NOT EXISTS source text NOT NULL DEFAULT 'web';
