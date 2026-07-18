# API 设计草案

接口前缀：`/api`

鉴权约定：公网访问环境可使用 `POST /auth/demo-session` 返回的示例 token；本地学校数据可使用 `POST /auth/local-session` 基于 SQLite 用户生成会话 token；学校统一身份系统可通过受信任网关调用 `POST /auth/school-session`，用学号、工号、邮箱或用户 ID 映射到已导入账号。需要角色或授权范围控制的接口通过 `Authorization: Bearer <token>` 传入账号身份；未传 token 时，项目分析相关接口默认使用教师示例账号，便于本地快速验证。越权访问返回 `403`。

学生端数据访问约定：`/students/{student_id}/profile`、学习计划、计划执行事项、组队状态和组队推荐等学生个人数据接口在传入 token 时只允许学生本人访问；教师只能访问授权班级内学生；管理员可访问全部账号数据。前端切换到学生账号后，会用该账号 token 重新加载本人画像、计划、执行事项和组队状态。

## 1. 健康检查

### `GET /health`

返回服务状态。

```json
{
  "status": "ok"
}
```

## 2. 账号与智能体

### 2.1 学校账号

#### `GET /auth/demo-accounts`

公网访问环境获取学生、教师、管理员三个示例学校账号。

#### `POST /auth/demo-session`

请求：

```json
{
  "user_id": "teacher_001"
}
```

响应包含示例 token、账号角色、授权课程、授权班级和可访问模块。
示例 token 格式为 `demo-token-teacher_001`，仅用于公网访问环境和本地开发。

#### `GET /auth/local-accounts`

管理员查看已导入或已存在的学校账号列表，用于学校数据导入后切换到对应教师或学生视角。

请求头：

```http
Authorization: Bearer demo-token-admin_001
```

响应包含账号角色、默认视图、授权课程、授权班级和可访问模块。学生或教师账号访问返回 `403`。

#### `POST /auth/local-session`

基于已导入或已存在的 SQLite 用户生成本地学校账号会话。该接口用于首版学校使用和导入数据验证；后续可替换为统一身份认证入口。

请求：

```json
{
  "user_id": "teacher_school_001"
}
```

响应格式同 `POST /auth/demo-session`，token 示例为 `local-token-teacher_school_001`。教师账号的授权课程和班级会从 `course_memberships`、`courses`、`classes` 推导；学生账号会从自己的课程/班级成员关系推导；管理员账号保留管理模块。

#### `POST /auth/school-session`

学校身份网关适配入口。统一身份系统完成登录后，由受信任网关把学号、工号、邮箱或用户 ID 传给本接口；后端校验 `X-School-Identity-Secret` 后，只映射到已导入或已存在的 SQLite 用户，不在登录时静默创建账号。

请求头：

```http
X-School-Identity-Secret: <shared-secret>
```

请求至少包含一个身份字段：

```json
{
  "student_no": "2024010101",
  "teacher_no": "T2026001",
  "email": "teacher@example.edu",
  "user_id": "teacher_school_001"
}
```

响应格式同 `POST /auth/demo-session`，token 示例为 `school-token-teacher_school_001`。后续访问教师看板、项目报告、成长规划、计划执行等接口时，继续复用课程、班级和学生本人权限边界。

### 2.2 智能体对话

#### `POST /agent/chat`

用于学生或教师发起自然语言任务。

请求：

```json
{
  "message": "帮我制定蓝桥杯算法训练计划",
  "scenario": "student",
  "session_id": "session_student_001",
  "history": [
    {"role": "user", "content": "我想参加算法竞赛"},
    {"role": "assistant", "content": "可以先按基础语法、数据结构和搜索专题推进。"}
  ]
}
```

响应：

```json
{
  "session_id": "session_student_001",
  "answer": "如果目标是算法竞赛准备，建议按训练路径拆成阶段任务...",
  "context_summary": "学生视角 · 已结合前 1 轮用户追问。",
  "suggested_next_questions": ["下一周我应该先补哪项能力？"],
  "citations": [
    {
      "title": "算法竞赛训练路径",
      "source_type": "competition_material",
      "path": "算法竞赛",
      "updated_at": "2026-07-05T09:30:00+08:00",
      "snippet": "算法竞赛准备建议按基础语法、常用数据结构、搜索、动态规划、图论和真题回顾推进。"
    }
  ],
  "is_uncertain": false,
  "retrieval_status": "matched",
  "ai_generated": true
}
```

