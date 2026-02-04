import os
from typing import Any

import requests
import streamlit as st

DEFAULT_API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")
DEFAULT_API_PREFIX = os.getenv("API_PREFIX", "/api/v1")

ASSESSMENT_TYPES = ["screening", "due_diligence", "quarterly", "exit_prep"]
ASSESSMENT_STATUSES = ["draft", "in_progress", "submitted", "approved", "superseded"]
DIMENSIONS = [
    "data_infrastructure",
    "ai_governance",
    "technology_stack",
    "talent_skills",
    "leadership_vision",
    "use_case_portfolio",
    "culture_change",
]


def _join_url(base: str, path: str) -> str:
    return base.rstrip("/") + "/" + path.lstrip("/")


def _api_url(base: str, prefix: str, path: str, include_prefix: bool = True) -> str:
    if include_prefix:
        return _join_url(base, _join_url(prefix, path))
    return _join_url(base, path)


def _request(method: str, url: str, **kwargs: Any) -> requests.Response:
    timeout = kwargs.pop("timeout", 10)
    return requests.request(method, url, timeout=timeout, **kwargs)


def _request_json(method: str, url: str, **kwargs: Any) -> Any:
    resp = _request(method, url, **kwargs)
    if not resp.ok:
        raise requests.HTTPError(resp.text, response=resp)
    if resp.status_code == 204 or not resp.text.strip():
        return None
    return resp.json()


def _show_http_error(exc: requests.HTTPError) -> None:
    resp = exc.response
    if resp is None:
        st.error(f"Request failed: {exc}")
        return
    st.error(f"Request failed: {resp.status_code}")
    if resp.text:
        try:
            st.json(resp.json())
        except ValueError:
            st.code(resp.text)


def _show_response(resp: requests.Response) -> None:
    st.write(f"Status: {resp.status_code}")
    if resp.text:
        try:
            st.json(resp.json())
        except ValueError:
            st.code(resp.text)
    else:
        st.info("No content")


st.set_page_config(page_title="PE OrgAIR Platform", layout="wide")

st.title("PE OrgAIR Platform")

with st.sidebar:
    st.header("API Settings")
    api_base = st.text_input("API Base URL", value=DEFAULT_API_BASE)
    api_prefix = st.text_input("API Prefix", value=DEFAULT_API_PREFIX)
    timeout = st.number_input("Timeout (seconds)", min_value=1, max_value=60, value=10)

st.subheader("Health")
col1, col2 = st.columns(2)

with col1:
    if st.button("Check /health"):
        try:
            url = _api_url(api_base, api_prefix, "/health", include_prefix=False)
            data = _request_json("GET", url, timeout=timeout)
            st.success("OK")
            st.json(data)
        except requests.HTTPError as exc:
            _show_http_error(exc)
        except Exception as exc:
            st.error(f"Health check failed: {exc}")

with col2:
    if st.button("Check /health/detailed"):
        try:
            url = _api_url(api_base, api_prefix, "/health/detailed", include_prefix=False)
            data = _request_json("GET", url, timeout=timeout)
            st.success("OK")
            st.json(data)
        except requests.HTTPError as exc:
            _show_http_error(exc)
        except Exception as exc:
            st.error(f"Detailed health check failed: {exc}")

st.divider()

st.subheader("Companies")
company_tabs = st.tabs(["List / Get", "Create", "Update", "Delete"])

with company_tabs[0]:
    company_cols = st.columns(3)
    with company_cols[0]:
        company_page = st.number_input("Page", min_value=1, value=1, key="companies_page")
    with company_cols[1]:
        company_page_size = st.number_input(
            "Page Size", min_value=1, max_value=100, value=20, key="companies_page_size"
        )
    with company_cols[2]:
        company_id = st.text_input("Company ID (optional)", value="", key="companies_id")

    if st.button("Fetch Companies"):
        try:
            if company_id.strip():
                url = _api_url(api_base, api_prefix, f"/companies/{company_id.strip()}")
                data = _request_json("GET", url, timeout=timeout)
                st.json(data)
            else:
                url = _api_url(api_base, api_prefix, "/companies")
                data = _request_json(
                    "GET",
                    url,
                    params={"page": int(company_page), "page_size": int(company_page_size)},
                    timeout=timeout,
                )
                st.write(f"Total: {data.get('total', 'n/a')}")
                st.dataframe(data.get("items", []), use_container_width=True)
        except requests.HTTPError as exc:
            _show_http_error(exc)
        except Exception as exc:
            st.error(f"Companies request failed: {exc}")

