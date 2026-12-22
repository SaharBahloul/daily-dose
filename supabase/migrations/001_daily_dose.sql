begin;
create table public.editions (
 edition_date date primary key, created_at timestamptz not null default now(),
 published_at timestamptz, status text not null default 'draft' check(status in ('draft','published')),
 payload jsonb not null, check ((status='published') = (published_at is not null))
);
create table public.generation_logs (
 edition_date date primary key, token uuid not null, started_at timestamptz not null default now(),
 ended_at timestamptz, status text not null check(status in ('running','draft','failed')),
 provider text, model text, usage jsonb, error text
);
create table public.corrections (
 id bigint generated always as identity primary key, edition_date date not null references public.editions,
 created_at timestamptz not null default now(), explanation text not null, source_url text not null check(source_url ~ '^https://')
);
alter table public.editions enable row level security;
alter table public.generation_logs enable row level security;
alter table public.corrections enable row level security;
revoke all on public.editions,public.generation_logs,public.corrections from anon,authenticated;
grant select on public.editions,public.corrections to anon,authenticated;
create policy published_only on public.editions for select to anon,authenticated using(status='published');
create policy published_corrections on public.corrections for select to anon,authenticated using(exists(select 1 from public.editions e where e.edition_date=corrections.edition_date and e.status='published'));
create function public.claim_generation(p_day date,p_token uuid) returns boolean language plpgsql security definer set search_path=public as $$
begin
 if exists(select 1 from editions where edition_date=p_day) then return false; end if;
 insert into generation_logs(edition_date,token,status) values(p_day,p_token,'running') on conflict do nothing;
 return found;
end $$;
create function public.save_generation(p_day date,p_token uuid,p_payload jsonb,p_usage jsonb,p_provider text,p_model text) returns void language plpgsql security definer set search_path=public as $$
begin
 perform 1 from generation_logs where edition_date=p_day and token=p_token and status='running' for update;
 if not found then raise exception 'No generation lock'; end if;
 if p_payload->>'edition_date' <> p_day::text or jsonb_array_length(p_payload->'sections')<>7 then raise exception 'Invalid edition'; end if;
 insert into editions(edition_date,payload) values(p_day,p_payload);
 update generation_logs set status='draft',ended_at=now(),usage=p_usage,provider=p_provider,model=p_model where edition_date=p_day;
end $$;
create function public.fail_generation(p_day date,p_token uuid,p_error text) returns void language sql security definer set search_path=public as $$
 update generation_logs set status='failed',error=left(p_error,200),ended_at=now() where edition_date=p_day and token=p_token and status='running';
$$;
create function public.publish_reviewed_edition(p_day date) returns void language plpgsql security definer set search_path=public as $$
begin
 update editions set status='published',published_at=now() where edition_date=p_day and status='draft';
 if not found then raise exception 'Draft not found'; end if;
end $$;
create function public.recent_headlines() returns jsonb language sql security definer set search_path=public as $$
 select coalesce(jsonb_agg(item->>'headline'),'[]'::jsonb) from editions e,
 lateral jsonb_array_elements(e.payload->'sections') section,
 lateral jsonb_array_elements(section->'items') item where e.status='published' and e.edition_date>=current_date-7;
$$;
-- Privileged functions are never callable with a browser anon key or user session.
revoke all on function public.claim_generation(date,uuid),public.save_generation(date,uuid,jsonb,jsonb,text,text),public.fail_generation(date,uuid,text),public.publish_reviewed_edition(date),public.recent_headlines() from public,anon,authenticated;
grant execute on function public.claim_generation(date,uuid),public.save_generation(date,uuid,jsonb,jsonb,text,text),public.fail_generation(date,uuid,text),public.publish_reviewed_edition(date),public.recent_headlines() to service_role;
commit;
