-- Vector store (D58, D59, D65). The vector extension itself is created by
-- infra/postgres/init, because creating it needs a superuser.
CREATE TABLE chunks (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    repo_id UUID NOT NULL,
    commit_sha TEXT NOT NULL,
    path TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    language TEXT,
    symbol TEXT,
    text TEXT NOT NULL,
    -- No fixed size: the dimension belongs to the embedding model (models.yaml).
    embedding vector NOT NULL,
    -- 'simple' = no English stemming or stop words, which suits code.
    -- Path separators become spaces so "auth/login.py" matches "login".
    search tsvector GENERATED ALWAYS AS (
        to_tsvector(
            'simple',
            translate(path, '/.-', '   ') || ' ' || coalesce(symbol, '') || ' ' || text
        )
    ) STORED
);

CREATE INDEX chunks_commit ON chunks (repo_id, commit_sha);
CREATE INDEX chunks_search ON chunks USING GIN (search);