连续追问时前端会携带同一 `session_id` 和最近上下文，后端基于角色场景生成回答，避免教师诊断问题被误判为学生个人规划问题。
当知识库没有找到足够依据时，`is_uncertain` 为 `true`、`retrieval_status` 为 `no_match`，回答会明确提示“不确定”，且 `citations` 返回空数组。

## 3. 项目代码分析

### `GET /assignments`

查看当前账号可访问的课程项目列表。教师仅返回授权课程/班级内项目，管理员返回可管理范围内项目，学生返回自己可查看报告的项目。

### `POST /assignments`

教师或管理员发布课程项目，写入 SQLite `assignments`，用于后续学生提交、报告生成和班级看板切换。

请求：

```json
{
  "assignment_id": "assignment_agent_rag_2026",
  "title": "智能体 RAG 应用实践",
  "course_id": "course_web_2026",
  "class_id": "class_cs_2024_01",
  "description": "围绕 RAG 检索、引用展示、对话上下文和工程测试完成一次综合实践。",
  "rubric_id": "rubric_agent_rag"
}
```

学生账号发布项目返回 `403`。

### `POST /assignments/analyze`

提交课程项目代码文件、公开 Git 仓库链接或说明，系统生成一份基于提交物证据的项目分析报告。首版支持直接传入文件路径和文本内容；当 `files` 为空且提供 `repository_url` 时，后端会拉取公开 HTTP/HTTPS Git 仓库并提取可分析文本文件；如需上传学生项目压缩包，使用 `POST /assignments/upload-archive`。
生成结果会写入 SQLite `assignment_reports`，并关联 `assignments`、`submissions`，用于后续项目报告查看和教师看板汇总。
同时会写入 `agent_tasks` 长任务状态，响应中的 `agent_task_id` 可用于查询本次代码分析的多阶段执行状态和报告引用。
报告中的能力证据会同步写入 `capability_evidence`，因此学生画像刷新后可看到来源为 `assignment_report` 的证据项。

请求：

```json
{
  "assignment_id": "assignment_flask_mvp",
  "assignment_title": "Flask Web 项目实践",
  "course_id": "course_web_001",
  "student_id": "student_001",
  "repository_url": "https://example.com/repo.git",
  "rubric_id": "rubric_web_001",
  "files": [
    {
      "path": "app.py",
      "content": "from flask import Flask\napp = Flask(__name__)"
    },
    {
      "path": "tests/test_app.py",
      "content": "def test_home(): assert True"
    },
    {
      "path": "README.md",
      "content": "Flask Web 项目实践"
    }
  ]
}
```

仓库链接分析限制：

- 仅接受 `http` 或 `https` 开头的远程 Git 仓库地址。
- 不接受本机或内网地址。
- 拉取使用浅克隆，超时后返回 `400`。
- 文件过滤规则与 zip 上传一致：最多 80 个文本文件，单个文本文件最大 200KB，总文本量最大 1MB，跳过 `.git`、`node_modules`、`.venv`、`venv`、`__MACOSX` 等目录。

响应：

```json
{
  "report_id": "report_assignment_flask_mvp_student_001",
  "summary": "林一舟 的提交已经完成多维度分析。系统识别到 5 个文件、4 类能力信号，评分是基于提交物证据的相对画像。",
  "code_structure": {
    "file_count": 5,
    "entry_files": ["app.py"],
    "test_files": ["tests/test_app.py"],
    "documentation_files": ["README.md"],
    "config_files": ["requirements.txt"],
    "detected_frameworks": ["Flask"],
    "detected_capabilities": ["路由入口", "数据访问", "自动化测试"],
    "risk_signals": []
  },
  "scores": [
    {
      "dimension": "功能完成度",
      "score": 82,
      "summary": "核心路由、接口或数据访问证据较清晰，主流程具备闭环基础。",
      "evidence": ["识别到路由入口能力信号", "提交文件数 5，可用于判断功能覆盖面。"]
    }
  ],
  "findings": [
    {
      "severity": "low",
      "title": "继续提升边界场景说明",
      "detail": "当前提交具备较完整的结构证据，后续仍建议补充接口边界和失败路径说明。",
      "suggestion": "在 README 中加入接口表、错误处理策略和测试覆盖范围。"
    }
  ],
  "evidence_snippets": [
    {
      "path": "app.py",
      "module": "app",
      "capability": "路由入口",
      "line_start": 3,
      "line_end": 3,
      "snippet": "@app.route('/todos', methods=['GET', 'POST'])"
    }
  ],
  "analysis_trace": [
    {
      "node": "parse_files",
      "title": "文件解析",
      "status": "completed",
      "summary": "识别 5 个可分析文本文件。",
      "evidence": ["入口文件：app.py", "配置文件：requirements.txt"]
    },
    {
      "node": "review_quality",
      "title": "质量与风险检查",
      "status": "completed",
      "summary": "配置、依赖或环境文件较完整，暂未发现明显工程风险信号。",
      "evidence": ["风险信号：未识别", "测试文件：tests/test_app.py"]
    }
  ],
  "improvement_tasks": ["将本次报告中的能力证据同步到个人画像，用于后续路径和竞赛推荐。"],
  "agent_task_id": "agent_task_assignment_abc123",
  "access_scope": "teacher:authorized_course_class",
  "ai_generated": true
}
```

