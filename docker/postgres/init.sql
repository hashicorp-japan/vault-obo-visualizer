-- 銀行与信承認デモ用のシードデータ
-- Vault の DB Secrets Engine は postgres スーパーユーザで接続し、
-- リクエストごとに短命の動的ユーザを払い出してこのテーブルを読ませる。

CREATE TABLE IF NOT EXISTS credit_applications (
    id            SERIAL PRIMARY KEY,
    customer_name TEXT    NOT NULL,
    amount        NUMERIC NOT NULL,
    score         INT     NOT NULL,
    status        TEXT    NOT NULL DEFAULT 'pending'
);

INSERT INTO credit_applications (customer_name, amount, score, status) VALUES
    ('Acme Corp',      500000, 720, 'pending'),
    ('Globex Trading', 1200000, 680, 'review'),
    ('Initech LLC',    250000, 750, 'approved'),
    ('Umbrella K.K.',  3000000, 610, 'pending');
