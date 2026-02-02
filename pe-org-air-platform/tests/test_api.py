from datetime import date, datetime


def test_health_ok(client, monkeypatch):
    # Ensure dependency checks are deterministic
    # (avoid hitting real services)
    monkeypatch.setattr("app.routers.health.ping_redis", lambda: (True, "ok"))
    monkeypatch.setattr("app.routers.health.ping_snowflake", lambda: (True, "ok"))
    monkeypatch.setattr("app.routers.health.ping_s3", lambda: (True, "ok"))

    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_health_returns_503_when_dep_down(client, monkeypatch):
    monkeypatch.setattr("app.routers.health.ping_redis", lambda: (False, "down"))
    monkeypatch.setattr("app.routers.health.ping_snowflake", lambda: (True, "ok"))
    monkeypatch.setattr("app.routers.health.ping_s3", lambda: (True, "ok"))

    r = client.get("/health")
    assert r.status_code == 503
    assert r.json()["status"] == "degraded"


def test_health_detailed_degraded_when_deps_fail(client, monkeypatch):
    monkeypatch.setattr("app.routers.health.ping_redis", lambda: (False, "down"))
    monkeypatch.setattr("app.routers.health.ping_snowflake", lambda: (True, "ok"))
    monkeypatch.setattr("app.routers.health.ping_s3", lambda: (True, "ok"))

    r = client.get("/health/detailed")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "degraded"
    assert body["dependencies"]["redis"]["ok"] is False


def test_health_detailed_ok_when_all_good(client, monkeypatch):
    monkeypatch.setattr("app.routers.health.ping_redis", lambda: (True, "ok"))
    monkeypatch.setattr("app.routers.health.ping_snowflake", lambda: (True, "ok"))
    monkeypatch.setattr("app.routers.health.ping_s3", lambda: (True, "ok"))

    r = client.get("/health/detailed")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["dependencies"]["redis"]["ok"] is True


def test_list_companies_returns_page_shape(client, fake_sf):
    # companies router does COUNT then SELECT
    fake_sf._one = (2,)
    fake_sf._all = [
        ("id1", "Test A", "TCA", None, 0.25, False, datetime.now(), datetime.now()),
        ("id2", "Test B", "TCB", None, 0.25, False, datetime.now(), datetime.now()),
    ]

    r = client.get("/api/v1/companies?page=1&page_size=20")
    assert r.status_code == 200
    body = r.json()
    assert "items" in body
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert body["total"] == 2
    assert len(body["items"]) == 2


def test_list_companies_empty(client, fake_sf):
    fake_sf._one = (0,)
    fake_sf._all = []

    r = client.get("/api/v1/companies?page=1&page_size=20")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 0
    assert body["total_pages"] == 0
    assert body["items"] == []


def test_create_company_invalid_industry(client, fake_sf):
    payload = {
        "name": "Test Co",
        "ticker": "TCO",
        "industry_id": "industry-1",
        "position_factor": 0.25,
    }
    fake_sf._one = None

    r = client.post("/api/v1/companies", json=payload)
    assert r.status_code == 400
    assert r.json()["detail"] == "Invalid industry_id"


def test_create_company_success(client, fake_sf):
    payload = {
        "name": "Test Co",
        "ticker": "TCO",
        "industry_id": "industry-1",
        "position_factor": 0.25,
    }
    row = (
        "company-1",
        "Test Co",
        "TCO",
        "industry-1",
        0.25,
        False,
        datetime.now(),
        datetime.now(),
    )
    fake_sf._one_queue = [(1,), row]

    r = client.post("/api/v1/companies", json=payload)
    assert r.status_code == 201
    body = r.json()
    assert body["name"] == "Test Co"
    assert body["ticker"] == "TCO"


def test_get_company_with_cached_value_returns_ok(client, fake_sf):
    from app.services import redis_cache

    cached = {
        "id": "company-1",
        "name": "Cached Co",
        "ticker": "CCO",
        "industry_id": None,
        "position_factor": 0.5,
        "is_deleted": False,
        "created_at": datetime.now().isoformat(),
        "updated_at": None,
    }
    redis_cache.cache_set_json("company:company-1", cached, 60)

    row = (
        "company-1",
        "Cached Co",
        "CCO",
        None,
        0.5,
        False,
        datetime.now(),
        None,
    )
    fake_sf._one = row

    r = client.get("/api/v1/companies/company-1")
    assert r.status_code == 200
    assert r.json()["name"] == "Cached Co"