with company_tabs[1]:
    with st.form("create_company"):
        name = st.text_input("Name")
        ticker = st.text_input("Ticker (optional, uppercase)")
        industry_id = st.text_input("Industry ID (optional)")
        position_factor = st.number_input(
            "Position Factor", min_value=-1.0, max_value=1.0, value=0.0, step=0.01
        )
        submitted = st.form_submit_button("Create Company")

    if submitted:
        if not name.strip():
            st.error("Name is required.")
        else:
            payload = {"name": name.strip(), "position_factor": float(position_factor)}
            if ticker.strip():
                payload["ticker"] = ticker.strip()
            if industry_id.strip():
                payload["industry_id"] = industry_id.strip()
            try:
                url = _api_url(api_base, api_prefix, "/companies")
                data = _request_json("POST", url, json=payload, timeout=timeout)
                st.success("Company created")
                st.json(data)
            except requests.HTTPError as exc:
                _show_http_error(exc)
            except Exception as exc:
                st.error(f"Create company failed: {exc}")

with company_tabs[2]:
    with st.form("update_company"):
        update_company_id = st.text_input("Company ID")
        update_name = st.text_input("Name (optional)")
        update_ticker = st.text_input("Ticker (optional, uppercase)")
        update_industry_id = st.text_input("Industry ID (optional)")
        include_position = st.checkbox("Include position_factor", value=False)
        update_position_factor = st.number_input(
            "Position Factor", min_value=-1.0, max_value=1.0, value=0.0, step=0.01
        )
        submitted_update = st.form_submit_button("Update Company")

    if submitted_update:
        if not update_company_id.strip():
            st.error("Company ID is required.")
        else:
            payload = {}
            if update_name.strip():
                payload["name"] = update_name.strip()
            if update_ticker.strip():
                payload["ticker"] = update_ticker.strip()
            if update_industry_id.strip():
                payload["industry_id"] = update_industry_id.strip()
            if include_position:
                payload["position_factor"] = float(update_position_factor)
            if not payload:
                st.error("Provide at least one field to update.")
            else:
                try:
                    url = _api_url(
                        api_base, api_prefix, f"/companies/{update_company_id.strip()}"
                    )
                    data = _request_json("PUT", url, json=payload, timeout=timeout)
                    st.success("Company updated")
                    st.json(data)
                except requests.HTTPError as exc:
                    _show_http_error(exc)
                except Exception as exc:
                    st.error(f"Update company failed: {exc}")

with company_tabs[3]:
    with st.form("delete_company"):
        delete_company_id = st.text_input("Company ID", key="delete_company_id")
        submitted_delete = st.form_submit_button("Delete Company")

    if submitted_delete:
        if not delete_company_id.strip():
            st.error("Company ID is required.")
        else:
            try:
                url = _api_url(api_base, api_prefix, f"/companies/{delete_company_id.strip()}")
                resp = _request("DELETE", url, timeout=timeout)
                if not resp.ok:
                    raise requests.HTTPError(resp.text, response=resp)
                st.success("Company deleted")
                _show_response(resp)
            except requests.HTTPError as exc:
                _show_http_error(exc)
            except Exception as exc:
                st.error(f"Delete company failed: {exc}")

st.divider()

st.subheader("Assessments")
assessment_tabs = st.tabs(["List / Get", "Create", "Update Status", "Scores"])

with assessment_tabs[0]:
    assessment_cols = st.columns(4)
    with assessment_cols[0]:
        assessment_page = st.number_input("Page", min_value=1, value=1, key="assessments_page")
    with assessment_cols[1]:
        assessment_page_size = st.number_input(
            "Page Size", min_value=1, max_value=100, value=20, key="assessments_page_size"
        )
    with assessment_cols[2]:
        assessment_id = st.text_input("Assessment ID (optional)", value="")
    with assessment_cols[3]:
        filter_company_id = st.text_input("Company ID filter (optional)", value="")

    if st.button("Fetch Assessments"):
        try:
            if assessment_id.strip():
                url = _api_url(api_base, api_prefix, f"/assessments/{assessment_id.strip()}")
                data = _request_json("GET", url, timeout=timeout)
                st.json(data)
            else:
                url = _api_url(api_base, api_prefix, "/assessments")
                params = {"page": int(assessment_page), "page_size": int(assessment_page_size)}
                if filter_company_id.strip():
                    params["company_id"] = filter_company_id.strip()
                data = _request_json("GET", url, params=params, timeout=timeout)
                st.write(f"Total: {data.get('total', 'n/a')}")
                st.dataframe(data.get("items", []), use_container_width=True)
        except requests.HTTPError as exc:
            _show_http_error(exc)
        except Exception as exc:
            st.error(f"Assessments request failed: {exc}")

