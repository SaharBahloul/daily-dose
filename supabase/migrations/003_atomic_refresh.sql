-- Allows an explicitly requested current-day refresh without deleting a public
-- edition. The previous revision is retained privately; all changes are atomic.
begin;
create table if not exists public.edition_revisions (
 id bigint generated always as identity primary key,
 edition_date date not null,
 previous_published_at timestamptz not null,
 replaced_at timestamptz not null default now(),
 payload jsonb not null
);
alter table public.edition_revisions enable row level security;
revoke all on public.edition_revisions from public,anon,authenticated;

create or replace function public.claim_refresh(p_day date,p_token uuid)
returns boolean language plpgsql security definer set search_path=public as $$
begin
 if p_day is distinct from (now() at time zone 'Europe/Paris')::date then raise exception 'Refresh must use the current Paris date'; end if;
 if not exists(select 1 from editions where edition_date=p_day and status='published') then return false; end if;
 insert into generation_logs(edition_date,token,status) values(p_day,p_token,'running')
 on conflict(edition_date) do update set token=excluded.token,status='running',started_at=now(),ended_at=null,error=null
 where generation_logs.status<>'running';
 return found;
end $$;

create or replace function public.publish_refresh(p_day date,p_token uuid,p_expected_published_at timestamptz,p_payload jsonb,p_usage jsonb,p_provider text,p_model text)
returns void language plpgsql security definer set search_path=public as $$
declare old_row editions%rowtype;
begin
 if p_day is distinct from (now() at time zone 'Europe/Paris')::date then raise exception 'Refresh must use the current Paris date'; end if;
 perform 1 from generation_logs where edition_date=p_day and token=p_token and status='running' for update;
 if not found then raise exception 'No refresh lock'; end if;
 if jsonb_typeof(p_payload) is distinct from 'object' or p_payload->>'edition_date' is distinct from p_day::text then raise exception 'Invalid refresh date'; end if;
 if jsonb_typeof(p_payload->'sections') is distinct from 'array' then raise exception 'Invalid sections'; end if;
 if jsonb_array_length(p_payload->'sections')<>7 or p_payload#>>'{automation,status}' is distinct from 'validated' then raise exception 'Refresh must be validated and complete'; end if;
 select * into old_row from editions where edition_date=p_day and status='published' for update;
 if not found or old_row.published_at is distinct from p_expected_published_at then raise exception 'Edition changed during refresh; no overwrite'; end if;
 insert into edition_revisions(edition_date,previous_published_at,payload) values(p_day,old_row.published_at,old_row.payload);
 update editions set payload=p_payload,published_at=now() where edition_date=p_day;
 update generation_logs set status='draft',ended_at=now(),usage=p_usage,provider=p_provider,model=p_model where edition_date=p_day and token=p_token;
end $$;

create or replace function public.test_refresh_transaction(p_payload jsonb)
returns boolean language plpgsql security definer set search_path=public as $$
declare test_day date := (now() at time zone 'Europe/Paris')::date; test_token uuid := gen_random_uuid(); previous_time timestamptz;
begin
 select published_at into previous_time from editions where edition_date=test_day and status='published';
 if previous_time is null then raise exception 'No current-day publication to test'; end if;
 begin
  if not public.claim_refresh(test_day,test_token) then raise exception 'Refresh already running'; end if;
  perform public.publish_refresh(test_day,test_token,previous_time,p_payload,'{"test":true}'::jsonb,'test','transaction');
  raise exception using errcode='P7001',message='Rollback successful refresh test';
 exception when sqlstate 'P7001' then return true;
 end;
end $$;
revoke all on function public.claim_refresh(date,uuid),public.publish_refresh(date,uuid,timestamptz,jsonb,jsonb,text,text),public.test_refresh_transaction(jsonb) from public,anon,authenticated;
grant execute on function public.claim_refresh(date,uuid),public.publish_refresh(date,uuid,timestamptz,jsonb,jsonb,text,text),public.test_refresh_transaction(jsonb) to service_role;
commit;