def test_get_company_cache_miss_sets_cache(client, fake_sf, monkeypatch):
    from app.routers import companies

    seen = {}

    def _cache_set_json(key, payload, ttl):
        seen["key"] = key
        seen["payload"] = payload
        seen["ttl"] = ttl

    monkeypatch.setattr(companies, "cache_set_json", _cache_set_json)

    row = (
        "company-2",
        "Fresh Co",
        "FCO",
        None,
        0.2,
        False,
        datetime.now(),
        None,
    )
    fake_sf._one = row

    r = client.get("/api/v1/companies/company-2")
    assert r.status_code == 200
    assert seen["key"] == "company:company-2"
    assert seen["payload"]["name"] == "Fresh Co"


def test_get_company_not_found(client, fake_sf):
    fake_sf._one = None
    r = client.get("/api/v1/companies/missing")
    assert r.status_code == 404


def test_update_company_no_fields(client, fake_sf):
    row = (
        "company-1",
        "Test Co",
        "TCO",
        None,
        0.25,
        False,
        datetime.now(),
        datetime.now(),
    )
    fake_sf._one_queue = [(1,), row]

    r = client.put("/api/v1/companies/company-1", json={})
    assert r.status_code == 200
    assert r.json()["id"] == "company-1"


def test_update_company_with_fields(client, fake_sf):
    row = (
        "company-1",
        "Updated Co",
        "UCO",
        None,
        0.3,
        False,
        datetime.now(),
        datetime.now(),
    )
    fake_sf._one_queue = [(1,), row]

    r = client.put(
        "/api/v1/companies/company-1",
        json={"name": "Updated Co", "ticker": "UCO", "position_factor": 0.3},
    )
    assert r.status_code == 200
    assert r.json()["name"] == "Updated Co"


def test_update_company_not_found(client, fake_sf):
    fake_sf._one = None
    r = client.put("/api/v1/companies/missing", json={"name": "X"})
    assert r.status_code == 404


def test_delete_company_not_found(client, fake_sf):
    fake_sf.rowcount = 0
    r = client.delete("/api/v1/companies/missing")
    assert r.status_code == 404


def test_delete_company_success(client, fake_sf):
    fake_sf.rowcount = 1
    r = client.delete("/api/v1/companies/company-1")
    assert r.status_code == 204


def test_create_assessment_happy_path(client, fake_sf):
    # assessments create does:
    # 1) SELECT company exists
    # 2) INSERT assessment
    # 3) SELECT newly created assessment
    fake_sf._one_queue = [(1,)]

    payload = {
        "company_id": "company-123",
        "assessment_type": "screening",
        "assessment_date": str(date.today()),
        "primary_assessor": "Raghav",
        "secondary_assessor": "Ayush",
    }

    fake_sf._one_queue.append(
        (
            "assess-123",
            "company-123",
            "screening",
            str(date.today()),
            "draft",
            "Raghav",
            "Ayush",
            None,
            None,
            None,
            datetime.now(),
        )
    )

    r = client.post("/api/v1/assessments", json=payload)
    assert r.status_code in (200, 201)
    body = r.json()
    assert body["company_id"] == "company-123"
    assert body["assessment_type"] == "screening"


def test_create_assessment_invalid_company(client, fake_sf):
    fake_sf._one = None
    payload = {
        "company_id": "company-404",
        "assessment_type": "screening",
        "assessment_date": str(date.today()),
        "primary_assessor": "Raghav",
        "secondary_assessor": "Ayush",
    }

    r = client.post("/api/v1/assessments", json=payload)
    assert r.status_code == 400


def test_get_dimension_scores_empty(client, fake_sf):
    fake_sf._one = (1,)
    fake_sf._all = []

    r = client.get("/api/v1/assessments/assess-1/dimension-scores")
    assert r.status_code == 200
    assert r.json() == []


def test_get_dimension_scores_not_found(client, fake_sf):
    fake_sf._one = None
    r = client.get("/api/v1/assessments/missing/dimension-scores")
    assert r.status_code == 404


def test_get_assessment_cache_hit(client, fake_sf):
    from app.services import redis_cache

    cached = {
        "id": "assess-1",
        "company_id": "company-1",
        "assessment_type": "screening",
        "assessment_date": str(date.today()),
        "status": "draft",
        "primary_assessor": "A",
        "secondary_assessor": "B",
        "vr_score": None,
        "confidence_lower": None,
        "confidence_upper": None,
        "created_at": datetime.now().isoformat(),
    }
    redis_cache.cache_set_json("assessment:assess-1", cached, 60)

    r = client.get("/api/v1/assessments/assess-1")
    assert r.status_code == 200
    assert r.json()["id"] == "assess-1"


def test_get_assessment_cache_miss_sets_cache(client, fake_sf, monkeypatch):
    from app.routers import assessments

    seen = {}

    def _cache_set_json(key, payload, ttl):
        seen["key"] = key
        seen["payload"] = payload
        seen["ttl"] = ttl

    monkeypatch.setattr(assessments, "cache_set_json", _cache_set_json)

    row = (
        "assess-2",
        "company-2",
        "screening",
        str(date.today()),
        "draft",
        "A",
        "B",
        None,
        None,
        None,
        datetime.now(),
    )
    fake_sf._one = row

    r = client.get("/api/v1/assessments/assess-2")
    assert r.status_code == 200
    assert seen["key"] == "assessment:assess-2"
    assert seen["payload"]["company_id"] == "company-2"