with assessment_tabs[1]:
    with st.form("create_assessment"):
        create_company_id = st.text_input("Company ID")
        assessment_type = st.selectbox("Assessment Type", ASSESSMENT_TYPES)
        assessment_date = st.date_input("Assessment Date")
        primary_assessor = st.text_input("Primary Assessor (optional)")
        secondary_assessor = st.text_input("Secondary Assessor (optional)")

        include_vr = st.checkbox("Include VR Score", value=False)
        vr_score = st.number_input("VR Score", min_value=0.0, max_value=100.0, value=50.0)

        include_confidence = st.checkbox("Include Confidence Bounds", value=False)
        confidence_lower = st.number_input(
            "Confidence Lower", min_value=0.0, max_value=100.0, value=50.0
        )
        confidence_upper = st.number_input(
            "Confidence Upper", min_value=0.0, max_value=100.0, value=60.0
        )

        submitted_assessment = st.form_submit_button("Create Assessment")

    if submitted_assessment:
        if not create_company_id.strip():
            st.error("Company ID is required.")
        else:
            payload = {
                "company_id": create_company_id.strip(),
                "assessment_type": assessment_type,
                "assessment_date": assessment_date.isoformat(),
            }
            if primary_assessor.strip():
                payload["primary_assessor"] = primary_assessor.strip()
            if secondary_assessor.strip():
                payload["secondary_assessor"] = secondary_assessor.strip()
            if include_vr:
                payload["vr_score"] = float(vr_score)
            if include_confidence:
                payload["confidence_lower"] = float(confidence_lower)
                payload["confidence_upper"] = float(confidence_upper)
            try:
                url = _api_url(api_base, api_prefix, "/assessments")
                data = _request_json("POST", url, json=payload, timeout=timeout)
                st.success("Assessment created")
                st.json(data)
            except requests.HTTPError as exc:
                _show_http_error(exc)
            except Exception as exc:
                st.error(f"Create assessment failed: {exc}")

with assessment_tabs[2]:
    with st.form("update_assessment_status"):
        status_assessment_id = st.text_input("Assessment ID")
        new_status = st.selectbox("New Status", ASSESSMENT_STATUSES)
        submitted_status = st.form_submit_button("Update Status")

    if submitted_status:
        if not status_assessment_id.strip():
            st.error("Assessment ID is required.")
        else:
            payload = {"status": new_status}
            try:
                url = _api_url(
                    api_base,
                    api_prefix,
                    f"/assessments/{status_assessment_id.strip()}/status",
                )
                data = _request_json("PATCH", url, json=payload, timeout=timeout)
                st.success("Status updated")
                st.json(data)
            except requests.HTTPError as exc:
                _show_http_error(exc)
            except Exception as exc:
                st.error(f"Update status failed: {exc}")

with assessment_tabs[3]:
    score_tabs = st.tabs(["List Scores", "Upsert Score"])

    with score_tabs[0]:
        score_cols = st.columns(3)
        with score_cols[0]:
            scores_assessment_id = st.text_input("Assessment ID", key="scores_assessment_id")
        with score_cols[1]:
            scores_page = st.number_input("Page", min_value=1, value=1, key="scores_page")
        with score_cols[2]:
            scores_page_size = st.number_input(
                "Page Size", min_value=1, max_value=100, value=20, key="scores_page_size"
            )

        if st.button("Fetch Scores"):
            if not scores_assessment_id.strip():
                st.error("Assessment ID is required.")
            else:
                try:
                    url = _api_url(
                        api_base,
                        api_prefix,
                        f"/assessments/{scores_assessment_id.strip()}/scores",
                    )
                    data = _request_json(
                        "GET",
                        url,
                        params={"page": int(scores_page), "page_size": int(scores_page_size)},
                        timeout=timeout,
                    )
                    st.write(f"Total: {data.get('total', 'n/a')}")
                    st.dataframe(data.get("items", []), use_container_width=True)
                except requests.HTTPError as exc:
                    _show_http_error(exc)
                except Exception as exc:
                    st.error(f"Fetch scores failed: {exc}")

    with score_tabs[1]:
        with st.form("upsert_score"):
            upsert_assessment_id = st.text_input("Assessment ID", key="upsert_score_id")
            dimension = st.selectbox("Dimension", DIMENSIONS)
            score = st.number_input("Score", min_value=0.0, max_value=100.0, value=50.0)
            include_weight = st.checkbox("Include Weight", value=False)
            weight = st.number_input("Weight", min_value=0.0, max_value=1.0, value=0.2)
            confidence = st.slider("Confidence", min_value=0.0, max_value=1.0, value=0.8)
            evidence_count = st.number_input("Evidence Count", min_value=0, value=0)
            submitted_score = st.form_submit_button("Upsert Score")

        if submitted_score:
            if not upsert_assessment_id.strip():
                st.error("Assessment ID is required.")
            else:
                payload = {
                    "assessment_id": upsert_assessment_id.strip(),
                    "dimension": dimension,
                    "score": float(score),
                    "confidence": float(confidence),
                    "evidence_count": int(evidence_count),
                }
                if include_weight:
                    payload["weight"] = float(weight)
                try:
                    url = _api_url(
                        api_base,
                        api_prefix,
                        f"/assessments/{upsert_assessment_id.strip()}/scores",
                    )
                    data = _request_json("POST", url, json=payload, timeout=timeout)
                    st.success("Score upserted")
                    st.json(data)
                except requests.HTTPError as exc:
                    _show_http_error(exc)
                except Exception as exc:
                    st.error(f"Upsert score failed: {exc}")
