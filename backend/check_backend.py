"""Offline checks: python check_backend.py (no real credentials or network)."""
import json
import importlib
import os
from unittest.mock import patch

import groq
import httpx
import pymupdf
from fastapi.testclient import TestClient

# Do not load a real .env during offline verification.
with patch("dotenv.load_dotenv"):
    import extraction
    import matching
    import main
from models import Education, Experience, ParsedResume, Project

RealGroq = groq.Groq
RealHttpxClient = httpx.Client
sample = ParsedResume(
    name="Alex Example", skills=["Python"],
    experience=[Experience(
        company="Fictional Co",
        title="Software Engineer",
        start_date="June 2024",
        end_date="Present",
        description="• Built REST APIs with FastAPI.\n• Investigated production issues with Kibana logs.",
    )],
    projects=[Project(
        name="Resume Matcher",
        technologies=["React", "FastAPI"],
        date="2026",
        description="Built semantic matching using embeddings.",
    )],
    education=[Education(institution="Fictional University", degree="B.S.", field_of_study="Computer Science", graduation_date="2022")],
).model_dump()


def completion(content, finish="stop", refusal=None):
    return {"id": "test", "object": "chat.completion", "created": 0, "model": "test",
            "choices": [{"index": 0, "finish_reason": finish,
                         "message": {"role": "assistant", "content": content, "refusal": refusal}}]}


def provider(body, status=200, failure=None):
    def handler(request):
        sent = json.loads(request.content)
        assert sent["model"] == "test-model"
        schema = sent["response_format"]["json_schema"]
        assert schema["strict"] is True
        for obj in [schema["schema"], *schema["schema"]["$defs"].values()]:
            assert obj["additionalProperties"] is False
            assert set(obj["required"]) == set(obj["properties"])
            assert all("default" not in field for field in obj["properties"].values())
        if failure:
            raise failure(request)
        return httpx.Response(status, json=body)

    def create(**kwargs):
        assert kwargs == {"timeout": 30.0, "max_retries": 0}
        return RealGroq(api_key="test-only", http_client=RealHttpxClient(
            transport=httpx.MockTransport(handler)), **kwargs)
    return patch.object(extraction.groq, "Groq", side_effect=create)


def match_groq_provider(body, status=200, failure=None):
    def handler(request):
        sent = json.loads(request.content)
        assert sent["model"] == "test-model"
        schema = sent["response_format"]["json_schema"]
        assert schema["strict"] is True
        assert schema["name"] == "job_requirements"
        if failure:
            raise failure(request)
        return httpx.Response(status, json=body)

    def create(**kwargs):
        assert kwargs == {"timeout": 30.0, "max_retries": 0}
        return RealGroq(api_key="test-only", http_client=RealHttpxClient(
            transport=httpx.MockTransport(handler)), **kwargs)
    return patch.object(matching.groq, "Groq", side_effect=create)


def gemini_native_embedding_provider(vectors_or_body, status=200, failure=None):
    expected_url = "https://generativelanguage.googleapis.com/v1beta/models/test-embed-model:batchEmbedContents"

    def handler(request):
        assert str(request.url) == expected_url
        assert request.headers["x-goog-api-key"] == "test-gemini-key"
        sent = json.loads(request.content)
        requests_list = sent["requests"]
        assert isinstance(requests_list, list) and len(requests_list) > 0
        texts = []
        seen_types = set()
        for req_item in requests_list:
            assert req_item["model"] == "models/test-embed-model"
            assert req_item["taskType"] in ("RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY")
            seen_types.add(req_item["taskType"])
            texts.append(req_item["content"]["parts"][0]["text"])
        assert seen_types == {"RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"}
        if failure:
            raise failure(request)
        body = vectors_or_body(texts) if callable(vectors_or_body) else vectors_or_body
        return httpx.Response(status, json=body)

    def create():
        return RealHttpxClient(transport=httpx.MockTransport(handler), timeout=30.0)
    return patch.object(matching, "_http_client", side_effect=create)


