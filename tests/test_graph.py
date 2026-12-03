"""Graph-level behavior with the LLM, retrieval and database stubbed out."""
from types import SimpleNamespace

import pytest

import copilot.agents.knowledge as knowledge
import copilot.graph as graph
import copilot.llm as llm


def fake_resp(content):
    return SimpleNamespace(model="stub", _hidden_params={}, usage=None,
                           choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


@pytest.fixture
def hybrid_stubs(monkeypatch):
    def run(critic_verdict):
        def fake(model, messages, **kw):
            system = messages[0]["content"]
            if system.startswith("Classify"):
                return fake_resp("hybrid")
            if "strict verifier" in system:
                return fake_resp(f'{{"verdict": "{critic_verdict}", "issues": []}}')
            return fake_resp("answer")

        class FakeColl:
            def query(self, **kw):
                return {"documents": [["great fridge"]], "metadatas": [[{"parent_asin": "B0001"}]]}

        monkeypatch.setattr(llm, "completion", fake)
        monkeypatch.setattr(graph.cache, "get", lambda q: None)
        monkeypatch.setattr(graph.cache, "put", lambda q, a: None)
        monkeypatch.setattr(graph.sqlite3, "connect", lambda *a, **k: None)
        monkeypatch.setattr(graph.analytics, "top_movers", lambda conn, n: [("B0001", 4.5, 3.0, -1.5)])
        monkeypatch.setattr(graph.analytics, "rating_trend", lambda conn, asin: [(2020, 4.5, 30)])
        monkeypatch.setattr(knowledge._client, "get_collection", lambda *a, **k: FakeColl())
        return graph.run(graph.build_graph(), "which product declined most and why")
    return run


def test_hybrid_cites_sources_when_evidence_is_grounded(hybrid_stubs):
    assert "Sources: B0001" in hybrid_stubs("grounded")["final_answer"]


def test_hybrid_drops_sources_when_critic_rejects_evidence(hybrid_stubs):
    """B26: rejected evidence must not be presented as cited sources."""
    assert "Sources:" not in hybrid_stubs("ungrounded")["final_answer"]
