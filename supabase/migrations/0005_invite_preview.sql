-- Only disclose the ride name and state to an authenticated code holder.
begin;
create function public.preview_invite(p_code text)
returns table(name text, status text)
language sql stable security definer set search_path = ''
as $$
    select r.name, r.status from public.rides r
    where auth.uid() is not null
      and p_code ~ '^[A-HJ-NP-Z2-9]{6}$'
      and r.join_code::text = p_code
      and r.status in ('draft','active');
$$;
revoke all on function public.preview_invite(text) from public, anon;
grant execute on function public.preview_invite(text) to authenticated;
commit;
