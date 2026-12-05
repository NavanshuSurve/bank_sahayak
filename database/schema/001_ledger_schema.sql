-- Bank Sahayak prototype ledger schema
--
-- Model-derived reconstruction; not authoritative original-bank DDL.
-- Apply only after explicit review approval to the isolated local database.
-- No Django-managed authentication/application tables are defined here.

BEGIN;

CREATE TABLE public.customers (
    customer_id uuid PRIMARY KEY,
    customer_code varchar(20) NOT NULL UNIQUE,
    full_name varchar(100) NOT NULL,
    email varchar(150) UNIQUE,
    phone varchar(20),
    city varchar(80),
    customer_status varchar(20) NOT NULL,
    created_at timestamptz NOT NULL
);

CREATE TABLE public.accounts (
    account_id uuid PRIMARY KEY,
    account_number varchar(24) NOT NULL UNIQUE,
    customer_id uuid NOT NULL,
    account_type varchar(20) NOT NULL,
    balance numeric(14, 2) NOT NULL,
    currency varchar(3) NOT NULL,
    account_status varchar(20) NOT NULL,
    opened_at timestamptz NOT NULL,
    CONSTRAINT accounts_customer_fk
        FOREIGN KEY (customer_id)
        REFERENCES public.customers (customer_id)
);

CREATE TABLE public.transactions (
    transaction_id uuid PRIMARY KEY,
    reference_number varchar(40) NOT NULL UNIQUE,
    account_id uuid NOT NULL,
    transaction_type varchar(20) NOT NULL,
    amount numeric(14, 2) NOT NULL,
    description varchar(250),
    transaction_status varchar(20) NOT NULL,
    occurred_at timestamptz NOT NULL,
    CONSTRAINT transactions_account_fk
        FOREIGN KEY (account_id)
        REFERENCES public.accounts (account_id)
);

CREATE TABLE public.loans (
    loan_id uuid PRIMARY KEY,
    customer_id uuid NOT NULL,
    loan_type varchar(30) NOT NULL,
    principal_amount numeric(14, 2) NOT NULL,
    annual_interest_rate numeric(5, 2) NOT NULL,
    tenure_months integer NOT NULL,
    outstanding_amount numeric(14, 2) NOT NULL,
    loan_status varchar(20) NOT NULL,
    created_at timestamptz NOT NULL,
    CONSTRAINT loans_customer_fk
        FOREIGN KEY (customer_id)
        REFERENCES public.customers (customer_id)
);

CREATE TABLE public.service_requests (
    request_id uuid PRIMARY KEY,
    ticket_number varchar(30) NOT NULL UNIQUE,
    customer_id uuid NOT NULL,
    category varchar(40) NOT NULL,
    description text NOT NULL,
    priority varchar(10) NOT NULL,
    status varchar(20) NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    CONSTRAINT service_requests_customer_fk
        FOREIGN KEY (customer_id)
        REFERENCES public.customers (customer_id)
);

-- Required for the ORM's customer-scoped queries and ordered histories.
CREATE INDEX accounts_customer_id_idx
    ON public.accounts (customer_id);

CREATE INDEX transactions_account_occurred_idx
    ON public.transactions (account_id, occurred_at DESC);

CREATE INDEX loans_customer_created_idx
    ON public.loans (customer_id, created_at DESC);

CREATE INDEX service_requests_customer_created_idx
    ON public.service_requests (customer_id, created_at DESC);

COMMIT;
