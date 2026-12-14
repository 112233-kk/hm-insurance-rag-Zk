-- Schema only. Create synthetic fixtures in your local environment.

CREATE TABLE IF NOT EXISTS app_metadata (
    key VARCHAR(100) PRIMARY KEY,
    value TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(80) NOT NULL UNIQUE,
    email VARCHAR(160) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    display_name VARCHAR(100),
    status VARCHAR(30) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS products (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    clause_name VARCHAR(300) NOT NULL,
    category VARCHAR(50) NOT NULL,
    insurer VARCHAR(120) NOT NULL,
    image_url TEXT,
    description TEXT,
    min_premium DECIMAL(14,2),
    max_premium DECIMAL(14,2),
    target_group VARCHAR(300),
    highlights TEXT[],
    status VARCHAR(30) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_products_category CHECK (category IN ('medical', 'critical_illness', 'accident', 'life'))
);

CREATE TABLE IF NOT EXISTS rate_table_files (
    id UUID PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id),
    file_name VARCHAR(300) NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    file_hash VARCHAR(64),
    parser_version VARCHAR(50),
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    validation_report JSONB,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    activated_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT chk_rate_table_files_status CHECK (status IN ('pending', 'parsed', 'validated', 'active', 'failed'))
);

CREATE TABLE IF NOT EXISTS rate_plans (
    id UUID PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id),
    plan_code VARCHAR(80) NOT NULL,
    plan_name VARCHAR(200) NOT NULL,
    rate_type VARCHAR(50) NOT NULL,
    currency VARCHAR(10) NOT NULL DEFAULT 'CNY',
    required_params JSONB NOT NULL DEFAULT '[]'::jsonb,
    optional_params JSONB NOT NULL DEFAULT '[]'::jsonb,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uk_rate_plans_product_code UNIQUE (product_id, plan_code),
    CONSTRAINT chk_rate_plans_status CHECK (status IN ('active', 'inactive')),
    CONSTRAINT chk_rate_plans_type CHECK (rate_type IN (
        'fixed_plan_premium',
        'age_band_plan_premium',
        'per_1000_sum_assured',
        'per_10000_sum_assured',
        'coverage_amount_matrix',
        'rider_rate'
    ))
);

CREATE TABLE IF NOT EXISTS rate_table_items (
    id UUID PRIMARY KEY,
    rate_file_id UUID REFERENCES rate_table_files(id),
    product_id BIGINT NOT NULL REFERENCES products(id),
    plan_code VARCHAR(80) NOT NULL,
    rate_type VARCHAR(50) NOT NULL,
    age_min INT,
    age_max INT,
    gender VARCHAR(20) NOT NULL DEFAULT 'all',
    occupation_class VARCHAR(20) NOT NULL DEFAULT 'all',
    social_security VARCHAR(20) NOT NULL DEFAULT 'all',
    payment_period VARCHAR(50),
    coverage_period VARCHAR(50),
    coverage_amount DECIMAL(14,2),
    deductible DECIMAL(14,2),
    dimensions JSONB NOT NULL DEFAULT '{}'::jsonb,
    rate_value DECIMAL(18,6),
    premium DECIMAL(14,2),
    source_page INT,
    source_table VARCHAR(200),
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_rate_table_items_status CHECK (status IN ('active', 'inactive')),
    CONSTRAINT chk_rate_table_items_gender CHECK (gender IN ('male', 'female', 'unisex', 'all')),
    CONSTRAINT chk_rate_table_items_social_security CHECK (social_security IN ('yes', 'no', 'all')),
    CONSTRAINT chk_rate_table_items_non_negative CHECK (
        (rate_value IS NULL OR rate_value >= 0)
        AND (premium IS NULL OR premium >= 0)
    )
);

CREATE TABLE IF NOT EXISTS premium_quotes (
    id UUID PRIMARY KEY,
    user_id BIGINT REFERENCES users(id),
    product_id BIGINT NOT NULL REFERENCES products(id),
    request_params JSONB NOT NULL,
    result JSONB NOT NULL,
    total_premium DECIMAL(14,2) NOT NULL,
    pricing_mode VARCHAR(30) NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_premium_quotes_pricing_mode CHECK (pricing_mode IN ('table', 'demo_formula'))
);

