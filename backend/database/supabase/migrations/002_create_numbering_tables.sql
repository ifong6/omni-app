-- Migration: Create numbering_rules and numbering_sequences tables
-- Description: Stores per-template document numbering rules and atomic sequence counters
-- Depends on: 001 (for "Finance".set_updated_at function)

-- Create a local updated_at trigger function (avoids cross-schema dependency)
CREATE OR REPLACE FUNCTION user_template.set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- numbering_rules: stores detected/confirmed numbering patterns per template
-- ============================================================================

CREATE TABLE user_template.numbering_rules (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    template_id     UUID NOT NULL
                        REFERENCES user_template.quo_templates(id) ON DELETE CASCADE,
    field_key       VARCHAR(64) NOT NULL,
    doc_number_type VARCHAR(32) NOT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'pending_review'
                        CHECK (status IN ('pending_review', 'confirmed', 'disabled')),
    segments        JSONB NOT NULL,
    example_value   TEXT NOT NULL,
    format_pattern  TEXT,
    enable_revision BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),

    UNIQUE (template_id, field_key)
);

CREATE INDEX idx_numbering_rules_template_status
    ON user_template.numbering_rules(template_id, status);

-- Auto-update updated_at
CREATE TRIGGER trg_numbering_rules_updated_at
    BEFORE UPDATE ON user_template.numbering_rules
    FOR EACH ROW
    EXECUTE FUNCTION user_template.set_updated_at();


-- ============================================================================
-- numbering_sequences: atomic counters for document number generation
-- ============================================================================

CREATE TABLE user_template.numbering_sequences (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    prefix      TEXT NOT NULL,
    template_id UUID NOT NULL
                    REFERENCES user_template.quo_templates(id) ON DELETE CASCADE,
    last_seq    INTEGER NOT NULL DEFAULT 1,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),

    UNIQUE (prefix, template_id)
);

CREATE TRIGGER trg_numbering_sequences_updated_at
    BEFORE UPDATE ON user_template.numbering_sequences
    FOR EACH ROW
    EXECUTE FUNCTION user_template.set_updated_at();
