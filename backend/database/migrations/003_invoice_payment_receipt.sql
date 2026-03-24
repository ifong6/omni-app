-- Migration 003: Invoice, Payment & Receipt tables
-- Creates the invoicing pipeline: invoice -> invoice_item, payment -> receipt

CREATE TABLE "Finance".invoice (
  id SERIAL PRIMARY KEY,
  invoice_no VARCHAR(50) UNIQUE NOT NULL,
  job_id INTEGER NOT NULL REFERENCES "Finance".design_job(id),
  date_issued DATE NOT NULL,
  date_due DATE,
  status VARCHAR(20) NOT NULL DEFAULT 'Unpaid',
  currency CHAR(3) NOT NULL DEFAULT 'MOP',
  total_amount NUMERIC(14,2) NOT NULL DEFAULT 0,
  notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE "Finance".invoice_item (
  id SERIAL PRIMARY KEY,
  invoice_id INTEGER NOT NULL REFERENCES "Finance".invoice(id),
  quotation_id INTEGER REFERENCES "Finance".quotation(id),
  description TEXT NOT NULL,
  quantity NUMERIC(10,2) DEFAULT 1,
  unit_price NUMERIC(14,2) NOT NULL,
  amount NUMERIC(14,2) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE "Finance".payment (
  id SERIAL PRIMARY KEY,
  payment_no VARCHAR(50) UNIQUE,
  invoice_id INTEGER NOT NULL REFERENCES "Finance".invoice(id),
  amount NUMERIC(14,2) NOT NULL,
  payment_date DATE NOT NULL,
  payment_method VARCHAR(20),
  reference TEXT,
  notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE "Finance".receipt (
  id SERIAL PRIMARY KEY,
  receipt_no VARCHAR(50) UNIQUE NOT NULL,
  payment_id INTEGER NOT NULL REFERENCES "Finance".payment(id),
  date_issued DATE NOT NULL DEFAULT CURRENT_DATE,
  notes TEXT,
  template_url TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
