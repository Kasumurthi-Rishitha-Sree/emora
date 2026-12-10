from app.services.model_registry import stress_slot


def test_stress_unavailable_never_invents_scores(client, auth):
    s = client.get("/api/stress/status", headers=auth).json()
    assert s == {"available": False, "name": None, "version": None, "message": "Stress evaluation not available"}
    r = client.post("/api/stress/evaluate", headers=auth, json={"inputs": {"anything": 1}})
    assert r.status_code == 503 and r.json()["error"]["message"] == "Stress evaluation not available"
    h = client.get("/api/stress/history", headers=auth).json()
    assert h["items"] == []


def test_stress_adapter_contract(client, auth):
    class Model:
        name, version, required_inputs = "stress-v2", "0.1-test", ["pitch_mean", "speech_rate"]

        def evaluate(self, inputs):
            return {"category": "model-output", "raw": inputs["pitch_mean"]}
    stress_slot.override = Model()
    try:
        r = client.post("/api/stress/evaluate", headers=auth, json={"inputs": {"pitch_mean": 1}})
        assert r.status_code == 422 and r.json()["error"]["details"]["missing"] == ["speech_rate"]
        r = client.post("/api/stress/evaluate", headers=auth, json={"inputs": {"pitch_mean": 1, "speech_rate": 2}})
        assert r.status_code == 201 and r.json()["output"] == {"category": "model-output", "raw": 1}
        assert r.json()["model_version"] == "stress-v2-0.1-test" and r.json()["source"] == "ml_model"
        r2 = client.post("/api/stress/evaluate", headers=auth, json={"inputs": {"pitch_mean": 5, "speech_rate": 2}})
        assert r2.status_code == 201
        assert len(client.get("/api/stress/history", headers=auth).json()["items"]) == 2  # never overwritten
    finally:
        stress_slot.override = None
