-- RideMate 0003_ride_delete.sql — allow hosts to delete their rides.
--
-- HOW TO APPLY: Supabase dashboard -> SQL editor -> paste -> Run.
--
-- WHY: rides had no DELETE policy, so RLS denied deletes entirely and there
-- was no way to remove a stuck draft. Deletes cascade to ride_stops,
-- ride_members, location_pings, and ride_alerts via ON DELETE CASCADE.

drop policy if exists "rides_delete_host_only" on public.rides;
create policy "rides_delete_host_only" on public.rides
    for delete to authenticated using (host_id = auth.uid());
