-- RLS still checks ownership. Lock the ride and membership until insert
-- commits so a competing end/leave cannot slip between check and write.
-- Definer rights allow member row locks without granting ride updates.
create or replace function public.require_active_ping()
returns trigger language plpgsql security definer set search_path = ''
as $$
begin
    if auth.uid() is not null and auth.uid() <> new.user_id then
        raise insufficient_privilege using message = 'Cannot submit another rider''s location';
    end if;

    perform 1 from public.rides
    where id = new.ride_id and status = 'active' for share;
    if not found then
        raise insufficient_privilege using message = 'Location sharing requires an active ride';
    end if;

    perform 1 from public.ride_members
    where ride_id = new.ride_id and user_id = new.user_id and left_at is null for share;
    if not found then
        raise insufficient_privilege using message = 'Location sharing requires current membership';
    end if;
    return new;
end;
$$;
revoke all on function public.require_active_ping() from public, anon, authenticated;
drop trigger if exists require_active_ping on public.location_pings;
create trigger require_active_ping before insert on public.location_pings
for each row execute function public.require_active_ping();
