begin;

create table if not exists public.sanbay_runs (
  name text not null,
  captured timestamptz not null,
  body text not null,
  primary key (name, captured)
);
alter table public.sanbay_runs
  add column if not exists raw_cycle timestamptz,
  add column if not exists formula_version text;
alter table public.sanbay_runs enable row level security;
revoke all on public.sanbay_runs from public, anon, authenticated;
grant select on public.sanbay_runs to anon;
grant select, insert, update, delete on public.sanbay_runs to service_role;
drop policy if exists sanbay_public_read on public.sanbay_runs;
create policy sanbay_public_read on public.sanbay_runs for select to anon using (true);

commit;