`analysis_trace` 完整响应固定覆盖 `parse_files`、`summarize_structure`、`review_quality`、`extract_capability_evidence`、`generate_report` 五个分析节点，便于教师查看报告生成依据。

### `POST /assignments/upload-archive`

上传学生项目 zip 压缩包并生成项目分析报告。接口会读取可分析的文本代码文件，跳过依赖目录、二进制文件和过大的文件，然后复用项目分析流程生成报告并写入 SQLite。

请求类型：`multipart/form-data`

字段：

- `assignment_title`：项目标题，必填。
- `assignment_id`：项目 ID，可选；传入后报告会挂到指定项目。
- `archive`：zip 压缩包，必填。
- `course_id`、`class_id`、`student_id`、`rubric_id`、`repository_url`、`description`：可选，含义同 `POST /assignments/analyze`。

安全限制：

- 压缩包最大 5MB。
- 单个文本文件最大 200KB。
- 文本文件总量最大 1MB。
- 最多分析 80 个文本文件。
- 跳过 `node_modules`、`.git`、`.venv`、`venv`、`__MACOSX` 等目录。

响应同 `POST /assignments/analyze`。教师可为授权班级学生上传，学生只能上传并查看自己的项目报告，管理员可维护示例范围内数据。

### `GET /assignments/{assignment_id}/reports/{student_id}`

查看某个学生的项目分析报告。
学生只能查看自己的报告；教师只能查看授权课程和班级下的项目报告；管理员可查看示例范围内报告。
若该学生已通过 `POST /assignments/analyze` 生成报告，接口优先读取持久化报告；否则返回演示项目报告。

### `GET /assignments/{assignment_id}/dashboard`

教师查看某次项目的班级分析看板。
学生账号访问班级看板会返回 `403`。
看板会合并演示样例报告和当前数据库中已分析的项目报告，形成班级维度统计。

响应包含：

- 提交统计。
- 维度分布。
- 共性问题。
- 异常项目提示。
- 班级能力画像：能力热力图、方向分布、数据覆盖率、共性短板。
- 项目报告列表。
- 讲评建议。

当前示例接口返回字段：

```json
{
  "assignment_id": "assignment_flask_mvp",
  "assignment_title": "Flask Web 项目实践",
  "submitted_count": 5,
  "total_students": 32,
  "average_score": 80,
  "metrics": [],
  "dimension_averages": [],
  "common_findings": [],
  "anomalies": [
    {
      "severity": "high",
      "title": "缺少自动化测试证据",
      "affected_students": ["陈星然"],
      "evidence": "1 份提交未识别到测试文件。",
      "suggested_action": "课堂讲评后要求补交接口测试或 service 层单元测试记录。"
    }
  ],
  "class_profile": {
    "heatmap": [
      {
        "student_id": "student_001",
        "student_name": "林一舟",
        "dimension": "测试意识",
        "score": 71,
        "level": "weak"
      }
    ],
    "direction_distribution": [{"direction": "AI 应用开发", "count": 1, "ratio": 0.2}],
    "data_coverage": [{"label": "测试证据", "covered": 5, "total": 5, "ratio": 1.0}],
    "common_weaknesses": ["测试意识均分 71，需要重点跟进"],
    "summary": "已基于 5 份项目报告生成班级能力分布。"
  },
  "teaching_suggestions": [
    {
      "knowledge_point": "接口测试与业务逻辑测试",
      "class_evidence": "5 份已分析提交中出现“测试覆盖偏弱”；测试意识均分 71。",
      "suggested_activity": "用一份学生提交演示 pytest/TestClient 的成功、失败、空输入三类测试写法。",
      "practice_task": "下一次提交至少包含 3 个 API 测试和 2 个 service 层单元测试。",
      "expected_improvement": "让学生把功能完成从人工使用验证推进到可复现验证，提升测试意识维度。"
    }
  ],
  "reports": []
}
```