CREATE TABLE IF NOT EXISTS orders (
    id UUID PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id),
    thread_id UUID,
    order_number VARCHAR(40) NOT NULL UNIQUE,
    confirmation_id VARCHAR(60) UNIQUE,
    idempotency_key VARCHAR(160) UNIQUE,
    items JSONB NOT NULL,
    quote_ids UUID[] NOT NULL DEFAULT '{}',
    total_premium DECIMAL(14,2) NOT NULL,
    recommendation_snapshot JSONB,
    status VARCHAR(30) NOT NULL DEFAULT 'pending_payment',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_orders_status CHECK (status IN ('pending_payment', 'pending_policy', 'paid', 'completed', 'cancelled'))
);

CREATE TABLE IF NOT EXISTS claims (
    id UUID PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id),
    product_id BIGINT REFERENCES products(id),
    claim_type VARCHAR(50) NOT NULL,
    amount DECIMAL(14,2),
    description TEXT,
    status VARCHAR(30) NOT NULL DEFAULT 'submitted',
    submitted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_claims_type CHECK (claim_type IN ('medical', 'accident', 'critical_illness', 'life')),
    CONSTRAINT chk_claims_status CHECK (status IN ('submitted', 'reviewing', 'approved', 'rejected', 'paid'))
);

CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);

CREATE INDEX IF NOT EXISTS idx_products_status ON products(status);

CREATE INDEX IF NOT EXISTS idx_rate_items_lookup
    ON rate_table_items(product_id, plan_code, age_min, age_max, gender, payment_period, coverage_period, status);

CREATE INDEX IF NOT EXISTS idx_rate_items_dimensions ON rate_table_items USING GIN(dimensions);

CREATE INDEX IF NOT EXISTS idx_premium_quotes_user ON premium_quotes(user_id);

CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);

CREATE INDEX IF NOT EXISTS idx_orders_idempotency ON orders(idempotency_key);

CREATE INDEX IF NOT EXISTS idx_claims_user ON claims(user_id);

ALTER TABLE orders
    ADD COLUMN IF NOT EXISTS idempotency_fingerprint VARCHAR(64);

CREATE TABLE IF NOT EXISTS product_pricing_schemas (
    id UUID PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id),
    scenario VARCHAR(80) NOT NULL DEFAULT 'premium_by_coverage',
    schema_version VARCHAR(80) NOT NULL,
    schema_json JSONB NOT NULL,
    schema_hash VARCHAR(64),
    status VARCHAR(20) NOT NULL DEFAULT 'draft',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    activated_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT uk_product_pricing_schema_version UNIQUE (product_id, scenario, schema_version),
    CONSTRAINT chk_product_pricing_schemas_status CHECK (status IN ('draft', 'active', 'inactive'))
);

CREATE TABLE IF NOT EXISTS insurer_api_adapters (
    id UUID PRIMARY KEY,
    insurer_code VARCHAR(80) NOT NULL UNIQUE,
    adapter_type VARCHAR(40) NOT NULL,
    adapter_name VARCHAR(120) NOT NULL,
    base_url VARCHAR(500),
    auth_type VARCHAR(40) NOT NULL DEFAULT 'none',
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_insurer_api_adapters_type CHECK (adapter_type IN ('mock', 'http')),
    CONSTRAINT chk_insurer_api_adapters_status CHECK (status IN ('active', 'inactive'))
);

CREATE TABLE IF NOT EXISTS product_pricing_bindings (
    id UUID PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id),
    pricing_schema_id UUID NOT NULL REFERENCES product_pricing_schemas(id),
    adapter_id UUID NOT NULL REFERENCES insurer_api_adapters(id),
    external_product_code VARCHAR(120) NOT NULL,
    api_code VARCHAR(120) NOT NULL,
    field_mapping JSONB NOT NULL DEFAULT '{}'::jsonb,
    response_mapping JSONB NOT NULL DEFAULT '{}'::jsonb,
    mock_config JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_product_pricing_bindings_status CHECK (status IN ('active', 'inactive'))
);

