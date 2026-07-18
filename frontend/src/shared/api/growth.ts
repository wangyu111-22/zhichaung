import type {
  CompetitionCatalogResponse,
  CompetitionPreparationPlan,
  CompetitionRecommendResponse,
  BasicProfilePayload,
  GrowthProfile,
  LearningPlan,
  LearningPlanListResponse,
  ProfileEvidence,
  ProfileInterviewConfirmResponse,
  ProfileInterviewMessage,
  ProfileInterviewSuggestion,
  TeacherCandidateScreenResponse,
  TeamPoolStatus,
  TeamRecommendResponse,
  TeamRequestCard,
} from "../types/growth";
import { responseErrorMessage } from "./errors";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });

  if (!response.ok) {
    throw new Error(await responseErrorMessage(response));
  }

  return response.json() as Promise<T>;
}

function authHeaders(token?: string): HeadersInit {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export function fetchGrowthProfile(
  studentId = "student_001",
  token?: string,
): Promise<GrowthProfile> {
  return requestJson<GrowthProfile>(`/students/${studentId}/profile`, {
    headers: authHeaders(token),
  });
}

export function upsertBasicProfile(
  studentId = "student_001",
  payload: BasicProfilePayload,
  token?: string,
): Promise<GrowthProfile> {
  return requestJson<GrowthProfile>(`/students/${studentId}/profile`, {
    method: "PUT",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
}

export function addProfileEvidence(
  studentId = "student_001",
  token?: string,
): Promise<ProfileEvidence> {
  return requestJson<ProfileEvidence>(`/students/${studentId}/profile/evidence`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({
      dimension: "工程实践",
      source_type: "student_self_report",
      source_title: "学生补充自评",
      evidence_text: "补充了 Flask 项目测试截图和 README 运行说明。",
      confidence: 0.42,
    }),
  });
}

export function runProfileInterview(
  studentId: string,
  message: string,
  history: ProfileInterviewMessage[],
  token?: string,
): Promise<ProfileInterviewSuggestion> {
  return requestJson<ProfileInterviewSuggestion>(`/students/${studentId}/profile/interview`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ message, history }),
  });
}

export function confirmProfileInterview(
  studentId: string,
  interviewId: string,
  accepted: boolean,
  token?: string,
): Promise<ProfileInterviewConfirmResponse> {
  return requestJson<ProfileInterviewConfirmResponse>(
    `/students/${studentId}/profile/interview/${interviewId}/confirm`,
    {
      method: "POST",
      headers: authHeaders(token),
      body: JSON.stringify({ accepted }),
    },
  );
}

export function generateLearningPlan(
  studentId = "student_001",
  token?: string,
): Promise<LearningPlan> {
  return requestJson<LearningPlan>("/plans/generate", {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({
      student_id: studentId,
      goal: "三个月内完成 AI 应用开发作品原型并准备校级双创项目",
      weeks: 8,
    }),
  });
}

export function fetchLearningPlans(
  studentId = "student_001",
  token?: string,
): Promise<LearningPlanListResponse> {
  return requestJson<LearningPlanListResponse>(`/students/${studentId}/plans`, {
    headers: authHeaders(token),
  });
}

export function reviseLearningPlan(
  planId: string,
  feedback: string,
  studentId = "student_001",
  token?: string,
): Promise<LearningPlan> {
  return requestJson<LearningPlan>(`/plans/${planId}/revise`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({
      student_id: studentId,
      feedback,
      weeks: feedback.includes("时间不足") ? 4 : 8,
      weekly_hours: feedback.includes("时间不足") ? 3 : 8,
    }),
  });
}

export function recommendCompetitions(
  studentId = "student_001",
  token?: string,
): Promise<CompetitionRecommendResponse> {
  return requestJson<CompetitionRecommendResponse>("/competitions/recommend", {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({
      student_id: studentId,
      target: "AI 应用开发与软件项目实践",
      available_weeks: 8,
    }),
  });
}

export function fetchCompetitionCatalog(): Promise<CompetitionCatalogResponse> {
  return requestJson<CompetitionCatalogResponse>("/competitions");
}

export function generateCompetitionPreparationPlan(
  studentId = "student_001",
  token?: string,
): Promise<CompetitionPreparationPlan> {
  return requestJson<CompetitionPreparationPlan>("/competitions/preparation-plan", {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({
      student_id: studentId,
      competition_name: "中国大学生计算机设计大赛",
      weeks: 4,
      weekly_hours: 8,
    }),
  });
}

export function screenTeacherCandidates(
  token = "demo-token-teacher_001",
): Promise<TeacherCandidateScreenResponse> {
  return requestJson<TeacherCandidateScreenResponse>("/teacher/candidate-screening", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      target_name: "中国大学生计算机设计大赛",
      target_type: "competition",
      target_abilities: ["工程实践", "AI 与数据能力", "协作表达"],
      class_id: "class_cs_2024_01",
      min_score: 60,
    }),
  });
}

export function recommendTeam(
  studentId = "student_001",
  token?: string,
): Promise<TeamRecommendResponse> {
  return requestJson<TeamRecommendResponse>("/teams/recommend", {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({
      student_id: studentId,
      project_goal: "做一个项目代码分析与学情诊断作品",
    }),
  });
}

export function createTeamRequest(
  studentId = "student_001",
  token?: string,
): Promise<TeamRequestCard> {
  return requestJson<TeamRequestCard>("/teams/requests", {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({
      student_id: studentId,
      competition_name: "中国大学生计算机设计大赛",
      project_direction: "AI 应用开发与教学智能体",
      missing_roles: ["前端与交互", "算法与评测"],
      expected_skills: ["React", "RAG", "测试评测"],
      weekly_hours: 8,
      communication: "每周一次线上同步，平时使用项目文档和任务看板沟通",
      team_status_enabled: true,
    }),
  });
}

export function fetchTeamPoolStatus(
  studentId = "student_001",
  token?: string,
): Promise<TeamPoolStatus> {
  return requestJson<TeamPoolStatus>(`/students/${studentId}/team-status`, {
    headers: authHeaders(token),
  });
}

export function updateTeamPoolStatus(
  studentId = "student_001",
  enabled: boolean,
  token?: string,
): Promise<TeamPoolStatus> {
  return requestJson<TeamPoolStatus>(`/students/${studentId}/team-status`, {
    method: "PATCH",
    headers: authHeaders(token),
    body: JSON.stringify({
      team_status_enabled: enabled,
      contact_visible: false,
    }),
  });
}
