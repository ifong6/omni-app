-- Migration: Create Finance.user table for template onboarding
-- Description: Stores per-user template status and app unlock state

-- Create enum for template status
CREATE TYPE "Finance".template_status AS ENUM (
    'missing',
    'default',
    'uploaded',
    'generated'
);

-- Create the user table in Finance schema
CREATE TABLE "Finance"."user" (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    quotation_template_status "Finance".template_status NOT NULL DEFAULT 'missing',
    invoice_template_status   "Finance".template_status NOT NULL DEFAULT 'missing',
    receipt_template_status   "Finance".template_status NOT NULL DEFAULT 'missing',
    is_app_unlocked           BOOLEAN NOT NULL DEFAULT FALSE,
    created_at                TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Auto-update updated_at on row change
CREATE OR REPLACE FUNCTION "Finance".set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_user_updated_at
    BEFORE UPDATE ON "Finance"."user"
    FOR EACH ROW
    EXECUTE FUNCTION "Finance".set_updated_at();

-- RLS: users can only read/write their own row
ALTER TABLE "Finance"."user" ENABLE ROW LEVEL SECURITY;

CREATE POLICY user_self_select ON "Finance"."user"
    FOR SELECT USING (auth.uid() = id);

CREATE POLICY user_self_insert ON "Finance"."user"
    FOR INSERT WITH CHECK (auth.uid() = id);

CREATE POLICY user_self_update ON "Finance"."user"
    FOR UPDATE USING (auth.uid() = id);
