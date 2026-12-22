-- FAHIM AI v6.5-beta: persistent lead pipeline
-- Safe additive migration: creates a new table only.
-- Does not alter or delete chat_history or any existing table.

create table if not exists public.fahim_leads (
    id uuid primary key default gen_random_uuid(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    business_name text not null,
    website text,
    location text,
    business_type text,
    source_url text,
    evidence text,
    status text not null default 'Unverified',
    score numeric,
    details jsonb not null default '{}'::jsonb
);

create index if not exists fahim_leads_updated_at_idx
    on public.fahim_leads (updated_at desc);

alter table public.fahim_leads enable row level security;

-- No anon/authenticated policies are created.
-- Server-side Streamlit service-role access is required.

-- Keep updated_at accurate when a lead changes.
create or replace function public.set_fahim_leads_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists fahim_leads_set_updated_at on public.fahim_leads;

create trigger fahim_leads_set_updated_at
before update on public.fahim_leads
for each row
execute function public.set_fahim_leads_updated_at();
