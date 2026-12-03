-- ---------------------------------------------------------------------------
-- NCI 0005 — Object storage buckets
--
-- Both buckets are private. Files are served either to staff through policies
-- or to the public through short-lived signed URLs issued server-side after an
-- authorisation check. Raw scientific files are never public-by-default.
-- ---------------------------------------------------------------------------

begin;

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
  ('nci-datasets', 'nci-datasets', false, null, null),
  ('nci-reports', 'nci-reports', false, 52428800, array['application/pdf'])
on conflict (id) do nothing;

-- Policies on storage.objects require ownership of the storage schema tables.
-- On some Supabase plans the migration role does not hold that ownership, so a
-- missing privilege is reported rather than aborting the migration. Where the
-- statements are skipped, the same policies must be created through the
-- Supabase dashboard; this is tracked in docs/CLOUD_DEPLOYMENT.md.
do $$
begin
  create policy nci_datasets_admin_manage
    on storage.objects for all to authenticated
    using (bucket_id = 'nci-datasets' and public.is_admin())
    with check (bucket_id = 'nci-datasets' and public.is_admin());
exception
  when insufficient_privilege then
    raise notice 'Skipped storage.objects policy nci_datasets_admin_manage: insufficient privilege';
  when duplicate_object then
    raise notice 'Storage policy nci_datasets_admin_manage already exists';
end;
$$;

do $$
begin
  create policy nci_datasets_staff_read
    on storage.objects for select to authenticated
    using (bucket_id = 'nci-datasets' and public.is_staff());
exception
  when insufficient_privilege then
    raise notice 'Skipped storage.objects policy nci_datasets_staff_read: insufficient privilege';
  when duplicate_object then
    raise notice 'Storage policy nci_datasets_staff_read already exists';
end;
$$;

do $$
begin
  create policy nci_reports_staff_read
    on storage.objects for select to authenticated
    using (bucket_id = 'nci-reports' and public.is_staff());
exception
  when insufficient_privilege then
    raise notice 'Skipped storage.objects policy nci_reports_staff_read: insufficient privilege';
  when duplicate_object then
    raise notice 'Storage policy nci_reports_staff_read already exists';
end;
$$;

commit;