### `GET /assignments/{assignment_id}/export`

教师导出某次项目的班级学情诊断报告。接口复用看板权限，学生账号访问返回 `403`。

响应为结构化 JSON，前端会将 `markdown` 字段保存为 `.md` 文件：

```json
{
  "assignment_id": "assignment_flask_mvp",
  "filename": "assignment_flask_mvp_learning_report.md",
  "content_type": "text/markdown; charset=utf-8",
  "generated_at": "2026-07-04T21:00:00+08:00",
  "access_scope": "teacher:authorized_course_class",
  "markdown": "# Flask Web 项目实践 学情诊断报告\n..."
}
```

导出内容包含核心指标、能力维度均分、共性问题、异常项目提示、教学改进建议、项目报告摘要、班级画像摘要和数据覆盖率，并保留 AI 生成标识与核验建议。

## 4. 课程与班级

### `GET /courses`

查询当前用户可访问课程。
课程、班级、学生和课程成员关系从 SQLite 基础教学数据表读取；首次启动会写入公网访问环境的示例课程和班级。

响应：

```json
{
  "courses": [
    {
      "course_id": "course_web_2026",
      "name": "Web 应用开发",
      "term": "2025-2026 春季学期",
      "teacher_name": "周老师"
    }
  ]
}
```

### `GET /courses/{course_id}/classes`

查询课程下班级。

响应：

```json
{
  "course_id": "course_web_2026",
  "classes": [
    {
      "class_id": "class_cs_2024_01",
      "name": "2024 级计算机科学与技术 1 班",
      "student_count": 32
    }
  ]
}
```

### `GET /classes/{class_id}/students`

查询班级学生列表。

响应：

```json
{
  "class_id": "class_cs_2024_01",
  "students": [
    {
      "student_id": "student_001",
      "name": "林一舟",
      "target_path": "AI 应用开发 / 软件项目实践",
      "tags": ["工程实践", "RAG", "后端接口"]
    }
  ]
}
```

### `POST /academic/import`

管理员导入或更新课程、班级、学生和课程成员关系。接口按业务 ID upsert，适合首版从教务表格、脚本或后续学校系统对接同步基础教学数据。

请求：

```json
{
  "courses": [
    {
      "course_id": "course_ai_2026",
      "name": "AI 应用开发",
      "term": "2025-2026 春季学期",
      "teacher_id": "teacher_002",
      "teacher_name": "王老师",
      "teacher_no": "T2026002",
      "description": "围绕通用大模型应用、RAG 和智能体协作完成课程项目。"
    }
  ],
  "classes": [
    {
      "class_id": "class_ai_2024_02",
      "course_id": "course_ai_2026",
      "name": "2024 级人工智能 2 班",
      "grade": "2024",
      "major": "人工智能"
    }
  ],
  "students": [
    {
      "student_id": "student_101",
      "name": "赵清河",
      "student_no": "2024010201",
      "class_id": "class_ai_2024_02",
      "course_ids": ["course_ai_2026"],
      "target_path": "AI 应用开发",
      "tags": ["RAG", "智能体", "项目实践"]
    }
  ]
}
```

响应：

```json
{
  "imported_courses": 1,
  "imported_classes": 1,
  "imported_students": 1,
  "imported_memberships": 3,
  "message": "教学基础数据已导入。"
}
```

## 5. 学生画像

### `GET /students/me/profile`

学生查看个人能力画像。

### `GET /students/{student_id}/profile`

学生查看本人画像；教师在授权课程或班级范围内查看学生画像摘要；管理员可查看账号数据。越权访问返回 `403`。

已填写的基础画像和补充证据从 SQLite 读取；未填写时返回冷启动画像，保证公网访问环境可直接展示。

画像返回：

- 维度分数。
- 证据列表。
- 最近项目表现。
- 推荐提升方向。

每个能力维度包含结构化 `evidence_items`，记录来源类型、来源标题、证据摘要和置信度。

### `PUT /students/{student_id}/profile`

