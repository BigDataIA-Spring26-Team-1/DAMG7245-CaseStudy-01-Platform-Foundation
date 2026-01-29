-- ==========================================
-- ORGAIR PLATFORM FOUNDATION - SNOWFLAKE DDL
-- (Snowflake-compatible: no CHECK, no INDEX)
-- ==========================================

-- Industries table
CREATE TABLE IF NOT EXISTS industries (
    id STRING PRIMARY KEY,
    name STRING NOT NULL UNIQUE,
    sector STRING NOT NULL,
    hr_base NUMBER(5,2),
    created_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- Companies table
CREATE TABLE IF NOT EXISTS companies (
    id STRING PRIMARY KEY,
    name STRING NOT NULL,
    ticker STRING,
    industry_id STRING,
    position_factor NUMBER(4,3) DEFAULT 0.0,
    is_deleted BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    updated_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    CONSTRAINT fk_companies_industry
        FOREIGN KEY (industry_id) REFERENCES industries(id)
);

-- Assessments table
CREATE TABLE IF NOT EXISTS assessments (
    id STRING PRIMARY KEY,
    company_id STRING NOT NULL,
    assessment_type STRING NOT NULL,
    assessment_date DATE NOT NULL,
    status STRING DEFAULT 'draft',
    primary_assessor STRING,
    secondary_assessor STRING,
    vr_score NUMBER(5,2),
    confidence_lower NUMBER(5,2),
    confidence_upper NUMBER(5,2),
    created_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    CONSTRAINT fk_assessments_company
        FOREIGN KEY (company_id) REFERENCES companies(id)
);

-- Dimension scores table
CREATE TABLE IF NOT EXISTS dimension_scores (
    id STRING PRIMARY KEY,
    assessment_id STRING NOT NULL,
    dimension STRING NOT NULL,
    score NUMBER(5,2) NOT NULL,
    weight NUMBER(4,3),
    confidence NUMBER(4,3) DEFAULT 0.8,
    evidence_count INT DEFAULT 0,
    created_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    CONSTRAINT fk_dimension_scores_assessment
        FOREIGN KEY (assessment_id) REFERENCES assessments(id),
    CONSTRAINT uq_assessment_dimension UNIQUE (assessment_id, dimension)
);