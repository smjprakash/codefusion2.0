CREATE DATABASE IF NOT EXISTS codefusion
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE codefusion;

CREATE TABLE IF NOT EXISTS codefusion_attempts (
  id CHAR(36) NOT NULL PRIMARY KEY,
  register_no VARCHAR(40) NOT NULL UNIQUE,
  token_hash CHAR(64) NOT NULL UNIQUE,
  student JSON NOT NULL,
  state JSON NOT NULL,
  status ENUM('active', 'submitted') NOT NULL DEFAULT 'active',
  score INT NOT NULL DEFAULT 0,
  qualified BOOLEAN NOT NULL DEFAULT FALSE,
  version INT NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  submitted_at DATETIME(3) NULL,
  INDEX idx_attempts_created_at (created_at),
  INDEX idx_attempts_status (status)
) ENGINE=InnoDB;