学生提交或更新基础画像。首版字段覆盖年级、专业、课程基础、技能标签、项目经历、竞赛经历、目标方向、每周投入时间和 GitHub 链接，适合 5 分钟内完成冷启动。

请求：

```json
{
  "student_name": "林一舟",
  "grade": "大二",
  "major": "计算机科学与技术",
  "course_foundation": ["程序设计基础", "数据结构", "数据库系统"],
  "skill_tags": ["Flask", "RAG", "GitHub"],
  "project_experiences": ["Flask Web 课程项目"],
  "competition_experiences": ["蓝桥杯校内训练"],
  "target_direction": "AI 应用开发 / 软件项目实践",
  "weekly_hours": 8,
  "github_url": "https://github.com/demo/zhichuang-agent"
}
```

响应返回更新后的画像，并写入 SQLite `student_profiles`。`profile_summary` 展示课程基础、技能标签、项目/竞赛经历、目标方向、每周投入时间、GitHub 链接和 `completion_minutes_estimate`。

### `POST /students/{student_id}/profile/evidence`

学生为本人补充自评或证据材料，用于后续画像更新；教师和管理员可在授权范围内补充教学证据。

请求：

```json
{
  "dimension": "工程实践",
  "source_type": "student_self_report",
  "source_title": "学生补充自评",
  "evidence_text": "补充了 Flask 项目测试截图和 README 运行说明。",
  "confidence": 0.42
}
```

响应返回稳定 `evidence_id`。证据写入 SQLite `capability_evidence`，后续 `GET /students/{student_id}/profile` 会按能力维度合并展示。

响应返回已记录的证据项。学生自评证据可用于冷启动或补充说明，置信度低于项目报告、竞赛证书、教师评价等可验证证据。

示例接口返回字段：

```json
{
  "student_id": "student_001",
  "student_name": "林一舟",
  "target_path": "AI 应用开发 / 软件项目实践",
  "dimensions": [],
  "strengths": [],
  "risks": [],
  "next_actions": []
}
```

## A3 个性化学习资源

### `POST /learning-resources/generate`

根据学生画像、课程主题、学习目标、偏好和难度生成六类资源。接口遵循学生本人、授权教师、管理员的访问控制。

请求：

```json
{
  "student_id": "student_001",
  "course_name": "人工智能应用开发",
  "topic": "RAG 检索增强生成",
  "learning_goal": "理解 RAG 工作流并完成一个带引用的问答原型",
  "preferred_style": "图解 + 代码实践",
  "difficulty": "进阶"
}
```

响应包含：

- `personalization_basis`：画像、目标、偏好、难度和优先补齐维度。
- `agent_trace`：画像分析、课程设计、资源生成和可信审校四阶段轨迹。
- `resources`：讲解、导图、练习、阅读、代码和项目任务书六类资源。
- `safety_review`：引用覆盖、资源完整性、内容安全与教师复核提示。

当前接口支持两种运行方式：默认使用可复现模板；配置 `LLM_PROVIDER=xfyun_spark` 和 `XFYUN_SPARK_API_PASSWORD` 后调用讯飞星火 HTTP 接口。各角色独立调用并支持重试，模型审校失败会定向返工并复审，失败资源按粒度回退模板。资源包持久化后具有版本、学习路径节点、教师审核状态、反馈推荐和模型调用汇总。

补充接口：

- `POST /learning-resources/generate-stream`：通过 SSE 返回 Agent 实时进度和最终资源包。
- `GET /learning-resources/students/{student_id}`：查询资源历史版本。
- `POST /learning-resources/records/{record_id}/submit-review`：学生提交教师审核。
- `GET /learning-resources/review-queue` 与 `POST /records/{record_id}/review`：教师查看并处理审核。
- `GET /records/{record_id}/export/mind-map.svg`：导出 SVG 思维导图。
- `GET /records/{record_id}/export/presentation.pptx`：导出可编辑 PPTX。
- `GET /records/{record_id}/export/narration.mp3`：调用讯飞在线语音合成导出 MP3。
- `GET /learning-resources/model-usage/{student_id}`：教师或管理员查看脱敏后的模型调用审计。

## 6. 学习路径

### `POST /plans/generate`

生成学习计划。

请求：

```json
{
  "student_id": "student_001",
  "goal": "三个月内完成 AI 应用开发作品并准备校级双创项目",
  "weeks": 8,
  "weekly_hours": 8,
  "foundation": "工程实践较好，算法和测试需要补强"
}
```

响应包含阶段任务、资源、检查点和生成依据。`basis` 会说明目标方向、每周可投入时间、短板维度和基础描述，用于证明计划不是固定模板。生成结果写入 SQLite `learning_plans`。

### `GET /students/{student_id}/plans`

查询学生已生成和已修订的学习计划列表。

响应：

```json
{
  "student_id": "student_001",
  "total": 1,
  "plans": []
}
```

### `POST /plans/{plan_id}/revise`

用户确认后修改学习计划。

请求：

```json
{
  "student_id": "student_001",
  "feedback": "时间不足，需要压缩每周任务",
  "weeks": 4,
  "weekly_hours": 3
}
```

响应仍为学习计划结构，并返回 `revision_note` 说明根据反馈调整了任务顺序、周数和投入强度。修订结果会更新 SQLite `learning_plans` 中对应计划。

学习计划接口同样遵循学生本人、授权教师、管理员的访问控制。

### `POST /tasks`

保存计划中的执行事项。

当前版本提供计划执行接口，用于支撑成长规划中的事项保存和阶段反馈：

### `GET /students/{student_id}/tasks`

查询学生执行事项列表，包含来源、状态、优先级、截止日期、证据要求和进度。计划执行事项使用 SQLite 持久化，首次访问会写入基础事项。

### `POST /tasks`

保存用户确认后的推荐事项，写入 `learning_tasks` 表，后续刷新页面或重新创建服务实例后仍可读取。

### `POST /reviews/generate`

生成阶段反馈。阶段反馈会读取当前持久化事项列表，排除已完成事项后给出下一步建议。

计划执行接口同样遵循学生本人、授权教师、管理员的访问控制。

请求：

```json
{
  "student_id": "student_001",
  "period": "本周",
  "completed_task_ids": ["task_deploy_note"],
  "notes": "已完成部署说明和展示材料。"
}
```

响应包含阶段反馈摘要、风险提示和下一步事项。

## 7. 竞赛推荐

### `GET /competitions`

查询首批计算机相关竞赛信息库。

响应包含：

- 竞赛名称。
- 主办方。
- 赛道。
- 报名时间口径。
- 参赛要求。
- 作品要求。
- 官方链接。
- 更新时间。

当前版本内置至少 8 个竞赛或赛道。具体报名时间、组别和规则以官方通知为准，管理员可维护更新。

### `POST /competitions/recommend`

根据学生画像、目标方向和时间约束推荐竞赛。

响应包含：

- 推荐竞赛。
- 匹配度。
- `fit_reasons`：适合原因。
- `gap_abilities`：需要补足的能力。
- 准备路径。
- 风险提示。
- 引用来源。

示例接口返回中国大学生计算机设计大赛、中国国际大学生创新大赛、蓝桥杯等推荐项。每个推荐项必须同时包含“适合原因”和“需要补足的能力”，避免只给出无法解释的匹配分。
学生只能为本人生成推荐；教师和管理员按授权范围生成。

### `POST /competitions/preparation-plan`

对目标竞赛生成准备计划，覆盖知识补齐、项目实践、材料准备和报名节点。

请求：

```json
{
  "student_id": "student_001",
  "competition_name": "中国大学生计算机设计大赛",
  "weeks": 4,
  "weekly_hours": 8
}
```

响应包含：

- 竞赛名称。
- 报名时间口径。
- 官方链接。
- 周计划里程碑。
- 每周任务和交付物。
- 来自参赛要求、作品要求和报名时间的引用依据。
- 风险提示。

计划中的报名时间、组别和材料格式均以官方通知为准。

## 8. 教师竞赛梯队筛选

### `POST /teacher/candidate-screening`

教师在授权班级范围内选择竞赛或项目要求，系统返回候选学生梯队。学生账号访问返回 `403`。

请求：

```json
{
  "target_name": "中国大学生计算机设计大赛",
  "target_type": "competition",
  "target_abilities": ["工程实践", "AI 与数据能力", "协作表达"],
  "class_id": "class_cs_2024_01",
  "min_score": 60
}
```

响应包含：

- 候选学生。
- 梯队标签。
- 能力匹配说明。
- 推荐理由。
- 缺口提醒。
- 画像和项目证据。

结果仅作为教学和竞赛指导参考，不作为最终评价结论。

## 9. 组队推荐

### `POST /teams/requests`

发布结构化组队需求。

