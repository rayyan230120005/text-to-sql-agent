CREATE TABLE advertisers (
    id              integer PRIMARY KEY,
    name            text NOT NULL UNIQUE,
    industry        text NOT NULL,
    created_at      date NOT NULL
);

CREATE TABLE campaigns (
    id              integer PRIMARY KEY,
    advertiser_id   integer NOT NULL REFERENCES advertisers(id),
    name            text NOT NULL,
    channel         text NOT NULL,
    status          text NOT NULL CHECK (status IN ('active', 'paused', 'completed', 'draft')),
    start_date      date NOT NULL,
    end_date        date NOT NULL,
    budget          numeric(12, 2) NOT NULL CHECK (budget >= 0)
);

CREATE TABLE users (
    id              integer PRIMARY KEY,
    country         text NOT NULL,
    signup_date     date NOT NULL
);

CREATE TABLE impressions (
    id              bigint PRIMARY KEY,
    campaign_id     integer NOT NULL REFERENCES campaigns(id),
    user_id         integer NOT NULL REFERENCES users(id),
    occurred_at     timestamptz NOT NULL,
    impressions     integer NOT NULL CHECK (impressions > 0),
    clicks          integer NOT NULL CHECK (clicks >= 0),
    conversions     integer NOT NULL CHECK (conversions >= 0),
    spend           numeric(10, 2) NOT NULL CHECK (spend >= 0)
);

INSERT INTO advertisers (id, name, industry, created_at)
SELECT n,
       (ARRAY['Northstar Media', 'Blue Oak Labs', 'Cedar Works', 'BrightPath',
              'Summit Goods', 'Orbit Travel', 'Harbor Health', 'Mosaic Home'])[((n - 1) % 8) + 1],
       (ARRAY['Technology', 'Retail', 'Finance', 'Travel', 'Health', 'Home'])[((n - 1) % 6) + 1],
       CURRENT_DATE - (n * 35)
FROM generate_series(1, 8) AS n;

INSERT INTO campaigns (id, advertiser_id, name, channel, status, start_date, end_date, budget)
SELECT n,
       ((n - 1) % 8) + 1,
       'Campaign ' || lpad(n::text, 2, '0'),
       (ARRAY['Search', 'Social', 'Display', 'Video'])[((n - 1) % 4) + 1],
       (ARRAY['active', 'paused', 'completed', 'draft'])[((n - 1) % 4) + 1],
       CURRENT_DATE - ((n % 300) + 30),
       CURRENT_DATE + ((n % 180) + 1),
       (25000 + (n * 2750))::numeric(12, 2)
FROM generate_series(1, 32) AS n;

INSERT INTO users (id, country, signup_date)
SELECT n,
       (ARRAY['Canada', 'United States', 'India', 'United Kingdom', 'Australia'])[((n - 1) % 5) + 1],
       CURRENT_DATE - ((n * 13) % 700)
FROM generate_series(1, 600) AS n;

INSERT INTO impressions
    (id, campaign_id, user_id, occurred_at, impressions, clicks, conversions, spend)
SELECT n,
       ((n * 7) % 32) + 1,
       ((n * 13) % 600) + 1,
       date_trunc('day', CURRENT_DATE)::timestamptz
           - (((n * 37) % 365) || ' days')::interval
           + (((n * 7919) % 86400) || ' seconds')::interval,
       (1 + (n % 5))::integer,
       (n % 4)::integer,
       CASE WHEN n % 11 = 0 THEN 1 ELSE 0 END,
       (0.20 + ((n % 37) * 0.13))::numeric(10, 2)
FROM generate_series(1, 12000) AS n;

CREATE INDEX impressions_campaign_id_idx ON impressions (campaign_id);
CREATE INDEX impressions_user_id_idx ON impressions (user_id);
CREATE INDEX impressions_occurred_at_idx ON impressions (occurred_at);

