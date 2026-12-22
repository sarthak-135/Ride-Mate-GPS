begin;
drop policy "ride_members_insert_own" on public.ride_members;
create policy ride_members_insert_host on public.ride_members for insert to authenticated
with check (user_id = auth.uid() and role = 'host' and left_at is null and exists (
    select 1 from public.rides r where r.id = ride_id and r.host_id = auth.uid()
    and r.status in ('draft','active')
));

-- Self-service updates cannot grant membership, promote a rider or undo a departure.
create function public.guard_membership() returns trigger language plpgsql
set search_path = '' as $$
begin
    if (new.id,new.user_id,new.ride_id,new.role,new.marker_color,new.joined_at)
       is distinct from (old.id,old.user_id,old.ride_id,old.role,old.marker_color,old.joined_at)
       or (old.left_at is not null and new.left_at is distinct from old.left_at) then
        raise insufficient_privilege using message = 'Membership identity is fixed';
    end if;
    return new;
end;
$$;
create trigger guard_membership before update on public.ride_members
for each row execute function public.guard_membership();

create function public.join_invite(p_code text) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
    actor uuid := auth.uid();
    trip public.rides%rowtype;
    rider public.ride_members%rowtype;
    color text;
begin
    if actor is null or p_code is null or p_code !~ '^[A-HJ-NP-Z2-9]{6}$' then
        return jsonb_build_object('error','invalid');
    end if;
    -- Serialize capacity checks and status changes for this ride.
    select * into trip from public.rides where join_code::text = p_code for update;
    if not found or trip.status not in ('draft','active') then
        return jsonb_build_object('error','invalid');
    end if;
    select * into rider from public.ride_members
      where ride_id = trip.id and user_id = actor for update;
    if found then
        if rider.left_at is not null then
            return jsonb_build_object('error','left');
        end if;
        return to_jsonb(rider);
    end if;
    if actor = trip.host_id or not exists (
        select 1 from public.ride_members where ride_id = trip.id
        and user_id = trip.host_id and role = 'host' and left_at is null
    ) then
        return jsonb_build_object('error','invalid');
    end if;
    if (select count(*) from public.ride_members
        where ride_id = trip.id and left_at is null) >= trip.max_members then
        return jsonb_build_object('error','full');
    end if;
    select c into color from unnest(array['#2196F3','#4CAF50','#9C27B0','#FFC107',
        '#00BCD4','#E91E63','#8BC34A','#3F51B5','#009688']) with ordinality as colors(c,n)
    where not exists (select 1 from public.ride_members m
        where m.ride_id = trip.id and m.left_at is null and m.marker_color = c)
    order by n limit 1;
    insert into public.ride_members(ride_id,user_id,role,marker_color)
        values(trip.id,actor,'member',color) returning * into rider;
    return to_jsonb(rider);
end;
$$;
revoke all on function public.join_invite(text) from public, anon;
grant execute on function public.join_invite(text) to authenticated;
commit;
