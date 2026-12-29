-- Invented rates. They are not real customs tariffs.
INSERT INTO tariffs (chapter, rate_bps, valid) VALUES
    ('49', 0,    '[2020-01-01,)'),
    ('61', 1200, '[2020-01-01,)'),
    ('62', 1200, '[2020-01-01,)'),
    ('64', 1700, '[2020-01-01,)'),
    ('84', 200,  '[2020-01-01,)'),
    ('85', 370,  '[2020-01-01,)'),
    ('95', 470,  '[2020-01-01,)');

INSERT INTO restricted_chapters (chapter, reason) VALUES
    ('36', 'explosives'),
    ('93', 'weapons and ammunition');
