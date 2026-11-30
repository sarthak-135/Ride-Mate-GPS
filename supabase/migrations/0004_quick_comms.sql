-- RideMate 0004_quick_comms.sql — extra one-tap message types.
--
-- HOW TO APPLY: Supabase dashboard -> SQL editor -> paste -> Run.
--
-- WHY: Rollout-style quick comms ("Slow down", "Pulling over", "Wait for me")
-- need alert types beyond the v1 set. Postgres has no ALTER CHECK shortcut,
-- so drop the old constraint and re-add it extended.

alter table public.ride_alerts drop constraint if exists ride_alerts_type_check;
alter table public.ride_alerts
    add constraint ride_alerts_type_check
    check (type in (
        'sos', 'stopping', 'resuming', 'fuel', 'left_behind', 'stop_reached',
        'slow_down', 'pull_over', 'wait_up'
    ));
