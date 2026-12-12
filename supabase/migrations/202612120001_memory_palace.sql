-- Apply once in the Supabase SQL Editor or via Supabase CLI migrations.
-- All browser/server requests use the user's JWT and the publishable key.
-- Do not set a service-role key in the Flask application.

create table if not exists public.memory_cards (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    person_name text not null check (char_length(person_name) between 1 and 100),
    relationship text not null check (relationship in ('Family', 'Friend', 'Mentor', 'Partner', 'Teacher', 'Other')),
    symbolic_title text not null check (char_length(symbolic_title) between 1 and 120),
    emotion text not null check (emotion in ('Grounded', 'Hopeful', 'Comforted', 'Inspired', 'Grateful', 'Nostalgic', 'Loved', 'Other')),
    memory text not null check (char_length(memory) between 1 and 5000),
    portrait_path text,
    artwork_path text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists memory_cards_user_created_idx
    on public.memory_cards (user_id, created_at desc, id desc);

alter table public.memory_cards enable row level security;
grant select, insert, update, delete on public.memory_cards to authenticated;

drop policy if exists "Users read their own memory cards" on public.memory_cards;
create policy "Users read their own memory cards"
    on public.memory_cards for select to authenticated
    using ((select auth.uid()) = user_id);

drop policy if exists "Users create their own memory cards" on public.memory_cards;
create policy "Users create their own memory cards"
    on public.memory_cards for insert to authenticated
    with check ((select auth.uid()) = user_id);

drop policy if exists "Users update their own memory cards" on public.memory_cards;
create policy "Users update their own memory cards"
    on public.memory_cards for update to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

drop policy if exists "Users delete their own memory cards" on public.memory_cards;
create policy "Users delete their own memory cards"
    on public.memory_cards for delete to authenticated
    using ((select auth.uid()) = user_id);

create or replace function public.set_memory_card_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists memory_cards_set_updated_at on public.memory_cards;
create trigger memory_cards_set_updated_at
    before update on public.memory_cards
    for each row execute function public.set_memory_card_updated_at();

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('memory-images', 'memory-images', false, 1572864, array['image/webp'])
on conflict (id) do update
set public = false,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists "Users read their own memory images" on storage.objects;
create policy "Users read their own memory images"
    on storage.objects for select to authenticated
    using (
        bucket_id = 'memory-images'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

drop policy if exists "Users upload their own memory images" on storage.objects;
create policy "Users upload their own memory images"
    on storage.objects for insert to authenticated
    with check (
        bucket_id = 'memory-images'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

drop policy if exists "Users delete their own memory images" on storage.objects;
create policy "Users delete their own memory images"
    on storage.objects for delete to authenticated
    using (
        bucket_id = 'memory-images'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );
