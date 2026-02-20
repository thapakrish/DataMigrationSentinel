-- DMS Sentinel: Seed schema and sample data
-- Run against Aurora PostgreSQL after cluster is available

-- Users table
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL,
    age INTEGER,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Orders table
CREATE TABLE IF NOT EXISTS orders (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    amount DECIMAL(10,2) NOT NULL,
    discount DECIMAL(5,2) DEFAULT 0,
    status VARCHAR(20) DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT NOW()
);

-- Transactions table
CREATE TABLE IF NOT EXISTS transactions (
    id SERIAL PRIMARY KEY,
    order_id INTEGER REFERENCES orders(id),
    payment_method VARCHAR(50),
    amount DECIMAL(10,2) NOT NULL,
    processed_at TIMESTAMP DEFAULT NOW()
);

-- Clear existing data for idempotent reruns
TRUNCATE transactions, orders, users RESTART IDENTITY CASCADE;

-- Seed users
INSERT INTO users (name, email, age) VALUES
    ('Alice Johnson', 'alice@example.com', 28),
    ('Bob Smith', 'bob@example.com', 35),
    ('Carol Williams', 'carol@example.com', 42),
    ('David Brown', 'david@example.com', 23),
    ('Eve Davis', 'eve@example.com', 31),
    ('Frank Miller', 'frank@example.com', 45),
    ('Grace Wilson', 'grace@example.com', 29),
    ('Henry Moore', 'henry@example.com', 38),
    ('Ivy Taylor', 'ivy@example.com', 26),
    ('Jack Anderson', 'jack@example.com', 33);

-- Generate more users (up to ~100)
INSERT INTO users (name, email, age)
SELECT
    'User_' || i,
    'user_' || i || '@example.com',
    20 + (i % 40)
FROM generate_series(11, 100) AS i;

-- Seed orders
INSERT INTO orders (user_id, amount, discount, status)
SELECT
    (i % 100) + 1,
    ROUND((RANDOM() * 500 + 10)::numeric, 2),
    ROUND((RANDOM() * 50)::numeric, 2),
    (ARRAY['pending', 'completed', 'shipped', 'cancelled'])[1 + (i % 4)]
FROM generate_series(1, 100) AS i;

-- Seed transactions
INSERT INTO transactions (order_id, payment_method, amount)
SELECT
    (i % 100) + 1,
    (ARRAY['credit_card', 'debit_card', 'paypal', 'bank_transfer'])[1 + (i % 4)],
    ROUND((RANDOM() * 500 + 10)::numeric, 2)
FROM generate_series(1, 100) AS i;
