-- Late language renames and issued contact slips are entries in one shared ledger.
-- The ledger is filled under a row lock, so the entry written first is the one every
-- later entry sees; requests that race resolve by entry order, not arrival order.
CREATE SEQUENCE handoff_ledger_seq;

ALTER TABLE runs ADD COLUMN ledger_seq bigint NOT NULL DEFAULT 0;
ALTER TABLE runs ADD COLUMN renames jsonb NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE runs ADD CONSTRAINT runs_renames_array CHECK (jsonb_typeof(renames) = 'array');
ALTER TABLE runs ADD CONSTRAINT runs_ledger_seq_nonnegative CHECK (ledger_seq >= 0);

CREATE TABLE language_renames (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ledger_seq bigint NOT NULL,
    office text NOT NULL,
    old_language text NOT NULL,
    new_language text NOT NULL,
    effective_week integer NOT NULL CHECK (effective_week BETWEEN 1 AND 52),
    recorded_by uuid REFERENCES users(id),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    CHECK (old_language <> new_language),
    UNIQUE (office, old_language)
);
CREATE INDEX language_renames_office ON language_renames (office, ledger_seq);

CREATE TABLE handoff_slips (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ledger_seq bigint NOT NULL,
    run_id uuid NOT NULL REFERENCES runs(id),
    office text NOT NULL,
    language text NOT NULL,
    original_language text NOT NULL,
    combination text NOT NULL,
    original_combination text NOT NULL,
    capacity integer NOT NULL CHECK (capacity BETWEEN 0 AND 500),
    position integer NOT NULL CHECK (position >= 1),
    scores jsonb NOT NULL,
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed')),
    issued_by uuid REFERENCES users(id),
    issued_at timestamptz NOT NULL DEFAULT now(),
    closed_by uuid REFERENCES users(id),
    closed_at timestamptz,
    disposition text CHECK (disposition IS NULL OR char_length(disposition) BETWEEN 8 AND 600),
    CHECK ((status = 'closed') = (closed_at IS NOT NULL)),
    UNIQUE (run_id, position, ledger_seq)
);
CREATE INDEX handoff_slips_ledger ON handoff_slips (ledger_seq, status);
CREATE INDEX handoff_slips_combination ON handoff_slips (office, language, status);
