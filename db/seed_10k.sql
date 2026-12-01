-- Seed 10,000 realistic random transactions for user_id = 1 over the last 365 days

INSERT INTO transactions (user_id, category_id, amount, description, transaction_date, is_ml_predicted)
SELECT
    1 AS user_id,
    cat_id AS category_id,
    ROUND((random() * 245 + 5)::numeric, 2) AS amount,
    CASE cat_id
        WHEN 1 THEN (ARRAY['Freelance payout', 'Bonus deposit', 'Consulting invoice', 'Dividend credit', 'Reimbursement'])[1 + floor(random() * 5)::int]
        WHEN 2 THEN (ARRAY['Whole Foods market', 'Trader Joes run', 'Local grocery store', 'Fresh produce haul', 'Supermarket essentials'])[1 + floor(random() * 5)::int]
        WHEN 3 THEN (ARRAY['Electric utility bill', 'Water service charge', 'Fiber internet bill', 'Mobile phone plan', 'Gas heating bill'])[1 + floor(random() * 5)::int]
        WHEN 4 THEN (ARRAY['Coffee shop', 'Thai bistro dinner', 'Lunch sandwich spot', 'Sushi takeout', 'Weekend brunch'])[1 + floor(random() * 5)::int]
        ELSE (ARRAY['Metro card reload', 'City bus fare', 'Rideshare trip', 'Fuel station fill-up', 'Commuter rail ticket'])[1 + floor(random() * 5)::int]
    END || ' #' || gs AS description,
    (CURRENT_DATE - floor(random() * 365)::int) AS transaction_date,
    (random() < 0.7) AS is_ml_predicted
FROM generate_series(1, 10000) AS gs
CROSS JOIN LATERAL (
    SELECT (1 + ((gs - 1 + floor(random() * 5)::int) % 5)) AS cat_id
) AS c;
