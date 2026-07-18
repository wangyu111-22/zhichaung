from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_generate_six_personalized_resources_with_agent_trace() -> None:
    response = client.post(
        "/api/learning-resources/generate",
        headers={"Authorization": "Bearer demo-token-student_001"},
        json={
            "student_id": "student_001",
            "course_name": "人工智能应用开发",
            "topic": "RAG 知识库",
            "learning_goal": "完成带引用的课程知识库问答原型",
            "preferred_style": "图解 + 代码实践",
            "difficulty": "进阶",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["student_id"] == "student_001"
    assert len(data["personalization_basis"]) >= 6
    assert len(data["agent_trace"]) == 4
    assert len(data["resources"]) == 6
    assert {item["resource_type"] for item in data["resources"]} == {
        "explanation",
        "mind_map",
        "exercise_set",
        "extended_reading",
        "code_lab",
        "project_brief",
    }
    assert all(item["agent_name"] for item in data["resources"])
    assert all(item["citations"] for item in data["resources"])
    assert data["safety_review"]["passed"] is True
    assert data["generation_provider"] == "template"
    assert data["fallback_reason"] is None
    assert data["ai_generated"] is True


def test_resource_generation_respects_student_scope() -> None:
    response = client.post(
        "/api/learning-resources/generate",
        headers={"Authorization": "Bearer demo-token-student_001"},
        json={"student_id": "student_002"},
    )

    assert response.status_code == 403