ALTER TABLE premium_quotes
    ADD COLUMN IF NOT EXISTS pricing_schema_id UUID REFERENCES product_pricing_schemas(id),
    ADD COLUMN IF NOT EXISTS schema_version VARCHAR(80),
    ADD COLUMN IF NOT EXISTS adapter_id UUID REFERENCES insurer_api_adapters(id),
    ADD COLUMN IF NOT EXISTS answers JSONB,
    ADD COLUMN IF NOT EXISTS external_request JSONB,
    ADD COLUMN IF NOT EXISTS external_response JSONB;

ALTER TABLE premium_quotes DROP CONSTRAINT IF EXISTS chk_premium_quotes_pricing_mode;

ALTER TABLE premium_quotes
    ADD CONSTRAINT chk_premium_quotes_pricing_mode CHECK (
        pricing_mode IN ('table', 'demo_formula', 'mock_adapter', 'insurer_api', 'local_fallback')
    );

CREATE INDEX IF NOT EXISTS idx_product_pricing_schemas_product
    ON product_pricing_schemas(product_id, scenario, status);

CREATE INDEX IF NOT EXISTS idx_product_pricing_bindings_product
    ON product_pricing_bindings(product_id, status);

CREATE TABLE IF NOT EXISTS insurance_plans (
    id UUID PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id),
    plan_name VARCHAR(120) NOT NULL,
    summary TEXT,
    insured_profile JSONB NOT NULL DEFAULT '{}'::jsonb,
    annual_premium_budget DECIMAL(14, 2),
    status VARCHAR(30) NOT NULL DEFAULT 'uninsured',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_insurance_plans_budget
        CHECK (annual_premium_budget IS NULL OR annual_premium_budget >= 0),
    CONSTRAINT chk_insurance_plans_status
        CHECK (status IN ('uninsured', 'applying', 'insured'))
);

CREATE TABLE IF NOT EXISTS insurance_plan_items (
    id UUID PRIMARY KEY,
    plan_id UUID NOT NULL REFERENCES insurance_plans(id) ON DELETE CASCADE,
    product_id BIGINT NOT NULL REFERENCES products(id),
    priority INT NOT NULL DEFAULT 1 CHECK (priority >= 1),
    recommendation_reason TEXT,
    annual_premium_budget DECIMAL(14, 2),
    status VARCHAR(30) NOT NULL DEFAULT 'uninsured',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_insurance_plan_items_budget
        CHECK (annual_premium_budget IS NULL OR annual_premium_budget >= 0),
    CONSTRAINT chk_insurance_plan_items_status
        CHECK (status IN ('uninsured', 'insured')),
    CONSTRAINT uk_insurance_plan_items_plan_product
        UNIQUE (plan_id, product_id)
);

CREATE INDEX IF NOT EXISTS idx_insurance_plans_user
    ON insurance_plans(user_id, status);

CREATE INDEX IF NOT EXISTS idx_insurance_plan_items_plan
    ON insurance_plan_items(plan_id, status);

CREATE TABLE IF NOT EXISTS policies (
    id UUID PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id),
    product_id BIGINT NOT NULL REFERENCES products(id),
    policy_number VARCHAR(60) NOT NULL UNIQUE,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    effective_at TIMESTAMP WITH TIME ZONE NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_policies_status
        CHECK (status IN ('pending', 'active', 'expired', 'terminated'))
);

ALTER TABLE claims
    ADD COLUMN IF NOT EXISTS policy_id UUID REFERENCES policies(id),
    ADD COLUMN IF NOT EXISTS claim_number VARCHAR(60);

CREATE UNIQUE INDEX IF NOT EXISTS uk_claims_claim_number
    ON claims(claim_number)
    WHERE claim_number IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_policies_user_status_effective
    ON policies(user_id, status, effective_at DESC);

CREATE INDEX IF NOT EXISTS idx_claims_user_policy_updated
    ON claims(user_id, policy_id, updated_at DESC);

COMMENT ON TABLE app_metadata IS '业务服务的数据库元数据与初始化标记';

COMMENT ON COLUMN app_metadata.key IS '元数据键';

COMMENT ON COLUMN app_metadata.value IS '元数据值';

COMMENT ON COLUMN app_metadata.created_at IS '创建时间';

COMMENT ON TABLE users IS '保险商城用户账户';

COMMENT ON COLUMN users.id IS '用户主键';

COMMENT ON COLUMN users.username IS '登录用户名';

