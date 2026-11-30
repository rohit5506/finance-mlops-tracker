-- Finance MLOps Tracker: Database Schema & Seed Data

-- 1. Users table
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. Categories table
CREATE TABLE IF NOT EXISTS categories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    type VARCHAR(20) NOT NULL CHECK (type IN ('income', 'expense')),
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 3. Transactions table
CREATE TABLE IF NOT EXISTS transactions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    amount NUMERIC(12, 2) NOT NULL CHECK (amount > 0),
    description VARCHAR(255) NOT NULL,
    transaction_date DATE NOT NULL,
    is_ml_predicted BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Composite index for efficient per-user date-range queries
CREATE INDEX IF NOT EXISTS idx_transactions_user_date
    ON transactions (user_id, transaction_date);

-- Seed users
INSERT INTO users (username, email, password_hash) VALUES
    ('alice', 'alice@finance.local', '$2b$12$placeholderhashforalice000000000000000000000000000000'),
    ('bob', 'bob@finance.local', '$2b$12$placeholderhashforbob00000000000000000000000000000000')
ON CONFLICT (username) DO NOTHING;

-- Seed categories
INSERT INTO categories (name, type, description) VALUES
    ('Salary', 'income', 'Monthly payroll and employment income'),
    ('Groceries', 'expense', 'Supermarket and food essentials'),
    ('Utilities', 'expense', 'Electricity, water, internet, and phone bills'),
    ('Dining Out', 'expense', 'Restaurants, cafes, and takeout'),
    ('Transport', 'expense', 'Public transit, fuel, and rideshares')
ON CONFLICT (name) DO NOTHING;

-- Seed 5 sample transactions
INSERT INTO transactions (user_id, category_id, amount, description, transaction_date, is_ml_predicted) VALUES
    (1, 1, 4500.00, 'Monthly salary deposit', '2026-11-01', FALSE),
    (1, 2, 128.45, 'Weekly grocery run at Whole Foods', '2026-11-03', TRUE),
    (1, 3, 94.20, 'Monthly fiber internet bill', '2026-11-05', FALSE),
    (1, 4, 42.80, 'Dinner at Thai Bistro', '2026-11-08', TRUE),
    (2, 5, 36.50, 'Metro pass top-up', '2026-11-10', TRUE);
