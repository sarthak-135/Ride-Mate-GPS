-- RideMate 0002_profile_trigger.sql — auto-create profile on signup.
--
-- HOW TO APPLY: same as 0001 — Supabase dashboard -> SQL editor -> paste -> Run.
--
-- WHY: the app inserts into public.profiles right after sign-up, but when
-- "Confirm email" is enabled there is no session yet, so the client insert
-- violates RLS (42501). A SECURITY DEFINER trigger on auth.users creates the
-- row server-side, bypassing RLS entirely. The app's upsert then becomes an
-- idempotent top-up of display_name / vehicle fields once the session exists.

create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    insert into public.profiles (id, display_name, vehicle_type)
    values (
        new.id,
        coalesce(new.raw_user_meta_data ->> 'display_name', 'Rider'),
        coalesce(new.raw_user_meta_data ->> 'vehicle_type', 'bike')
    )
    on conflict (id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute function public.handle_new_user();
