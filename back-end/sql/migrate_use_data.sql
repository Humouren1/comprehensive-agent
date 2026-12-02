-- Only for the existing empty use_data table containing id INT and name VARCHAR(255).
-- manage.py checks the table shape and row count before running this statement.
ALTER TABLE use_data
    CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci,
    MODIFY COLUMN id INT NOT NULL AUTO_INCREMENT,
    ADD PRIMARY KEY (id),
    ADD COLUMN email VARCHAR(254) COLLATE utf8mb4_bin NOT NULL,
    ADD COLUMN password_hash VARCHAR(255) NOT NULL,
    ADD COLUMN is_active TINYINT(1) NOT NULL DEFAULT 1,
    ADD COLUMN created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ADD UNIQUE KEY uq_use_data_email (email);