请求：

```json
{
  "student_id": "student_001",
  "competition_name": "中国大学生计算机设计大赛",
  "project_direction": "AI 应用开发与教学智能体",
  "missing_roles": ["前端与交互", "算法与评测"],
  "expected_skills": ["React", "RAG", "测试评测"],
  "weekly_hours": 8,
  "communication": "每周一次线上同步",
  "team_status_enabled": true
}
```

响应包含组队需求卡片、发布状态、进入推荐池状态和联系方式可见性。组队需求写入 SQLite `team_requests`，联系方式默认不公开。

### `GET /students/{student_id}/team-status`

查询学生是否主动开启组队状态，以及联系方式是否公开。

### `PATCH /students/{student_id}/team-status`

学生开启或撤回进入组队推荐池的授权，状态写入 SQLite `team_pool_statuses`。联系方式默认不公开，即使请求传入 `contact_visible: true`，首版仍返回 `false`。

请求：

```json
{
  "team_status_enabled": false,
  "contact_visible": false
}
```

### `POST /teams/recommend`

根据项目或竞赛目标推荐组队候选。

响应包含：

- 候选人列表。
- 能力互补说明。
- 技能互补图。
- 建议沟通问题。
- 合作建议。
- 推荐证据。

推荐候选只包含主动开启组队状态的学生；未授权学生不会出现在结果中。示例接口返回前端交互、算法评测等互补角色。
推荐结果写入 SQLite `team_recommendations`，用于后续阶段反馈依据和项目组队过程。
组队相关接口同样遵循学生本人、授权教师、管理员的访问控制。

## 10. 知识库

### `POST /knowledge/documents`

上传知识库资料。

请求：

```json
{
  "title": "课程项目阶段反馈模板",
  "source_type": "project_case",
  "path": "软件项目实践",
  "tags": ["阶段反馈", "项目文档"],
  "content": "课程项目阶段反馈需要记录目标、完成情况、阻塞问题、下周任务和证据链接。",
  "source_url": "https://example.edu/templates/review",
  "maintainer": "平台管理员"
}
```

响应返回入库后的资料卡片、是否可检索和处理结果。新增资料写入 SQLite `knowledge_documents` 表，随后可通过资料清单、版本记录和检索接口验证。
知识库维护接口需要管理员演示 token；学生或教师账号访问返回 `403`。

### `PUT /knowledge/documents/{document_id}`

编辑知识库资料标题、类型、路径、标签、正文、来源链接和维护人。响应返回最新资料卡片，`version` 自动递增并记录一次 `update` 版本。

### `PATCH /knowledge/documents/{document_id}/status`

更新资料状态。首版用于下线资料：

```json
{
  "status": "已下线",
  "maintainer": "平台管理员"
}
```

下线资料仍出现在资料清单和版本记录中，但不再进入检索结果。

### `GET /knowledge/documents/{document_id}/versions`

查看知识库资料版本变化，返回版本号、动作、维护人、更新时间和变更摘要。

### `GET /knowledge/documents`

响应：

```json
{
  "total": 31,
  "documents": [
    {
      "document_id": "doc_001",
      "title": "Web 应用开发课程项目 Rubric",
      "source_type": "rubric",
      "path": "软件项目实践",
      "tags": ["项目分析", "Rubric", "Web"],
      "chunk_count": 1,
      "status": "已入库",
      "source_url": null,
      "maintainer": "平台管理员",
      "version": 1,
      "updated_at": "2026-07-05T09:30:00+08:00"
    }
  ]
}
```

当前版本覆盖至少 5 门核心课程、10 条竞赛资料、10 个项目案例或学习资源，并额外包含 Rubric、组队规则和教师看板说明等支撑资料。

### `GET /knowledge/search`

检索知识库。

查询参数：

- `q`
- `course_id`
- `path`
- `limit`

响应包含命中文本、来源、引用元数据。

当前示例接口返回字段：

```json
{
  "query": "项目 Rubric",
  "total": 1,
  "results": [
    {
      "title": "Web 应用开发课程项目 Rubric",
      "source_type": "rubric",
      "path": "软件项目实践",
      "snippet": "课程项目评分参考功能完成度、代码结构、工程规范、测试意识和文档表达。",
      "score": 0.5
    }
  ]
}
```

## 11. 测试评测

### `GET /evaluations/dashboard`

