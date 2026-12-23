-- Optional privileged smoke test. Applies no changes to published editions.
-- Run once in Supabase SQL Editor. Never grant this function to public visitors.
begin;
create or replace function public.test_automation_transaction(p_payload jsonb)
returns boolean language plpgsql security definer set search_path=public as $$
declare
  test_day date := '0001-01-01';
  test_token uuid := gen_random_uuid();
  payload jsonb;
begin
  if exists(select 1 from editions where edition_date=test_day)
     or exists(select 1 from generation_logs where edition_date=test_day) then
    raise exception 'Reserved test date is occupied; no changes made';
  end if;
  payload := jsonb_set(p_payload,'{edition_date}',to_jsonb(test_day::text));
  begin
    if not public.claim_generation(test_day,test_token) then
      raise exception 'Could not claim transactional test';
    end if;
    perform public.save_generation(test_day,test_token,payload,'{"test":true}'::jsonb,'test','transaction');
    perform public.publish_reviewed_edition(test_day);
    if not exists(select 1 from editions where edition_date=test_day and status='published') then
      raise exception 'Transactional publication not visible';
    end if;
    -- Raising this exception rolls back every write in this subtransaction.
    raise exception using errcode='P7001',message='Rollback successful smoke test';
  exception when sqlstate 'P7001' then
    return true;
  end;
end $$;
revoke all on function public.test_automation_transaction(jsonb) from public,anon,authenticated;
grant execute on function public.test_automation_transaction(jsonb) to service_role;
commit;
