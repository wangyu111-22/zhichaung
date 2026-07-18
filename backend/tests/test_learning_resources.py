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


def test_generated_bundle_is_persisted_and_can_be_listed() -> None:
    headers = {"Authorization": "Bearer demo-token-student_001"}
    generated = client.post(
        "/api/learning-resources/generate",
        headers=headers,
        json={
            "student_id": "student_001",
            "course_name": "数据结构",
            "topic": "二叉树遍历",
            "learning_goal": "掌握三种遍历并完成代码练习",
        },
    )
    assert generated.status_code == 200

    history = client.get(
        "/api/learning-resources/students/student_001",
        headers=headers,
    )
    assert history.status_code == 200
    bundles = history.json()["bundles"]
    assert any(item["bundle_id"] == generated.json()["bundle_id"] for item in bundles)

    detail = client.get(
        "/api/learning-resources/students/student_001/"
        f"{generated.json()['bundle_id']}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["topic"] == "二叉树遍历"


def test_spark_mode_runs_independent_agent_calls(monkeypatch) -> None:
    import app.services.learning_resource_service as resource_module

    class FakeProvider:
        def __init__(self) -> None:
            self.calls: list[list[dict[str, str]]] = []

        def chat(self, messages: list[dict[str, str]]) -> str:
            self.calls.append(messages)
            system = messages[0]["content"]
            if "画像分析师" in system:
                return "学生偏好代码实践，需优先补齐算法基础，并采用循序渐进的进阶难度。"
            if "课程设计师" in system:
                return "先讲解概念，再用导图组织结构，通过练习和代码验证，最后完成项目迁移。"
            if "审校员" in system:
                return "六类资源完整，内容与画像匹配，引用边界清楚，建议教师抽检代码任务。"
            return (
                "# 个性化资源\n\n依据画像采用图解与代码结合的方式。"
                "\n\n## 学习内容\n完成核心概念学习和一个实践任务。"
                "\n\n## 验收任务\n提交运行结果并解释关键步骤。"
            )

    provider = FakeProvider()
    monkeypatch.setattr(resource_module.settings, "llm_provider", "xfyun_spark")
    monkeypatch.setattr(resource_module, "create_llm_provider", lambda: provider)

    response = client.post(
        "/api/learning-resources/generate",
        headers={"Authorization": "Bearer demo-token-student_001"},
        json={
            "student_id": "student_001",
            "course_name": "人工智能应用开发",
            "topic": "多智能体工作流",
            "learning_goal": "理解角色协作并实现可审计工作流",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert len(provider.calls) == 9
    assert len(data["agent_trace"]) == 9
    assert all(item["status"] == "completed" for item in data["agent_trace"])
    assert all(item["duration_ms"] >= 0 for item in data["agent_trace"])
    assert all(item["generation_status"] == "completed" for item in data["resources"])
    assert data["safety_review"]["review_summary"].startswith("六类资源完整")


def test_resource_feedback_flows_back_to_profile_evidence() -> None:
    headers = {"Authorization": "Bearer demo-token-student_001"}
    generated = client.post(
        "/api/learning-resources/generate",
        headers=headers,
        json={
            "student_id": "student_001",
            "course_name": "Python 程序设计",
            "topic": "异常处理",
            "learning_goal": "掌握异常处理并完成代码练习",
        },
    ).json()
    code_lab = next(
        item for item in generated["resources"] if item["resource_type"] == "code_lab"
    )

    response = client.post(
        "/api/learning-resources/feedback",
        headers=headers,
        json={
            "student_id": "student_001",
            "bundle_id": generated["bundle_id"],
            "resource_id": code_lab["resource_id"],
            "action": "exercise_submitted",
            "correct_rate": 0.55,
            "rating": 4,
            "feedback": "异常链仍然容易混淆。",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert set(data["updated_dimensions"]) == {"学习投入与自驱", "知识掌握稳定性"}
    assert "降低难度" in data["next_recommendation"]

    profile = client.get("/api/students/student_001/profile", headers=headers).json()
    feedback_evidence = [
        evidence
        for dimension in profile["dimensions"]
        for evidence in dimension["evidence_items"]
        if evidence["source_type"] == "learning_resource_feedback"
    ]
    assert feedback_evidence
