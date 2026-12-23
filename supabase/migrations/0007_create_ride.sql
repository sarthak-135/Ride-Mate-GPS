begin;
-- Use the caller's existing RLS policies throughout the transaction.
create function public.create_ride_with_stops(p_ride jsonb, p_stops jsonb)
returns jsonb language plpgsql security invoker set search_path = ''
as $$
declare
    actor uuid := auth.uid();
    trip public.rides%rowtype;
begin
    if actor is null or actor is distinct from (p_ride->>'host_id')::uuid then
        raise insufficient_privilege;
    end if;
    if jsonb_typeof(p_stops) is distinct from 'array' then
        raise exception 'Expected a list of stops';
    end if;
    perform pg_advisory_xact_lock(hashtextextended(actor::text, 0));
    if exists (select 1 from public.rides where host_id=actor and status in ('draft','active')) then
        return jsonb_build_object('error','already_open');
    end if;
    begin
        insert into public.rides(host_id,name,join_code,start_name,start_lat,start_lng,
            dest_name,dest_lat,dest_lng,route_polyline,route_instructions,total_distance_m,
            est_duration_s,is_offline_ready)
        values(actor,p_ride->>'name',p_ride->>'join_code',p_ride->>'start_name',
            (p_ride->>'start_lat')::float8,(p_ride->>'start_lng')::float8,
            p_ride->>'dest_name',(p_ride->>'dest_lat')::float8,(p_ride->>'dest_lng')::float8,
            p_ride->>'route_polyline',p_ride->'route_instructions',
            (p_ride->>'total_distance_m')::integer,(p_ride->>'est_duration_s')::integer,
            coalesce((p_ride->>'is_offline_ready')::boolean,false))
        returning * into trip;
    exception when unique_violation then
        return jsonb_build_object('error','code_taken');
    end;
    insert into public.ride_members(ride_id,user_id,role,marker_color)
        values(trip.id,actor,'host','#FF5722');
    insert into public.ride_stops(ride_id,seq,name,lat,lng,stop_type,planned_halt_min,source)
        select trip.id,n,s->>'name',(s->>'lat')::float8,(s->>'lng')::float8,
               s->>'stop_type',(s->>'planned_halt_min')::integer,s->>'source'
        from jsonb_array_elements(p_stops) with ordinality as stops(s,n);
    return to_jsonb(trip);
end;
$$;
revoke all on function public.create_ride_with_stops(jsonb,jsonb) from public,anon;
grant execute on function public.create_ride_with_stops(jsonb,jsonb) to authenticated;
commit;
