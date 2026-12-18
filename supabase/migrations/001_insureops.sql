-- Run against your Supabase project's PostgreSQL database.
create extension if not exists vector with schema extensions;
create extension if not exists pgcrypto;

create table public.policies (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  version text not null,
  effective_from date not null,
  effective_to date,
  synthetic boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(name, version),
  check(effective_to is null or effective_to >= effective_from)
);
create table public.policy_documents (
  id uuid primary key default gen_random_uuid(),
  policy_id uuid not null references public.policies(id),
  source_url text,
  storage_path text not null unique,
  content_hash text not null unique,
  status text not null check(status in ('processing','ready','review_required','failed')),
  page_count integer,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create table public.document_chunks (
  id uuid primary key default gen_random_uuid(),
  document_id uuid not null references public.policy_documents(id) on delete cascade,
  ordinal integer not null,
  page_number integer not null check(page_number > 0),
  section_heading text,
  clause text,
  content text not null,
  embedding extensions.vector(1536) not null,
  search_vector tsvector generated always as (to_tsvector('english', content)) stored,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(document_id, ordinal)
);
create index documents_policy on public.policy_documents(policy_id);
create index chunks_embedding_hnsw on public.document_chunks using hnsw (embedding extensions.vector_cosine_ops);
create index chunks_keyword_gin on public.document_chunks using gin(search_vector);
create index chunks_document on public.document_chunks(document_id);
create table public.ingestion_jobs (
  id uuid primary key default gen_random_uuid(),
  document_id uuid references public.policy_documents(id),
  status text not null check(status in ('processing','ready','review_required','failed','duplicate')),
  detail text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create table public.chat_threads (
  id uuid primary key default gen_random_uuid(),
  title text not null default 'Policy conversation',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index ingestion_document on public.ingestion_jobs(document_id);
create table public.chat_messages (
  id uuid primary key default gen_random_uuid(),
  sequence bigint generated always as identity,
  thread_id uuid not null references public.chat_threads(id) on delete cascade,
  role text not null check(role in ('user','assistant')),
  content text not null,
  sources jsonb not null default '[]',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index messages_thread_date on public.chat_messages(thread_id, sequence);

create function public.touch_updated_at() returns trigger language plpgsql set search_path = '' as $$
begin new.updated_at = now(); return new; end $$;
do $$ declare t text; begin
  foreach t in array array['policies','policy_documents','document_chunks','ingestion_jobs','chat_threads','chat_messages'] loop
    execute format('create trigger touch_updated_at before update on public.%I for each row execute function public.touch_updated_at()', t);
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon, authenticated', t);
  end loop;
end $$;

-- One RPC: metadata filtering, dense + keyword retrieval, then RRF.
create function public.hybrid_search(
  query_embedding extensions.vector(1536), query_text text,
  policy_ids uuid[] default null, policy_version text default null,
  as_of date default null, candidate_count integer default 20, rrf_k integer default 60
) returns table (
  id uuid, content text, page_number integer, section_heading text, clause text,
  policy_id uuid, policy_name text, version text, synthetic boolean,
  source_url text, score double precision
) language sql stable set search_path = public, extensions as $$
  with eligible as materialized (
    select c.*, p.id as pid, p.name as pname, p.version as pversion, p.synthetic,
           d.source_url
    from document_chunks c
    join policy_documents d on d.id = c.document_id
    join policies p on p.id = d.policy_id
    where d.status = 'ready'
      and (policy_ids is null or p.id = any(policy_ids))
      and (policy_version is null or p.version = policy_version)
      and (as_of is null or (p.effective_from <= as_of and (p.effective_to is null or p.effective_to >= as_of)))
  ), dense as (
    select id, row_number() over(order by embedding <=> query_embedding, id) as rank
    from eligible order by embedding <=> query_embedding, id
    limit least(greatest(candidate_count, 1), 50)
  ), keyword as (
    select id, row_number() over(order by ts_rank_cd(search_vector, websearch_to_tsquery('english', query_text)) desc, id) as rank
    from eligible where search_vector @@ websearch_to_tsquery('english', query_text)
    order by ts_rank_cd(search_vector, websearch_to_tsquery('english', query_text)) desc, id
    limit least(greatest(candidate_count, 1), 50)
  ), fused as (
    select coalesce(d.id,k.id) as id,
      coalesce(1.0/(greatest(rrf_k,1)+d.rank),0) + coalesce(1.0/(greatest(rrf_k,1)+k.rank),0) as score
    from dense d full outer join keyword k on d.id=k.id
  )
  select e.id,e.content,e.page_number,e.section_heading,e.clause,e.pid,e.pname,
         e.pversion,e.synthetic,e.source_url,f.score::double precision
  from fused f join eligible e on e.id=f.id
  order by f.score desc,e.id limit least(greatest(candidate_count,1),50);
$$;
revoke all on function public.hybrid_search from public, anon, authenticated;
grant execute on function public.hybrid_search to service_role;

insert into storage.buckets (id,name,public,file_size_limit,allowed_mime_types)
values ('policy-documents','policy-documents',false,20971520,array['application/pdf'])
on conflict (id) do nothing;
