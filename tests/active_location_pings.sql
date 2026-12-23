-- Run as postgres on a disposable migrated database with Supabase auth.
begin;
insert into auth.users(id) values ('11111111-1111-4111-8111-111111111111');
insert into public.rides(id,host_id,name,join_code,start_name,start_lat,start_lng,dest_name,dest_lat,dest_lng)
values ('22222222-2222-4222-8222-222222222222','11111111-1111-4111-8111-111111111111','Ping test','PNGABC','A',0,0,'B',1,1);
insert into public.ride_members(ride_id,user_id,role,marker_color)
values ('22222222-2222-4222-8222-222222222222','11111111-1111-4111-8111-111111111111','host','#FF5722');

set local role authenticated;
set local request.jwt.claim.sub = '11111111-1111-4111-8111-111111111111';
do $$
declare
    trip uuid := '22222222-2222-4222-8222-222222222222';
    phase text;
begin
    foreach phase in array array['draft','active','ended','cancelled','left'] loop
        update public.rides set status = case when phase = 'left' then 'active' else phase end
        where id = trip;
        if not found then raise exception 'Missing test ride'; end if;
        if phase = 'left' then
            update public.ride_members set left_at = now() where ride_id = trip;
        end if;
        begin
            insert into public.location_pings(ride_id,user_id,lat,lng,recorded_at)
            values (trip,auth.uid(),1,2,now());
            if phase <> 'active' then raise exception 'Unexpected ping in %',phase; end if;
        exception when insufficient_privilege then
            if phase = 'active' then raise; end if;
        end;
    end loop;
end;
$$;
rollback;