COMMENT ON COLUMN users.email IS '用户邮箱';

COMMENT ON COLUMN users.password_hash IS '加密后的登录密码';

COMMENT ON COLUMN users.display_name IS '用户展示名称';

COMMENT ON COLUMN users.status IS '账户状态';

COMMENT ON COLUMN users.created_at IS '创建时间';

COMMENT ON COLUMN users.updated_at IS '最后更新时间';

COMMENT ON TABLE products IS '保险商城在售及历史保险产品';

COMMENT ON COLUMN products.id IS '产品主键';

COMMENT ON COLUMN products.name IS '商城展示名称';

COMMENT ON COLUMN products.clause_name IS '主条款文件名，包含 .pdf 后缀';

COMMENT ON COLUMN products.category IS '险种分类：医疗、重疾、意外或寿险';

COMMENT ON COLUMN products.insurer IS '承保保险公司';

COMMENT ON COLUMN products.image_url IS '产品展示图片地址';

COMMENT ON COLUMN products.description IS '产品简介';

COMMENT ON COLUMN products.min_premium IS '产品公开的最低年缴保费参考';

COMMENT ON COLUMN products.max_premium IS '产品公开的最高保费参考，可为空';

COMMENT ON COLUMN products.target_group IS '适用人群说明';

COMMENT ON COLUMN products.highlights IS '产品亮点列表';

COMMENT ON COLUMN products.status IS '产品状态';

COMMENT ON COLUMN products.created_at IS '创建时间';

COMMENT ON COLUMN products.updated_at IS '最后更新时间';

COMMENT ON TABLE rate_table_files IS '从保险公司费率文件抽取的文件级记录';

COMMENT ON COLUMN rate_table_files.id IS '费率文件主键';

COMMENT ON COLUMN rate_table_files.product_id IS '所属产品';

COMMENT ON COLUMN rate_table_files.file_name IS '费率文件名';

COMMENT ON COLUMN rate_table_files.file_path IS '费率文件路径';

COMMENT ON COLUMN rate_table_files.file_hash IS '文件内容哈希';

COMMENT ON COLUMN rate_table_files.parser_version IS '解析器版本';

COMMENT ON COLUMN rate_table_files.status IS '解析和校验状态';

COMMENT ON COLUMN rate_table_files.validation_report IS '结构化校验报告';

COMMENT ON COLUMN rate_table_files.created_at IS '创建时间';

COMMENT ON COLUMN rate_table_files.activated_at IS '启用时间';

COMMENT ON TABLE rate_plans IS '产品费率计划及试算参数定义';

COMMENT ON COLUMN rate_plans.id IS '费率计划主键';

COMMENT ON COLUMN rate_plans.product_id IS '所属产品';

COMMENT ON COLUMN rate_plans.plan_code IS '产品内唯一的计划编码';

COMMENT ON COLUMN rate_plans.plan_name IS '计划展示名称';

COMMENT ON COLUMN rate_plans.rate_type IS '费率计算类型';

COMMENT ON COLUMN rate_plans.currency IS '保费币种';

COMMENT ON COLUMN rate_plans.required_params IS '必填试算参数定义';

COMMENT ON COLUMN rate_plans.optional_params IS '可选试算参数定义';

COMMENT ON COLUMN rate_plans.status IS '计划状态';

COMMENT ON COLUMN rate_plans.created_at IS '创建时间';

COMMENT ON COLUMN rate_plans.updated_at IS '最后更新时间';

COMMENT ON TABLE rate_table_items IS '费率表中的结构化费率明细';

COMMENT ON COLUMN rate_table_items.id IS '费率明细主键';

COMMENT ON COLUMN rate_table_items.rate_file_id IS '来源费率文件';

COMMENT ON COLUMN rate_table_items.product_id IS '所属产品';

COMMENT ON COLUMN rate_table_items.plan_code IS '费率计划编码';

COMMENT ON COLUMN rate_table_items.rate_type IS '费率计算类型';

COMMENT ON COLUMN rate_table_items.age_min IS '适用最小年龄';

COMMENT ON COLUMN rate_table_items.age_max IS '适用最大年龄';

COMMENT ON COLUMN rate_table_items.gender IS '适用性别';

