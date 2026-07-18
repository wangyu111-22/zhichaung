export type LearningResourceGeneratePayload = {
  course_name: string;
  topic: string;
  learning_goal: string;
  preferred_style: string;
  difficulty: string;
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
  bundle_id: string;
  student_id: string;
  course_name: string;
  topic: string;
  learning_goal: string;
  personalization_basis: string[];
  agent_trace: ResourceAgentTrace[];
  resources: GeneratedLearningResource[];
  safety_review: {
    passed: boolean;
    checks: string[];
    warnings: string[];
  };
  generation_provider: string;
  fallback_reason?: string | null;
  generation_status: string;
  ai_generated: boolean;
};

export type LearningResourceFeedbackResponse = {
  interaction_id: string;
  student_id: string;
  resource_id: string;
  action: string;
  updated_dimensions: string[];
  next_recommendation: string;
};
