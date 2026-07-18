export type CapabilityDimension = {
  dimension: string;
  score: number;
  confidence: number;
  summary: string;
  evidence: string[];
  evidence_items: ProfileEvidence[];
};

export type ProfileEvidence = {
  evidence_id: string;
  dimension: string;
  source_type: string;
  source_title: string;
  evidence_text: string;
  confidence: number;
  created_at: string;
};

export type GrowthProfile = {
  student_id: string;
  student_name: string;
  target_path: string;
  generated_at: string;
  profile_summary?: BasicProfileSummary | null;
  dimensions: CapabilityDimension[];
  strengths: string[];
  risks: string[];
  next_actions: string[];
  ai_generated: boolean;
};

export type BasicProfileSummary = {
  grade: string;
  major: string;
  course_foundation: string[];
  target_direction: string;
  weekly_hours: number;
  skill_tags: string[];
  project_experiences: string[];
  competition_experiences: string[];
  github_url?: string | null;
  completion_minutes_estimate: number;
};

export type BasicProfilePayload = {
  student_name: string;
  grade: string;
  major: string;
  course_foundation: string[];
  target_direction: string;
  weekly_hours: number;
  skill_tags: string[];
  project_experiences: string[];
  competition_experiences: string[];
  github_url?: string | null;
};

export type ProfileInterviewMessage = {
  role: "user" | "assistant";
  content: string;
};

export type ProfileInterviewSuggestion = {
  interview_id: string;
  student_id: string;
  assistant_message: string;
  proposed_profile: BasicProfilePayload;
  changed_fields: string[];
  evidence_suggestions: Array<{
    dimension: string;
    evidence_text: string;
    confidence: number;
  }>;
  extraction_provider: string;
  needs_confirmation: boolean;
};

export type ProfileInterviewConfirmResponse = {
  interview_id: string;
  status: string;
  accepted_evidence_count: number;
  profile: GrowthProfile;
};

export type PlanTask = {
  week: number;
  title: string;
  outcome: string;
  resources: string[];
};

export type LearningPlan = {
  plan_id: string;
  student_id: string;
  goal: string;
  weeks: number;
  overview: string;
  basis: string[];
  revision_note?: string | null;
  tasks: PlanTask[];
  checkpoints: string[];
  ai_generated: boolean;
};

export type LearningPlanListResponse = {
  student_id: string;
  total: number;
  plans: LearningPlan[];
};

export type CompetitionRecommendation = {
  name: string;
  category: string;
  match_score: number;
  reason: string;
  fit_reasons: string[];
  gap_abilities: string[];
  preparation: string[];
  risk: string;
};

export type CompetitionInfo = {
  competition_id: string;
  name: string;
  organizer: string;
  category: string;
  tracks: string[];
  registration_time: string;
  participant_requirements: string;
  work_requirements: string;
  official_url: string;
  updated_at: string;
  source_note: string;
};

export type CompetitionCatalogResponse = {
  total: number;
  updated_at: string;
  competitions: CompetitionInfo[];
};

export type CompetitionRecommendResponse = {
  student_id: string;
  target: string;
  recommendations: CompetitionRecommendation[];
  ai_generated: boolean;
};

export type CompetitionPreparationMilestone = {
  week: number;
  focus: string;
  tasks: string[];
  deliverable: string;
  official_basis: string;
};

export type CompetitionPreparationPlan = {
  plan_id: string;
  student_id: string;
  competition_name: string;
  weeks: number;
  registration_time: string;
  official_url: string;
  overview: string;
  milestones: CompetitionPreparationMilestone[];
  citations: string[];
  risk: string;
  ai_generated: boolean;
};

export type TeacherCandidate = {
  student_id: string;
  student_name: string;
  tier: string;
  match_score: number;
  matched_abilities: string[];
  match_reason: string;
  gap_reminders: string[];
  evidence: string[];
};

export type TeacherCandidateScreenResponse = {
  target_name: string;
  target_type: string;
  class_id: string;
  generated_at: string;
  source_note: string;
  candidates: TeacherCandidate[];
  ai_generated: boolean;
};

export type TeamCandidate = {
  student_id: string;
  name: string;
  role: string;
  match_score: number;
  complement: string;
  evidence: string[];
  skill_complement_graph: string[];
  suggested_questions: string[];
};

export type TeamRecommendResponse = {
  requester_id: string;
  project_goal: string;
  candidates: TeamCandidate[];
  collaboration_tips: string[];
  ai_generated: boolean;
};

export type TeamRequestCard = {
  team_request_id: string;
  student_id: string;
  competition_name: string;
  project_direction: string;
  missing_roles: string[];
  expected_skills: string[];
  weekly_hours: number;
  communication: string;
  team_status_enabled: boolean;
  contact_visible: boolean;
  status: string;
  created_at: string;
};

export type TeamPoolStatus = {
  student_id: string;
  team_status_enabled: boolean;
  contact_visible: boolean;
  visibility_note: string;
};
