-- Run once in the Supabase SQL Editor. No public read or write privileges.
create table if not exists public.codefusion_attempts (
 id uuid primary key,
 register_no text not null unique,
 token_hash text not null unique,
 student jsonb not null,
 state jsonb not null,
 status text not null default 'active' check (status in ('active','submitted')),
 score integer not null default 0,
 qualified boolean not null default false,
 version integer not null default 0,
 created_at timestamptz not null default now(),
 submitted_at timestamptz
);
alter table public.codefusion_attempts enable row level security;
revoke all on public.codefusion_attempts from anon, authenticated;
grant select, insert, update on public.codefusion_attempts to service_role;
-- No anon/authenticated policies. Only the server's private key can access records.
