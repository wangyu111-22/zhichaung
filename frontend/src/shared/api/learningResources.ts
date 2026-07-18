import type {
  LearningResourceBundle,
  LearningResourceBundleListResponse,
  LearningResourceFeedbackResponse,
  LearningResourceGeneratePayload,
  LearningResourceProgressEvent,
  LearningResourceReviewQueueResponse,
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

export async function generateLearningResourcesStream(
  studentId: string,
  payload: LearningResourceGeneratePayload,
  onEvent: (event: LearningResourceProgressEvent) => void,
  token?: string,
): Promise<LearningResourceBundle> {
  const response = await fetch(`${apiBaseUrl}/learning-resources/generate-stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ student_id: studentId, ...payload }),
  });
  if (!response.ok) throw new Error(await responseErrorMessage(response));
  if (!response.body) throw new Error("当前浏览器不支持流式响应");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completedBundle: LearningResourceBundle | null = null;
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const dataLine = block.split("\n").find((line) => line.startsWith("data: "));
      if (!dataLine) continue;
      const event = JSON.parse(dataLine.slice(6)) as LearningResourceProgressEvent;
      onEvent(event);
      if (event.type === "error") throw new Error(event.message);
      if (event.type === "completed" && event.bundle) completedBundle = event.bundle;
    }
    if (done) break;
  }
  if (!completedBundle) throw new Error("流式生成结束，但未收到完整资源包");
  return completedBundle;
}

export async function submitLearningResourceFeedback(
  studentId: string,
  bundleId: string,
  recordId: string,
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
      record_id: recordId,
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

export async function fetchLearningResourceBundles(
  studentId: string,
  token?: string,
): Promise<LearningResourceBundleListResponse> {
  const response = await fetch(`${apiBaseUrl}/learning-resources/students/${studentId}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) throw new Error(await responseErrorMessage(response));
  return response.json() as Promise<LearningResourceBundleListResponse>;
}

export async function submitLearningResourceForReview(
  studentId: string,
  recordId: string,
  token?: string,
): Promise<LearningResourceBundle> {
  const response = await fetch(
    `${apiBaseUrl}/learning-resources/records/${recordId}/submit-review`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ student_id: studentId }),
    },
  );
  if (!response.ok) throw new Error(await responseErrorMessage(response));
  return response.json() as Promise<LearningResourceBundle>;
}

export async function fetchLearningResourceReviewQueue(
  token?: string,
): Promise<LearningResourceReviewQueueResponse> {
  const response = await fetch(`${apiBaseUrl}/learning-resources/review-queue`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) throw new Error(await responseErrorMessage(response));
  return response.json() as Promise<LearningResourceReviewQueueResponse>;
}

export async function reviewLearningResourceBundle(
  studentId: string,
  recordId: string,
  decision: "approved" | "rejected",
  comment: string,
  token?: string,
): Promise<LearningResourceBundle> {
  const response = await fetch(`${apiBaseUrl}/learning-resources/records/${recordId}/review`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ student_id: studentId, decision, comment }),
  });
  if (!response.ok) throw new Error(await responseErrorMessage(response));
  return response.json() as Promise<LearningResourceBundle>;
}

export async function downloadLearningResourceAsset(
  recordId: string,
  format: "svg" | "pptx" | "mp3",
  token?: string,
): Promise<void> {
  const suffix = format === "svg"
    ? "mind-map.svg"
    : format === "pptx"
      ? "presentation.pptx"
      : "narration.mp3";
  const response = await fetch(
    `${apiBaseUrl}/learning-resources/records/${recordId}/export/${suffix}`,
    { headers: token ? { Authorization: `Bearer ${token}` } : {} },
  );
  if (!response.ok) throw new Error(await responseErrorMessage(response));
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = format === "svg"
    ? "个性化思维导图.svg"
    : format === "pptx"
      ? "个性化学习课件.pptx"
      : "个性化学习讲解.mp3";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