def test_get_assessment_not_found(client, fake_sf):
    fake_sf._one = None
    r = client.get("/api/v1/assessments/missing")
    assert r.status_code == 404


def test_list_assessments_with_filter(client, fake_sf):
    row = (
        "assess-1",
        "company-1",
        "screening",
        str(date.today()),
        "draft",
        "A",
        "B",
        None,
        None,
        None,
        datetime.now(),
    )
    fake_sf._one = (1,)
    fake_sf._all = [row]

    r = client.get("/api/v1/assessments?company_id=company-1&page=1&page_size=20")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1


def test_list_assessments_no_filter(client, fake_sf):
    row = (
        "assess-1",
        "company-1",
        "screening",
        str(date.today()),
        "draft",
        "A",
        "B",
        None,
        None,
        None,
        datetime.now(),
    )
    fake_sf._one = (1,)
    fake_sf._all = [row]

    r = client.get("/api/v1/assessments?page=1&page_size=20")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1


def test_update_assessment_status(client, fake_sf):
    row = (
        "assess-1",
        "company-1",
        "screening",
        str(date.today()),
        "submitted",
        "A",
        "B",
        None,
        None,
        None,
        datetime.now(),
    )
    fake_sf._one_queue = [(1,), row]

    r = client.put("/api/v1/assessments/assess-1", json={"status": "submitted"})
    assert r.status_code == 200
    assert r.json()["status"] == "submitted"


def test_update_assessment_not_found(client, fake_sf):
    fake_sf._one = None
    r = client.put("/api/v1/assessments/missing", json={"status": "submitted"})
    assert r.status_code == 404


def test_dimension_scores_cache_hit(client, fake_sf):
    from app.services import redis_cache

    cached = [
        {
            "id": "dim-1",
            "assessment_id": "assess-1",
            "dimension": "ai_governance",
            "score": 80.0,
            "weight": 0.5,
            "confidence": 0.9,
            "evidence_count": 3,
            "created_at": datetime.now().isoformat(),
        }
    ]
    redis_cache.cache_set_json("assessment_dimensions:assess-1", cached, 60)

    r = client.get("/api/v1/assessments/assess-1/dimension-scores")
    assert r.status_code == 200
    assert r.json()[0]["id"] == "dim-1"


def test_dimension_scores_cache_miss_sets_cache(client, fake_sf, monkeypatch):
    from app.routers import assessments

    seen = {}

    def _cache_set_json(key, payload, ttl):
        seen["key"] = key
        seen["payload"] = payload
        seen["ttl"] = ttl

    monkeypatch.setattr(assessments, "cache_set_json", _cache_set_json)

    fake_sf._one = (1,)
    row = (
        "dim-2",
        "assess-2",
        "ai_governance",
        70.0,
        0.5,
        0.8,
        1,
        datetime.now(),
    )
    fake_sf._all = [row]

    r = client.get("/api/v1/assessments/assess-2/dimension-scores")
    assert r.status_code == 200
    assert seen["key"] == "assessment_dimensions:assess-2"
    assert len(seen["payload"]) == 1


def test_upsert_dimension_score_not_found(client, fake_sf):
    fake_sf._one = None
    payload = {
        "assessment_id": "assess-1",
        "dimension": "ai_governance",
        "score": 75,
        "weight": 0.6,
        "confidence": 0.9,
        "evidence_count": 2,
    }
    r = client.post("/api/v1/assessments/assess-1/dimension-scores", json=payload)
    assert r.status_code == 404


def test_upsert_dimension_score_success(client, fake_sf):
    row = (
        "dim-1",
        "assess-1",
        "ai_governance",
        75.0,
        0.6,
        0.9,
        2,
        datetime.now(),
    )
    fake_sf._one_queue = [(1,), row]
    payload = {
        "assessment_id": "assess-1",
        "dimension": "ai_governance",
        "score": 75,
        "weight": 0.6,
        "confidence": 0.9,
        "evidence_count": 2,
    }

    r = client.post("/api/v1/assessments/assess-1/dimension-scores", json=payload)
    assert r.status_code == 201
    assert r.json()["id"] == "dim-1"


def test_upsert_dimension_score_validation_error(client, fake_sf):
    fake_sf._one = (1,)
    payload = {
        "assessment_id": "assess-1",
        "dimension": "ai_governance",
        "score": 120,
        "weight": 0.6,
        "confidence": 0.9,
        "evidence_count": 2,
    }
    r = client.post("/api/v1/assessments/assess-1/dimension-scores", json=payload)
    assert r.status_code == 422
