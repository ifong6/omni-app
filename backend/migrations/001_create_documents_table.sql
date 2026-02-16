-- Create the documents table in the same schema as templates
-- Run this against your Supabase database

CREATE TABLE IF NOT EXISTS user_template_quotation.documents (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL,
    template_id UUID REFERENCES user_template_quotation.templates(id) ON DELETE SET NULL,
    template_name TEXT NOT NULL DEFAULT '',
    doc_type    TEXT NOT NULL DEFAULT 'quotation',
    file_name   TEXT NOT NULL DEFAULT '',
    field_values JSONB DEFAULT '{}'::jsonb,
    line_items  JSONB DEFAULT '[]'::jsonb,
    html        TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_documents_user_id ON user_template_quotation.documents(user_id);
CREATE INDEX IF NOT EXISTS idx_documents_doc_type ON user_template_quotation.documents(doc_type);
CREATE INDEX IF NOT EXISTS idx_documents_created_at ON user_template_quotation.documents(created_at DESC);