查询评测看板，包含典型测试案例、系统输出记录、引用来源、人工评价和问题记录。
接口从 SQLite `evaluation_cases` 和 `evaluation_records` 读取管理员维护的案例和记录；首次启动会写入首批内置评测样例。

响应：

```json
{
  "summary": {
    "total_cases": 3,
    "completed_records": 3,
    "average_score": 87,
    "pass_rate": 100
  },
  "cases": [
    {
      "case_id": "eval_rag_algorithm_path",
      "scenario": "知识库问答",
      "input_question": "如何准备算法竞赛？",
      "expected_focus": ["引用课程与竞赛资料", "给出阶段任务"],
      "priority": "P0",
      "status": "已记录"
    }
  ],
  "records": [
    {
      "record_id": "record_001",
      "case_id": "eval_rag_algorithm_path",
      "scenario": "知识库问答",
      "system_output": "建议先按搜索、动态规划、图论和数学基础建立题单...",
      "manual_score": 86,
      "issue_notes": "路径拆解清晰；后续需要补更多官方赛事链接和年份信息。",
      "ai_generated": true
    }
  ]
}
```

### `GET /evaluations/cases`

查询典型测试案例清单。

### `GET /evaluations/export`

管理员导出评测中心 Markdown 报告。学生或教师账号访问返回 `403`。
接口汇总评测看板中的核心指标、测试案例、输出记录、引用来源、评分和问题记录，用于演示复现和技术验证归档。

响应为结构化 JSON，前端会将 `markdown` 字段保存为 `.md` 文件：

```json
{
  "filename": "evaluation_reproducible_report.md",
  "content_type": "text/markdown; charset=utf-8",
  "generated_at": "2026-07-05T12:00:00",
  "markdown": "# 测试评测报告\n..."
}
```

### `POST /evaluations/cases`

管理员新增典型测试案例。学生或教师账号访问返回 `403`。
新增案例写入 SQLite `evaluation_cases`，后续可在评测看板和案例清单中查看。

请求：

```json
{
  "scenario": "竞赛准备计划",
  "input_question": "为中国大学生计算机设计大赛生成 4 周准备计划",
  "expected_focus": ["时间节点", "官方依据", "交付物"],
  "priority": "P0",
  "status": "已记录"
}
```

### `GET /evaluations/records`

查询测试输出记录清单。

### `POST /evaluations/records`

管理员新增测试输出记录，保存输入、系统输出、引用来源、人工评分和问题记录。
新增记录写入 SQLite `evaluation_records`，用于持续追踪系统输出质量。

请求：

```json
{
  "case_id": "eval_custom_004",
  "scenario": "竞赛准备计划",
  "input_question": "为中国大学生计算机设计大赛生成 4 周准备计划",
  "system_output": "系统生成 4 周准备计划，包含报名节点和作品交付物。",
  "manual_score": 88,
  "issue_notes": "计划结构完整，引用依据明确。",
  "reviewer": "项目评测组"
}
```

当前版本至少提供 3 个典型测试案例和 3 条完整输出记录。

## 12. 任务状态

### `POST /agent-tasks`

创建长任务状态记录，用于代码分析、学习计划生成、竞赛推荐等多阶段 Agent 工作流。接口会保存任务类型、发起人、输入快照和初始图状态，后续可查询、取消或恢复。

请求：

```json
{
  "task_type": "assignment_analysis",
  "owner_id": "student_001",
  "input": {
    "assignment_id": "assignment_flask_mvp"
  }
}
```

响应：

```json
{
  "task_id": "agent_task_abc123",
  "task_type": "assignment_analysis",
  "status": "pending",
  "owner_id": "student_001",
  "input": {"assignment_id": "assignment_flask_mvp"},
  "state": {
    "current_node": "queued",
    "completed_nodes": [],
    "next_action": "等待任务调度"
  },
  "result_ref": null,
  "error_message": null,
  "created_at": "2026-07-05T12:00:00",
  "updated_at": "2026-07-05T12:00:00"
}
```

### `GET /tasks/{task_id}`

查询长任务状态。学生只能查询本人任务；教师可查询本人任务或授权班级学生任务；管理员可查询全部任务。

### `POST /tasks/{task_id}/cancel`

取消任务。已成功或已取消的任务不会重复变更状态。

### `POST /tasks/{task_id}/resume`

恢复等待用户输入或失败后可重试的任务。接口会把 `waiting_user` 或 `failed` 状态恢复为 `pending`，保留已有图状态并更新下一步动作。