COMMENT ON COLUMN rate_table_items.occupation_class IS '适用职业类别';

COMMENT ON COLUMN rate_table_items.social_security IS '社保条件';

COMMENT ON COLUMN rate_table_items.payment_period IS '缴费期限';

COMMENT ON COLUMN rate_table_items.coverage_period IS '保障期限';

COMMENT ON COLUMN rate_table_items.coverage_amount IS '保险金额';

COMMENT ON COLUMN rate_table_items.deductible IS '免赔额';

COMMENT ON COLUMN rate_table_items.dimensions IS '其他费率维度';

COMMENT ON COLUMN rate_table_items.rate_value IS '费率值';

COMMENT ON COLUMN rate_table_items.premium IS '固定保费值';

COMMENT ON COLUMN rate_table_items.source_page IS '来源页码';

COMMENT ON COLUMN rate_table_items.source_table IS '来源表格名称';

COMMENT ON COLUMN rate_table_items.status IS '费率明细状态';

COMMENT ON COLUMN rate_table_items.created_at IS '创建时间';

COMMENT ON TABLE product_pricing_schemas IS '产品动态保费试算表单定义';

COMMENT ON COLUMN product_pricing_schemas.id IS '试算模板主键';

COMMENT ON COLUMN product_pricing_schemas.product_id IS '所属产品';

COMMENT ON COLUMN product_pricing_schemas.scenario IS '试算业务场景';

COMMENT ON COLUMN product_pricing_schemas.schema_version IS '模板版本';

COMMENT ON COLUMN product_pricing_schemas.schema_json IS '前端动态表单 JSON Schema';

COMMENT ON COLUMN product_pricing_schemas.schema_hash IS '模板内容哈希';

COMMENT ON COLUMN product_pricing_schemas.status IS '模板状态';

COMMENT ON COLUMN product_pricing_schemas.created_at IS '创建时间';

COMMENT ON COLUMN product_pricing_schemas.activated_at IS '启用时间';

COMMENT ON TABLE insurer_api_adapters IS '保险公司保费试算接口适配器配置';

COMMENT ON COLUMN insurer_api_adapters.id IS '适配器主键';

COMMENT ON COLUMN insurer_api_adapters.insurer_code IS '保险公司适配器编码';

COMMENT ON COLUMN insurer_api_adapters.adapter_type IS '适配器类型：mock 或 HTTP';

COMMENT ON COLUMN insurer_api_adapters.adapter_name IS '适配器名称';

COMMENT ON COLUMN insurer_api_adapters.base_url IS '保险公司接口基础地址';

COMMENT ON COLUMN insurer_api_adapters.auth_type IS '接口认证方式';

COMMENT ON COLUMN insurer_api_adapters.config IS '适配器非敏感配置';

COMMENT ON COLUMN insurer_api_adapters.status IS '适配器状态';

COMMENT ON COLUMN insurer_api_adapters.created_at IS '创建时间';

COMMENT ON COLUMN insurer_api_adapters.updated_at IS '最后更新时间';

COMMENT ON TABLE product_pricing_bindings IS '产品、试算模板与保险公司适配器的绑定';

COMMENT ON COLUMN product_pricing_bindings.id IS '绑定主键';

COMMENT ON COLUMN product_pricing_bindings.product_id IS '所属产品';

COMMENT ON COLUMN product_pricing_bindings.pricing_schema_id IS '试算模板主键';

COMMENT ON COLUMN product_pricing_bindings.adapter_id IS '适配器主键';

COMMENT ON COLUMN product_pricing_bindings.external_product_code IS '保险公司外部产品编码';

COMMENT ON COLUMN product_pricing_bindings.api_code IS '保险公司接口编码';

COMMENT ON COLUMN product_pricing_bindings.field_mapping IS '内部字段到外部字段的映射';

COMMENT ON COLUMN product_pricing_bindings.response_mapping IS '外部响应到统一响应的映射';

COMMENT ON COLUMN product_pricing_bindings.mock_config IS '教学 Mock 试算配置';

COMMENT ON COLUMN product_pricing_bindings.status IS '绑定状态';

COMMENT ON COLUMN product_pricing_bindings.created_at IS '创建时间';

COMMENT ON COLUMN product_pricing_bindings.updated_at IS '最后更新时间';

