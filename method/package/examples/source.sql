CREATE TABLE depots(id INTEGER PRIMARY KEY, commissioned_at TEXT);
CREATE TABLE transfers(id INTEGER PRIMARY KEY,
    sender_id INTEGER NOT NULL UNIQUE REFERENCES depots(id),
    receiver_id INTEGER NOT NULL UNIQUE REFERENCES depots(id),
    dispatched_at TEXT, received_at TEXT);
INSERT INTO depots VALUES (10,'2025-01-01 00:00:00'),(20,'2025-01-02 00:00:00'),
                          (30,'2025-01-03 00:00:00');
INSERT INTO transfers VALUES (1,10,20,'2025-03-01 09:00:00','2025-03-01 10:00:00'),
                             (2,20,30,'2025-03-02 09:00:00','2025-03-02 10:00:00');
