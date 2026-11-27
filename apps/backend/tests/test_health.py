def test_root_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "ReceiptIQ"
    assert data["version"] == "0.1.0"
    assert data["docs"] == "/api/v1/docs"
    assert data["health"] == "/api/v1/health"


def test_health_endpoint(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "ReceiptIQ"
    assert data["version"] == "0.1.0"
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