COMMENT ON TABLE premium_quotes IS '单产品保费试算结果';

COMMENT ON COLUMN premium_quotes.id IS '试算结果主键';

COMMENT ON COLUMN premium_quotes.user_id IS '发起试算的用户';

COMMENT ON COLUMN premium_quotes.product_id IS '试算产品';

COMMENT ON COLUMN premium_quotes.request_params IS '原始试算请求参数';

COMMENT ON COLUMN premium_quotes.result IS '统一试算响应';

COMMENT ON COLUMN premium_quotes.total_premium IS '试算年缴保费';

COMMENT ON COLUMN premium_quotes.pricing_mode IS '试算实现方式';

COMMENT ON COLUMN premium_quotes.expires_at IS '试算结果失效时间';

COMMENT ON COLUMN premium_quotes.created_at IS '创建时间';

COMMENT ON COLUMN premium_quotes.pricing_schema_id IS '使用的试算模板';

COMMENT ON COLUMN premium_quotes.schema_version IS '试算模板版本';

COMMENT ON COLUMN premium_quotes.adapter_id IS '使用的保险公司适配器';

COMMENT ON COLUMN premium_quotes.answers IS '用户填写的动态表单答案';

COMMENT ON COLUMN premium_quotes.external_request IS '发送给适配器的请求快照';

COMMENT ON COLUMN premium_quotes.external_response IS '适配器原始响应快照';

COMMENT ON TABLE orders IS '单产品投保流程末端创建的商城订单';

COMMENT ON COLUMN orders.id IS '订单主键';

COMMENT ON COLUMN orders.user_id IS '下单用户';

COMMENT ON COLUMN orders.thread_id IS '下单时关联的客服会话，可为空';

COMMENT ON COLUMN orders.order_number IS '商城订单号';

COMMENT ON COLUMN orders.confirmation_id IS '前端最终确认标识';

COMMENT ON COLUMN orders.idempotency_key IS '防止重复创建订单的幂等键';

COMMENT ON COLUMN orders.idempotency_fingerprint IS '幂等请求内容指纹';

COMMENT ON COLUMN orders.items IS '订单产品和投保信息快照';

COMMENT ON COLUMN orders.quote_ids IS '订单引用的试算结果';

COMMENT ON COLUMN orders.total_premium IS '订单总保费';

COMMENT ON COLUMN orders.recommendation_snapshot IS '下单时的推荐方案快照';

COMMENT ON COLUMN orders.status IS '订单状态';

COMMENT ON COLUMN orders.created_at IS '创建时间';

COMMENT ON COLUMN orders.updated_at IS '最后更新时间';

COMMENT ON TABLE insurance_plans IS '用户保存的保险产品组合方案';

COMMENT ON COLUMN insurance_plans.id IS '方案主键';

COMMENT ON COLUMN insurance_plans.user_id IS '方案所属用户';

COMMENT ON COLUMN insurance_plans.plan_name IS '方案名称';

COMMENT ON COLUMN insurance_plans.summary IS '方案整体说明';

COMMENT ON COLUMN insurance_plans.insured_profile IS '推荐时使用的被保险人画像';

COMMENT ON COLUMN insurance_plans.status IS '方案投保状态';

COMMENT ON COLUMN insurance_plans.annual_premium_budget IS '组合年缴预算参考';

COMMENT ON COLUMN insurance_plans.created_at IS '创建时间';

COMMENT ON COLUMN insurance_plans.updated_at IS '最后更新时间';

COMMENT ON TABLE insurance_plan_items IS '保险组合方案中的产品项';

COMMENT ON COLUMN insurance_plan_items.id IS '方案项主键';

COMMENT ON COLUMN insurance_plan_items.plan_id IS '所属保险方案';

COMMENT ON COLUMN insurance_plan_items.product_id IS '推荐产品';

COMMENT ON COLUMN insurance_plan_items.priority IS '方案内展示顺序';

COMMENT ON COLUMN insurance_plan_items.recommendation_reason IS '推荐该产品的理由';

COMMENT ON COLUMN insurance_plan_items.annual_premium_budget IS '产品年缴预算参考';

COMMENT ON COLUMN insurance_plan_items.status IS '方案项投保状态';

