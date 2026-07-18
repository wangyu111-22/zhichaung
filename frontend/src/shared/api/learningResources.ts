import type {
  LearningResourceBundle,
  LearningResourceFeedbackResponse,
  LearningResourceGeneratePayload,
} from "../types/learningResources";
import { responseErrorMessage } from "./errors";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api";

export async function generateLearningResources(
  studentId: string,
  payload: LearningResourceGeneratePayload,
  token?: string,
): Promise<LearningResourceBundle> {
  const response = await fetch(`${apiBaseUrl}/learning-resources/generate`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ student_id: studentId, ...payload }),
  });

  if (!response.ok) {
    throw new Error(await responseErrorMessage(response));
  }
  return response.json() as Promise<LearningResourceBundle>;
}

export async function submitLearningResourceFeedback(
  studentId: string,
  bundleId: string,
  resourceId: string,
  token?: string,
  correctRate?: number,
): Promise<LearningResourceFeedbackResponse> {
  const response = await fetch(`${apiBaseUrl}/learning-resources/feedback`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      student_id: studentId,
      bundle_id: bundleId,
      resource_id: resourceId,
      action: correctRate === undefined ? "completed" : "exercise_submitted",
      correct_rate: correctRate,
      rating: 4,
    }),
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response));
  }
  return response.json() as Promise<LearningResourceFeedbackResponse>;
}
