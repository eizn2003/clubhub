-- Run once in the Supabase SQL editor after `python manage.py migrate`.
-- Django connects with the database owner role, which bypasses RLS, so the app is unaffected.
-- Enabling RLS with no policies blocks anonymous access to these tables through Supabase's public Data API.
do $$
declare t record;
begin
  for t in select tablename from pg_tables where schemaname = 'public' loop
    execute format('alter table public.%I enable row level security', t.tablename);
  end loop;
end $$;
