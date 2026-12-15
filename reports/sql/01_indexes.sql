-- Indexes for the joins and filters the reports use. Safe to run on every refresh.
create index if not exists encounter_flat_type_idx on flat.encounter_flat (encounter_type);
create index if not exists encounter_flat_subject_idx on flat.encounter_flat (subject_ref);
create index if not exists encounter_flat_org_idx on flat.encounter_flat (org_ref);
create index if not exists observation_flat_encounter_idx on flat.observation_flat (encounter_ref);
create index if not exists observation_flat_type_idx on flat.observation_flat (obs_type);
create index if not exists condition_flat_subject_idx on flat.condition_flat (subject_ref);
