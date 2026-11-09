PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

INSERT OR IGNORE INTO tenants (id, name, created_at)
VALUES ('demo', 'Démo', '2026-01-01T00:00:00+00:00');

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'member')),
    created_at TEXT NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants (id)
);

CREATE TABLE IF NOT EXISTS imports (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'done', 'failed')),
    rows_total INTEGER NOT NULL DEFAULT 0,
    rows_ok INTEGER NOT NULL DEFAULT 0,
    rows_rejected INTEGER NOT NULL DEFAULT 0,
    error_report TEXT,
    created_by TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (created_by) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS dim_contact (
    tenant_id TEXT NOT NULL,
    contact_id TEXT NOT NULL,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL,
    segment TEXT NOT NULL,
    marketing_consent INTEGER NOT NULL CHECK (marketing_consent IN (0, 1)),
    lifecycle_stage TEXT NOT NULL,
    salesforce_id TEXT,
    source_import_id TEXT,
    income REAL,
    recency REAL,
    spend REAL,
    purchases REAL,
    accepted_campaigns INTEGER,
    response INTEGER,
    revenu REAL,
    depenses REAL,
    dernier_achat REAL,
    annee_naissance INTEGER,
    a_repondu INTEGER,
    date_derniere_reponse TEXT,
    PRIMARY KEY (tenant_id, contact_id),
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (source_import_id) REFERENCES imports (id)
);

CREATE TABLE IF NOT EXISTS dim_campaign (
    tenant_id TEXT NOT NULL,
    campaign_id TEXT NOT NULL,
    campaign_name TEXT NOT NULL,
    segment TEXT NOT NULL,
    channel TEXT NOT NULL CHECK (channel IN ('email', 'sms', 'social')),
    intent TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('approved', 'needs_review', 'blocked')),
    risk_score INTEGER NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
    subject TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    cta TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, campaign_id),
    FOREIGN KEY (tenant_id) REFERENCES tenants (id)
);

CREATE TABLE IF NOT EXISTS fact_engagement (
    tenant_id TEXT NOT NULL,
    campaign_id TEXT NOT NULL,
    sends INTEGER NOT NULL DEFAULT 0,
    delivered INTEGER NOT NULL DEFAULT 0,
    opens INTEGER NOT NULL DEFAULT 0,
    clicks INTEGER NOT NULL DEFAULT 0,
    conversions INTEGER NOT NULL DEFAULT 0,
    unsubscribes INTEGER NOT NULL DEFAULT 0,
    revenue_eur REAL NOT NULL DEFAULT 0,
    CHECK (sends >= 0 AND delivered >= 0 AND delivered <= sends),
    CHECK (opens >= 0 AND opens <= delivered),
    CHECK (clicks >= 0 AND clicks <= opens),
    CHECK (conversions >= 0 AND conversions <= clicks),
    CHECK (unsubscribes >= 0 AND unsubscribes <= delivered),
    CHECK (revenue_eur >= 0),
    PRIMARY KEY (tenant_id, campaign_id),
    FOREIGN KEY (tenant_id, campaign_id) REFERENCES dim_campaign (tenant_id, campaign_id)
);

CREATE TABLE IF NOT EXISTS fact_security_finding (
    finding_id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT NOT NULL,
    campaign_id TEXT,
    source TEXT NOT NULL,
    code TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    message TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants (id),
    FOREIGN KEY (tenant_id, campaign_id) REFERENCES dim_campaign (tenant_id, campaign_id)
);

CREATE TABLE IF NOT EXISTS fact_agent_action (
    action_id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT NOT NULL,
    action TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants (id)
);

CREATE TABLE IF NOT EXISTS targeting_run (
    tenant_id TEXT PRIMARY KEY,
    audience INTEGER NOT NULL,
    selected_count INTEGER NOT NULL,
    hits INTEGER NOT NULL,
    predicted_rate REAL NOT NULL,
    observed_rate REAL NOT NULL,
    threshold REAL NOT NULL,
    mix TEXT NOT NULL DEFAULT '{}',
    source TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants (id)
);

CREATE TABLE IF NOT EXISTS campaign_drafts (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    created_by TEXT,
    brief TEXT NOT NULL DEFAULT '',
    segment TEXT NOT NULL DEFAULT '',
    channel TEXT NOT NULL DEFAULT 'email',
    step INTEGER NOT NULL DEFAULT 1,
    payload TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'ready')),
    updated_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants (id)
);

CREATE INDEX IF NOT EXISTS idx_contact_tenant ON dim_contact (tenant_id);
CREATE INDEX IF NOT EXISTS idx_campaign_tenant ON dim_campaign (tenant_id);
CREATE INDEX IF NOT EXISTS idx_engagement_tenant ON fact_engagement (tenant_id);
CREATE INDEX IF NOT EXISTS idx_finding_tenant ON fact_security_finding (tenant_id);
CREATE INDEX IF NOT EXISTS idx_action_tenant ON fact_agent_action (tenant_id);
CREATE INDEX IF NOT EXISTS idx_targeting_run_tenant ON targeting_run (tenant_id);
CREATE INDEX IF NOT EXISTS idx_draft_tenant ON campaign_drafts (tenant_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_user_tenant ON users (tenant_id);
CREATE INDEX IF NOT EXISTS idx_import_tenant ON imports (tenant_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_contact_tenant_email ON dim_contact (tenant_id, email);
CREATE INDEX IF NOT EXISTS idx_contact_import ON dim_contact (tenant_id, source_import_id);
CREATE INDEX IF NOT EXISTS idx_contact_segment ON dim_contact (tenant_id, segment);
CREATE INDEX IF NOT EXISTS idx_campaign_status ON dim_campaign (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_finding_campaign ON fact_security_finding (tenant_id, campaign_id);

DROP VIEW IF EXISTS vw_campaign_performance;

CREATE VIEW vw_campaign_performance AS
SELECT
    c.tenant_id,
    c.campaign_id,
    c.campaign_name,
    c.segment,
    c.channel,
    c.intent,
    c.status,
    c.risk_score,
    c.created_at,
    e.sends,
    e.delivered,
    e.opens,
    e.clicks,
    e.conversions,
    e.unsubscribes,
    e.revenue_eur,
    CAST(e.opens AS REAL) / NULLIF(e.delivered, 0) AS open_rate,
    CAST(e.clicks AS REAL) / NULLIF(e.delivered, 0) AS ctr,
    CAST(e.conversions AS REAL) / NULLIF(e.clicks, 0) AS conversion_rate,
    CAST(e.unsubscribes AS REAL) / NULLIF(e.delivered, 0) AS unsubscribe_rate,
    e.revenue_eur / NULLIF(e.sends, 0) AS revenue_per_send
FROM dim_campaign AS c
LEFT JOIN fact_engagement AS e
    ON e.tenant_id = c.tenant_id AND e.campaign_id = c.campaign_id;
