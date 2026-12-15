-- Reporting views over the flat tables. The engine stores every column as text, so the views cast to real types and
-- turn '' into NULL once, here, instead of in every Metabase question. Safe to run on every refresh.
create schema if not exists reports;

-- One row per encounter, with the patient and the facility it happened at.
create or replace view reports.encounter as
select e.id,
       e.encounter_type,
       e.status,
       nullif(e.period_start, '')::timestamptz as started_at,
       nullif(e.period_end, '')::timestamptz   as ended_at,
       e.subject_ref,
       p.gender                                as patient_gender,
       nullif(p.birth_date, '')::date          as patient_birth_date,
       o.name                                  as facility,
       o.district                              as district,
       e.screening_result,
       e.ncd_patient_status,
       e.is_initial_review
from flat.encounter_flat e
left join flat.patient_flat p      on e.subject_ref = 'Patient/' || p.id
left join flat.organization_flat o on e.org_ref = 'Organization/' || o.id;

-- One row per observation; value_quantity becomes a number.
create or replace view reports.observation as
select id,
       obs_type,
       code_text,
       status,
       encounter_ref,
       nullif(effective, '')::timestamptz as observed_at,
       nullif(value_quantity, '')::numeric as value_quantity,
       nullif(value_string, '')           as value_string
from flat.observation_flat;

-- Encounters per month and type, the shape most trend charts want.
create or replace view reports.encounters_by_month as
select date_trunc('month', started_at)::date as month,
       coalesce(encounter_type, 'unknown')   as encounter_type,
       count(*)                              as encounters,
       count(distinct subject_ref)           as patients
from reports.encounter
where started_at is not null
group by 1, 2;

-- Distinct patients that had each type of encounter.
create or replace view reports.patients_by_encounter_type as
select coalesce(encounter_type, 'unknown') as encounter_type, count(distinct subject_ref) as patients
from reports.encounter
group by 1;
