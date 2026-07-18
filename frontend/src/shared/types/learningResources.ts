export type LearningResourceGeneratePayload = {
  course_name: string;
  topic: string;
  learning_goal: string;
  preferred_style: string;
  difficulty: string;
  plan_id?: string;
  plan_week?: number;
};

export type LearningResourceRecommendation = {
  student_id: string;
  recommended_difficulty: string;
  recommended_resource_types: string[];
  reason: string;
  based_on_interactions: number;
  recent_average_correct_rate?: number | null;
};

export type ResourceCitation = {
  title: string;
  source_type: string;
  path: string;
  snippet: string;
};

export type GeneratedLearningResource = {
  resource_id: string;
  resource_type: string;
  title: string;
  summary: string;
  content_markdown: string;
  difficulty: string;
  estimated_minutes: number;
  agent_name: string;
  citations: ResourceCitation[];
};

export type ResourceAgentTrace = {
  step: number;
  agent_name: string;
  role: string;
  status: string;
  output_summary: string;
};

export type LearningResourceBundle = {
  record_id: string;
  bundle_id: string;
  version: number;
  student_id: string;
  course_name: string;
  topic: string;
  learning_goal: string;
  path_binding?: {
    plan_id: string;
    plan_goal: string;
    week: number;
    task_title: string;
    task_outcome: string;
  } | null;
  recommendation?: LearningResourceRecommendation | null;
  personalization_basis: string[];
  agent_trace: ResourceAgentTrace[];
  resources: GeneratedLearningResource[];
  safety_review: {
    passed: boolean;
    checks: string[];
    warnings: string[];
    risk_level: "low" | "medium" | "high";
    findings: string[];
    redacted_count: number;
    policy_version: string;
  };
  model_usage: {
    call_count: number;
    successful_calls: number;
    failed_calls: number;
    duration_ms: number;
    estimated_input_tokens: number;
    estimated_output_tokens: number;
  };
  generation_provider: string;
  fallback_reason?: string | null;
  generation_status: string;
  ai_generated: boolean;
  generated_at?: string | null;
  review_status: "draft" | "pending_review" | "approved" | "rejected";
  teacher_review?: {
    reviewer_id: string;
    reviewer_name: string;
    decision: "approved" | "rejected";
    comment: string;
    reviewed_at: string;
  } | null;
};

export type LearningResourceBundleListResponse = {
  student_id: string;
  total: number;
  bundles: LearningResourceBundle[];
};

export type LearningResourceReviewQueueResponse = {
  total: number;
  bundles: LearningResourceBundle[];
};

export type LearningResourceProgressEvent = {
  type: string;
  message: string;
  progress: number;
  agent_name?: string | null;
  step?: number | null;
  attempt?: number | null;
  timestamp?: string;
  bundle?: LearningResourceBundle;
};

export type LearningResourceFeedbackResponse = {
  interaction_id: string;
  record_id: string;
  student_id: string;
  resource_id: string;
  action: string;
  updated_dimensions: string[];
  next_recommendation: string;
  recommendation: LearningResourceRecommendation;
};