COMMENT ON COLUMN insurance_plan_items.created_at IS '创建时间';

COMMENT ON COLUMN insurance_plan_items.updated_at IS '最后更新时间';

COMMENT ON TABLE policies IS '用户已承保的教学保单';

COMMENT ON COLUMN policies.id IS '保单主键';

COMMENT ON COLUMN policies.user_id IS '保单所属用户';

COMMENT ON COLUMN policies.product_id IS '承保产品';

COMMENT ON COLUMN policies.policy_number IS '保险公司保单号';

COMMENT ON COLUMN policies.status IS '保单状态';

COMMENT ON COLUMN policies.effective_at IS '保单生效时间';

COMMENT ON COLUMN policies.expires_at IS '保单到期时间';

COMMENT ON COLUMN policies.created_at IS '创建时间';

COMMENT ON COLUMN policies.updated_at IS '最后更新时间';

COMMENT ON TABLE claims IS '用户理赔案件及查询进度';

COMMENT ON COLUMN claims.id IS '理赔案件主键';

COMMENT ON COLUMN claims.user_id IS '案件所属用户';

COMMENT ON COLUMN claims.policy_id IS '关联保单';

COMMENT ON COLUMN claims.product_id IS '关联保险产品';

COMMENT ON COLUMN claims.claim_number IS '保险公司理赔案件号';

COMMENT ON COLUMN claims.claim_type IS '理赔险种类型';

COMMENT ON COLUMN claims.amount IS '案件已申请或已赔付金额，可为空';

COMMENT ON COLUMN claims.description IS '案件说明';

COMMENT ON COLUMN claims.status IS '理赔处理状态';

COMMENT ON COLUMN claims.submitted_at IS '理赔申请时间';

COMMENT ON COLUMN claims.updated_at IS '进度最后更新时间';

ALTER TABLE policies
    ADD COLUMN IF NOT EXISTS application_no VARCHAR(60),
    ADD COLUMN IF NOT EXISTS holder_name VARCHAR(80),
    ADD COLUMN IF NOT EXISTS insured_name VARCHAR(80),
    ADD COLUMN IF NOT EXISTS insured_id_no_masked VARCHAR(40),
    ADD COLUMN IF NOT EXISTS insured_phone VARCHAR(40),
    ADD COLUMN IF NOT EXISTS coverage_amount NUMERIC(14, 2),
    ADD COLUMN IF NOT EXISTS premium_amount NUMERIC(14, 2),
    ADD COLUMN IF NOT EXISTS payment_frequency VARCHAR(30),
    ADD COLUMN IF NOT EXISTS beneficiary JSONB,
    ADD COLUMN IF NOT EXISTS policy_snapshot JSONB,
    ADD COLUMN IF NOT EXISTS coverage_snapshot JSONB,
    ADD COLUMN IF NOT EXISTS paid_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS issued_at TIMESTAMP WITH TIME ZONE;

CREATE UNIQUE INDEX IF NOT EXISTS uk_policies_application_no
    ON policies(application_no)
    WHERE application_no IS NOT NULL;

COMMENT ON COLUMN policies.application_no IS '投保单号，教学演示中用于串联投保流程';

COMMENT ON COLUMN policies.holder_name IS '投保人姓名';

COMMENT ON COLUMN policies.insured_name IS '被保人姓名';

COMMENT ON COLUMN policies.insured_id_no_masked IS '被保人证件号脱敏展示';

COMMENT ON COLUMN policies.insured_phone IS '被保人联系电话';

COMMENT ON COLUMN policies.coverage_amount IS '本保单教学演示保额';

COMMENT ON COLUMN policies.premium_amount IS '本保单教学演示保费';

COMMENT ON COLUMN policies.payment_frequency IS '缴费频率，例如 annual';

COMMENT ON COLUMN policies.beneficiary IS '受益人信息快照';

COMMENT ON COLUMN policies.policy_snapshot IS '投保当时产品、方案、推荐理由等信息快照';

COMMENT ON COLUMN policies.coverage_snapshot IS '理赔演示使用的保障责任摘要快照';

COMMENT ON COLUMN policies.paid_at IS '支付完成时间';

COMMENT ON COLUMN policies.issued_at IS '承保出单时间';