def embedding_provider(vectors_or_body, status=200, failure=None, expected_url="https://embed.example/v1/embeddings"):
    def handler(request):
        assert str(request.url) == expected_url
        assert request.headers["authorization"] == "Bearer test-gemini-key"
        sent = json.loads(request.content)
        assert sent["model"] == "test-embed-model"
        assert isinstance(sent["input"], list) and len(sent["input"]) > 0
        if failure:
            raise failure(request)
        if callable(vectors_or_body):
            body = vectors_or_body(sent["input"])
        else:
            body = vectors_or_body
        return httpx.Response(status, json=body)

    def create():
        return RealHttpxClient(transport=httpx.MockTransport(handler), timeout=30.0)
    return patch.object(matching, "_http_client", side_effect=create)


def run():
    with provider(completion(json.dumps(sample))):
        parsed = extraction.extract_resume("Fictional resume text")
        assert parsed.model_dump() == sample
    print("PASS: nested extraction, configurable model, strict schema, timeout and retry settings")

    bad_outputs = [
        completion("not JSON"), completion("{}"), completion(""), completion(None),
        completion(json.dumps(dict(sample, skills="wrong type"))),
        completion(json.dumps(dict(sample, extra="unexpected"))),
        completion(json.dumps(dict(sample, experience=[{"company": "Incomplete"}]))),
        completion(json.dumps(dict(sample, projects=[{"name": "Incomplete"}]))),
        completion("{}", finish="length"), completion(None, refusal="private refusal"),
        completion(None, finish="content_filter"), completion("{}", finish="tool_calls"),
        {"choices": []}, {},
    ]
    for response in bad_outputs:
        with provider(response):
            try:
                extraction.extract_resume("Fictional resume text")
            except extraction.ExtractionError as exc:
                assert exc.status_code in (422, 502)
                assert "private refusal" not in str(exc)
            else:
                raise AssertionError("Bad output was accepted")
    print("PASS: malformed, invalid, incomplete, empty, refused and truncated responses")

    for status, expected in [(400, 502), (401, 503), (403, 503), (429, 429), (500, 502)]:
        with provider({"error": {"message": "PRIVATE_PROVIDER_BODY"}}, status=status):
            try:
                extraction.extract_resume("Fictional resume text")
            except extraction.ExtractionError as exc:
                assert exc.status_code == expected and "PRIVATE_PROVIDER_BODY" not in str(exc)
            else:
                raise AssertionError("Provider error was accepted")
    for error_type, expected in [(httpx.ReadTimeout, 504), (httpx.ConnectError, 502)]:
        with provider(None, failure=lambda req: error_type("PRIVATE", request=req)):
            try:
                extraction.extract_resume("Fictional resume text")
            except extraction.ExtractionError as exc:
                assert exc.status_code == expected and "PRIVATE" not in str(exc)
            else:
                raise AssertionError("Transport failure was accepted")
    print("PASS: provider errors, rate limits, timeout and network failure are sanitized")

    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 72), "Alex Example\nPython")
        doc.new_page().insert_text((72, 72), "Fictional University")
        pdf = doc.tobytes()
        locked = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="secret")
    with pymupdf.open() as doc:
        doc.new_page()
        blank = doc.tobytes()
    with TestClient(main.app) as client:
        with provider(completion(json.dumps(sample))):
            response = client.post("/api/parse", files={"file": ("fiction.pdf", pdf, "application/pdf")})
            assert response.status_code == 200
            result = response.json()
            assert set(result) == {"filename", "text", "resume"}
            assert "Fictional University" in result["text"] and result["resume"] == sample
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}), patch.object(extraction.groq, "Groq") as sdk:
            assert client.get("/api/health").json() == {"status": "ok"}
            assert client.head("/api/health").status_code == 200
            response = client.post("/api/parse", files={"file": ("fiction.pdf", pdf)})
            assert response.status_code == 503 and "not configured" in response.json()["detail"]
            sdk.assert_not_called()
        with patch.object(main, "extract_resume") as extract:
            for name, data, status in [("bad.txt", pdf, 400), ("bad.pdf", b"fake", 400),
                                       ("empty.pdf", b"", 400), ("locked.pdf", locked, 400),
                                       ("blank.pdf", blank, 422)]:
                assert client.post("/api/parse", files={"file": (name, data)}).status_code == status
            extract.assert_not_called()
        with provider({"error": {"message": "PRIVATE_PROVIDER_BODY"}}, status=429):
            response = client.post("/api/parse", files={"file": ("fiction.pdf", pdf)})
            assert response.status_code == 429 and "PRIVATE_PROVIDER_BODY" not in response.text
    print("PASS: API success, PDF validation, missing configuration, health and safe API errors")

    first, second = ParsedResume(), ParsedResume()
    assert first.name is None and first.skills == []
    first.skills.append("Python")
    first.experience.append(Experience())
    first.projects.append(Project())
    first.education.append(Education())
    assert second.skills == second.experience == second.projects == second.education == []
    print("PASS: model defaults and independent lists preserved")

    assert abs(matching.cosine_similarity([1.0, 0.0], [1.0, 0.0]) - 1.0) < 1e-9
    assert abs(matching.cosine_similarity([1.0, 0.0], [0.0, 1.0]) - 0.0) < 1e-9
    assert abs(matching.cosine_similarity([1.0, 0.0], [-1.0, 0.0]) - (-1.0)) < 1e-9
    assert matching.cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0

    chunks = matching.build_resume_chunks(ParsedResume.model_validate(sample))
    assert all("Alex Example" not in chunk for chunk in chunks)
    assert "Skill: Python" in chunks
    assert any("June 2024 – Present" in chunk for chunk in chunks)
    assert any("Kibana logs" in chunk and "Built REST APIs" not in chunk for chunk in chunks)
    assert any("Resume Matcher (2026)" in chunk and "FastAPI" in chunk for chunk in chunks)
    assert "Skill: FastAPI" in chunks
    assert any("2022" in chunk and "Computer Science" in chunk for chunk in chunks)
    # Long paragraph descriptions without bullet newlines still split by sentence.
    para_chunks = matching.build_resume_chunks(ParsedResume(
        experience=[Experience(
            title="Engineer",
            description=(
                "Built distributed Python services for high-volume order processing across multiple regions. "
                "Debugged production incidents with structured logs and reduced latency by forty percent across critical endpoints."
            ),
        )]
    ))
    assert any("Debugged production incidents" in c and "order processing" not in c for c in para_chunks)
    print("PASS: cosine similarity, per-bullet/sentence chunking, dates, projects, and PII removal")

    reqs_json = json.dumps({"requirements": ["Python backend", "python backend", "Kubernetes"]})
    with match_groq_provider(completion(reqs_json)):
        reqs = matching.extract_requirements("Looking for Python backend and Kubernetes.")
        assert reqs == ["Python backend", "Kubernetes"]

    def make_openai_embeddings(inputs):
        # Assign [1, 0] to resume chunks and Python requirement, [0, 1] to Kubernetes.
        data = []
        for idx, text in enumerate(inputs):
            vec = [0.0, 1.0] if text == "Kubernetes" else [1.0, 0.0]
            data.append({"index": idx, "embedding": vec})
        # Reverse order to verify index sorting works.
        return {"data": list(reversed(data))}

    def make_gemini_native_embeddings(inputs):
        # 0.728 rounds to 0.73 and must land in Matched (never display 0.73 in Missing at threshold 0.73).
        boundary_vec = [0.728, (1.0 - 0.728 ** 2) ** 0.5]
        embeddings = []
        for text in inputs:
            if text == "Kubernetes":
                vec = [0.0, 1.0]
            elif text == "Python backend":
                vec = boundary_vec
            else:
                vec = [1.0, 0.0]
            embeddings.append({"values": vec})
        return {"embeddings": embeddings}

    with TestClient(main.app) as client:
        # Default Gemini native batchEmbedContents (EMBEDDING_BASE_URL unset) + boundary rounding check.
        with patch.dict(os.environ, {"EMBEDDING_BASE_URL": ""}), \
             match_groq_provider(completion(reqs_json)), \
             gemini_native_embedding_provider(make_gemini_native_embeddings):
            response = client.post("/api/match", json={
                "resume": sample,
                "job_description": "Need Python backend and Kubernetes experience.",
            })
            assert response.status_code == 200
            body = response.json()
            assert body["overall_score"] == 50
            assert body["threshold"] == 0.73
            assert [item["requirement"] for item in body["matched"]] == ["Python backend"]
            assert [item["requirement"] for item in body["missing"]] == ["Kubernetes"]
            assert body["matched"][0]["score"] == 0.73
            assert body["missing"][0]["score"] == 0.0

        # OpenAI-compatible override path still works when EMBEDDING_BASE_URL is set.
        with match_groq_provider(completion(reqs_json)), embedding_provider(make_openai_embeddings):
            response = client.post("/api/match", json={
                "resume": sample,
                "job_description": "Need Python backend and Kubernetes experience.",
            })
            assert response.status_code == 200
            body = response.json()
            assert body["overall_score"] == 50
            assert body["matched"][0]["score"] == 1.0
            assert body["missing"][0]["score"] == 0.0

        # Missing GEMINI_API_KEY fails fast with 503 before calling Groq.
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "EMBEDDING_API_KEY": ""}), \
             patch.object(matching.groq, "Groq") as groq_sdk:
            response = client.post("/api/match", json={
                "resume": sample,
                "job_description": "Need Python backend experience.",
            })
            assert response.status_code == 503 and "GEMINI_API_KEY" in response.json()["detail"]
            groq_sdk.assert_not_called()

        # Empty job description and empty resume return 422.
        assert client.post("/api/match", json={"resume": sample, "job_description": "   "}).status_code == 422
        assert client.post("/api/match", json={
            "resume": ParsedResume(name="Only Name").model_dump(),
            "job_description": "Need Python",
        }).status_code == 422

        # Upstream embedding provider errors are sanitized.
        for status, expected in [(400, 502), (401, 503), (403, 503), (429, 429), (500, 502)]:
            with match_groq_provider(completion(reqs_json)), \
                 embedding_provider({"error": {"message": "PRIVATE_EMBED_SECRET"}}, status=status):
                response = client.post("/api/match", json={
                    "resume": sample,
                    "job_description": "Need Python backend experience.",
                })
                assert response.status_code == expected
                assert "PRIVATE_EMBED_SECRET" not in response.text

        with match_groq_provider(completion(reqs_json)), \
             embedding_provider(None, failure=lambda req: httpx.ReadTimeout("PRIVATE_TIMEOUT", request=req)):
            response = client.post("/api/match", json={
                "resume": sample,
                "job_description": "Need Python backend experience.",
            })
            assert response.status_code == 504 and "PRIVATE_TIMEOUT" not in response.text
    print("PASS: /api/match scoring, deduplication, fail-fast config, validation, and sanitized embedding errors")

    # Reload the app with fictional deployment origins, without loading .env.
    with patch.dict(os.environ, {"ALLOWED_ORIGINS": " https://fictional-site.onrender.com/, https://second.example "}):
        importlib.reload(main)
        with TestClient(main.app) as client:
            for origin in ["http://localhost:5173", "http://127.0.0.1:5173",
                           "https://fictional-site.onrender.com", "https://second.example"]:
                response = client.get("/api/health", headers={"Origin": origin})
                assert response.status_code == 200
                assert response.headers["access-control-allow-origin"] == origin
                for path in ("/api/parse", "/api/match"):
                    preflight = client.options(path, headers={
                        "Origin": origin, "Access-Control-Request-Method": "POST",
                        "Access-Control-Request-Headers": "content-type",
                    })
                    assert preflight.status_code == 200
                    assert preflight.headers["access-control-allow-origin"] == origin
                    assert "content-type" in preflight.headers.get("access-control-allow-headers", "").lower()
            response = client.get("/api/health", headers={"Origin": "https://unlisted.example"})
            assert "access-control-allow-origin" not in response.headers
    print("PASS: configured deployment CORS, local origins, parse/match preflight and unlisted-origin exclusion")


if __name__ == "__main__":
    with patch.dict(os.environ, {
        "GROQ_API_KEY": "test-only",
        "GROQ_MODEL": "test-model",
        "GEMINI_API_KEY": "test-gemini-key",
        "EMBEDDING_BASE_URL": "https://embed.example/v1/",
        "EMBEDDING_MODEL": "test-embed-model",
    }, clear=True):
        run()
