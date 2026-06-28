from pathlib import Path

from fastapi.testclient import TestClient

from hydradb.config import Settings
from hydradb.main import create_app


def make_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        vector_backend="memory",
        graph_backend="memory",
        ingestion_inline=True,
        chunk_size=200,
        chunk_overlap=20,
    )
    return TestClient(create_app(settings))


def create_tenant(client: TestClient, name: str = "Acme") -> str:
    response = client.post("/v1/tenants", json={"name": name})
    assert response.status_code == 201
    return response.json()["id"]


def test_health_and_readiness(tmp_path: Path) -> None:
    with make_client(tmp_path) as client:
        assert client.get("/health").json()["status"] == "ok"
        response = client.get("/ready")
        assert response.status_code == 200
        assert response.json()["checks"] == {
            "database": True,
            "vectors": True,
            "graph": True,
        }


def test_ingest_and_hybrid_retrieve_with_graph(tmp_path: Path) -> None:
    with make_client(tmp_path) as client:
        tenant_id = create_tenant(client)
        response = client.post(
            "/v1/knowledge",
            json={
                "tenant_id": tenant_id,
                "name": "computing-history",
                "content": (
                    "Ada Lovelace worked with Charles Babbage on the Analytical Engine. "
                    "The machine inspired modern computing."
                ),
            },
        )
        assert response.status_code == 202
        assert response.json()["status"] == "ready"

        response = client.post(
            "/v1/retrieve",
            json={"tenant_id": tenant_id, "query": "Who worked on the Analytical Engine?"},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["results"]
        assert "Ada Lovelace" in payload["results"][0]["content"]
        assert any(path["source"] == "Ada Lovelace" for path in payload["graph_paths"])


def test_retrieval_is_tenant_isolated(tmp_path: Path) -> None:
    with make_client(tmp_path) as client:
        first = create_tenant(client, "First")
        second = create_tenant(client, "Second")
        response = client.post(
            "/v1/memories",
            json={
                "tenant_id": first,
                "user_id": "user-1",
                "content": "The launch code is marigold.",
            },
        )
        assert response.json()["status"] == "ready"

        response = client.post(
            "/v1/retrieve",
            json={"tenant_id": second, "query": "launch code marigold"},
        )
        assert response.status_code == 200
        assert response.json()["results"] == []


def test_knowledge_versions_are_ingested(tmp_path: Path) -> None:
    with make_client(tmp_path) as client:
        tenant_id = create_tenant(client)
        created = client.post(
            "/v1/knowledge",
            json={"tenant_id": tenant_id, "name": "policy", "content": "Policy Alpha applies."},
        )
        knowledge_id = created.json()["source_id"]

        version = client.post(
            f"/v1/knowledge/{knowledge_id}/versions",
            json={"tenant_id": tenant_id, "content": "Policy Beta supersedes Policy Alpha."},
        )
        assert version.status_code == 202
        assert version.json()["status"] == "ready"

        results = client.post(
            "/v1/retrieve",
            json={"tenant_id": tenant_id, "query": "Beta supersedes"},
        ).json()["results"]
        assert any("Policy Beta" in result["content"] for result in results)
