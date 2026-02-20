-- ============================================================
-- Automated Book Generation System — Supabase Schema
-- Run this once in the Supabase SQL editor.
-- ============================================================

-- Enable UUID extension
create extension if not exists "uuid-ossp";

-- ─── books ──────────────────────────────────────────────────
create table if not exists books (
    id                          uuid primary key default uuid_generate_v4(),
    title                       text not null,
    notes_on_outline_before     text,           -- Editor notes BEFORE outline
    outline                     text,           -- Generated outline text
    notes_on_outline_after      text,           -- Editor notes AFTER seeing outline
    status_outline_notes        text default 'no',  -- yes | no | no_notes_needed
    final_review_notes          text,           -- Final review notes from editor
    final_review_notes_status   text default 'no',  -- yes | no | no_notes_needed
    book_output_status          text default 'pending',  -- pending | ready | paused | error
    output_file_url             text,           -- Supabase Storage URL of final .docx
    pipeline_state              text default 'pending',
    -- pending | outline_pending | outline_review | chapters_in_progress
    -- | compilation | done | paused
    created_at                  timestamptz default now(),
    updated_at                  timestamptz default now()
);

-- ─── outline_drafts ─────────────────────────────────────────
-- Stores every version of an outline for a book (before/after regeneration)
create table if not exists outline_drafts (
    id          uuid primary key default uuid_generate_v4(),
    book_id     uuid references books(id) on delete cascade,
    version     int not null default 1,
    outline     text not null,
    notes_used  text,
    created_at  timestamptz default now()
);

-- ─── chapters ───────────────────────────────────────────────
create table if not exists chapters (
    id                    uuid primary key default uuid_generate_v4(),
    book_id               uuid references books(id) on delete cascade,
    chapter_number        int not null,
    title                 text,
    content               text,
    summary               text,           -- LLM-generated summary of this chapter
    chapter_notes         text,           -- Editor notes for this chapter
    chapter_notes_status  text default 'no',  -- yes | no | no_notes_needed
    status                text default 'pending', -- pending | generated | approved
    version               int not null default 1, -- increments on regeneration
    created_at            timestamptz default now(),
    updated_at            timestamptz default now(),
    unique (book_id, chapter_number)
);

-- ─── notes_log ──────────────────────────────────────────────
-- Append-only audit log of all notes added at any stage
create table if not exists notes_log (
    id          uuid primary key default uuid_generate_v4(),
    book_id     uuid references books(id) on delete cascade,
    stage       text not null,  -- outline_before | outline_after | chapter_N | final
    note_text   text not null,
    created_at  timestamptz default now()
);

-- ─── Supabase Storage ───────────────────────────────────────
-- Create a public bucket called 'book-outputs' in the Supabase dashboard,
-- or run the following (requires storage permissions):
-- insert into storage.buckets (id, name, public) values ('book-outputs', 'book-outputs', false);

-- ─── Indexes ────────────────────────────────────────────────
create index if not exists idx_chapters_book_id on chapters(book_id);
create index if not exists idx_chapters_number  on chapters(book_id, chapter_number);
create index if not exists idx_outline_drafts_book on outline_drafts(book_id);
create index if not exists idx_notes_log_book   on notes_log(book_id);

-- ─── Updated-at trigger ─────────────────────────────────────
create or replace function update_updated_at()
returns trigger as $$
begin new.updated_at = now(); return new; end;
$$ language plpgsql;

create or replace trigger trg_books_updated_at
    before update on books
    for each row execute function update_updated_at();

create or replace trigger trg_chapters_updated_at
    before update on chapters
    for each row execute function update_updated_at();
