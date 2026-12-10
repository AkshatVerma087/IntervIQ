-- D69: what was worked out for one repo commit (the ingest-complete marker, the repo
-- profile, later the interview plan), so it is never paid for twice.
CREATE TABLE cache (
    repo_id UUID NOT NULL,
    commit_sha TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (repo_id, commit_sha, key)
);

-- D70: 'english' stems words, so "rejected" finds "rejects". A generated column can't
-- be changed in place: drop it (its GIN index goes with it) and add it again, which
-- recomputes it for every existing row.
ALTER TABLE chunks DROP COLUMN search;
ALTER TABLE chunks ADD COLUMN search tsvector GENERATED ALWAYS AS (
    to_tsvector(
        'english',
        translate(path, '/.-', '   ') || ' ' || coalesce(symbol, '') || ' ' || text
    )
) STORED;
CREATE INDEX chunks_search ON chunks USING GIN (search);
