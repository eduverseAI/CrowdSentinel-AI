export type VideoAnalysisStatus =
  | "queued"
  | "processing"
  | "completed"
  | "failed";

export interface VideoAnalysisSummary {
  video_duration_seconds: number;
  sampled_frames: number;
  maximum_observed_count: number;
  average_observed_count: number;
  average_detection_confidence: number | null;
  processing_duration_seconds: number;
  model_name: string;
  model_license: string;
}


export interface VideoPersonDetection {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  confidence: number;
}


export interface VideoFrameAnalysis {
  timestamp_seconds: number;
  person_count: number;
  mean_detection_confidence: number | null;
  detections: VideoPersonDetection[];
}


export interface ExperimentalSpatialConcentrationResult {
  label: string;
  disclaimer: string;
  relative_concentration: number[][];
  peak_cell: [number, number] | null;
  total_frames_analyzed: number;
  frames_with_detections: number;
  frames_used_for_averaging: number;
}


export type ExperimentalAnalysisStatus =
  | "not_requested"
  | "completed"
  | "insufficient_frames"
  | "failed";

export type ExperimentalFailureCode =
  | "video_open_failed"
  | "insufficient_frames"
  | "seek_failed"
  | "optical_flow_error"
  | "invalid_metadata"
  | "unexpected_error";

export interface FlowPairResult {
  timestamp_seconds: number;
  mean_magnitude: number;
  magnitude_grid: number[][];
  directional_entropy: number;
  dominant_direction_deg: number | null;
  valid_pixels: number;
  total_pixels: number;
}

export interface ExperimentalAbnormalFlowResult {
  label: string;
  disclaimer: string;
  status: "not_requested" | "completed" | "insufficient_frames" | "failed";
  failure_code:
    | "video_open_failed"
    | "insufficient_frames"
    | "seek_failed"
    | "optical_flow_error"
    | "invalid_metadata"
    | "unexpected_error"
    | null;
  error_message: string | null;
  pairs_analyzed: number | null;
  mean_magnitude: number | null;
  magnitude_grid: number[][] | null;
  mean_directional_entropy: number | null;
  dominant_direction_deg: number | null;
  temporal_magnitude_variation: number | null;
  temporal_entropy_variation: number | null;
  analysis_width: number | null;
  analysis_height: number | null;
  effective_pairs_per_second: number | null;
  processing_duration_seconds: number | null;
  per_pair_results: FlowPairResult[];
}

export interface VideoAnalysisResult {
  summary: VideoAnalysisSummary;
  frames: VideoFrameAnalysis[];
  experimental_spatial_concentration: ExperimentalSpatialConcentrationResult | null;
  experimental_abnormal_flow: ExperimentalAbnormalFlowResult | null;
}


export interface VolunteerSpatialConcentrationSummary {
  label: string;
  disclaimer: string;
  highest_percentage: number | null;
  second_highest_percentage: number | null;
  third_highest_percentage: number | null;
}

export interface SharedVideoAnalysisSnapshot extends VideoAnalysisResult {
  origin: "generic_video_analysis";
  analysis_time: string;
  volunteer_spatial_concentration: VolunteerSpatialConcentrationSummary | null;
}


export interface VideoAnalysisJob {
  job_id: string;
  filename: string;
  status: VideoAnalysisStatus;
  progress_percent: number;
  created_at: string;
  updated_at: string;
  duration_seconds: number;
  error: string | null;
  summary: VideoAnalysisSummary | null;
  enable_abnormal_flow?: boolean;
}

export type PublicCrowdStatusStatus =
  | "NOT_ASSESSED"
  | "PENDING_REVIEW"
  | "APPROVED"
  | "REJECTED"
  | "WITHDRAWN";

export interface PublicCrowdStatus {
  id: string;
  venue_id: string;
  video_job_id: string;
  crowd_count: number;
  crowd_density_per_m2: number | null;
  unusual_movement_status: PublicCrowdStatusStatus;
  pathway_area_m2: number | null;
  pathway_width_m: number | null;
  committee_user_id: string;
  approved_at: string | null;
  expires_at: string | null;
  superseded_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface PublicCrowdStatusCreate {
  video_job_id: string;
  crowd_count: number;
  crowd_density_per_m2: number | null;
  unusual_movement_status: PublicCrowdStatusStatus;
  pathway_area_m2: number | null;
  pathway_width_m: number | null;
  expires_at: string | null;
}

export interface PublicCrowdStatusApproval {
  action: "approve" | "reject" | "withdraw" | "submit_for_review" | "update";
  video_job_id: string;
  crowd_count?: number | null;
  crowd_density_per_m2?: number | null;
  unusual_movement_status?: PublicCrowdStatusStatus | null;
  pathway_area_m2?: number | null;
  pathway_width_m?: number | null;
  expires_at?: string | null;
  review_notes?: string | null;
}

export interface PublicCrowdStatusResponse {
  crowd_count: number | null;
  crowd_density_per_m2: number | null;
  unusual_movement_status: PublicCrowdStatusStatus | null;
  pathway_area_m2: number | null;
  pathway_width_m: number | null;
  disclaimer: string;
}

// Public Help Centre (Phase 4E)
export type HelpErrorCategory =
  | "location_unsupported"
  | "auth_error"
  | "model_unavailable"
  | "rate_limited"
  | "client_rate_limited"
  | "timeout"
  | "provider_unavailable"
  | "invalid_request"
  | "unconfigured"
  | "network_error"
  | "unknown";

export interface HelpChatRequest {
  message: string;
  conversation_history?: { role: string; content: string }[];
}

export interface HelpChatResponse {
  response: string;
  source: "gemini" | "faq_fallback";
  faq_matched?: boolean;
}

export interface HelpFAQEntry {
  question: string;
  answer: string;
}

export interface HelpFAQResponse {
  faqs: HelpFAQEntry[];
}

// Environmental Risk Intelligence (Phase 5B)
export interface WeatherForecastDay {
  date: string;
  max_temp_c: number | null;
  min_temp_c: number | null;
  avg_temp_c: number | null;
  total_precip_mm: number | null;
  chance_of_rain: number | null;
  max_wind_kph: number | null;
  avg_humidity: number | null;
  uv_index: number | null;
  condition_text: string | null;
  condition_code: number | null;
  condition_icon_url: string | null;
}

export interface EnvironmentalWeatherResponse {
  venue_id: string;
  venue_name: string;
  coordinates: { latitude: number; longitude: number };
  current_conditions: {
    temperature_celsius: number;
    apparent_temperature_celsius: number | null;
    precipitation_mm: number;
    precipitation_probability: number | null;
    wind_speed_kmh: number;
    wind_gusts_kmh: number | null;
    wind_direction_degrees: number | null;
    wind_direction_compass?: string | null;
    humidity_percent?: number | null;
    cloud_cover_percent?: number | null;
    visibility_km?: number | null;
    uv_index?: number | null;
    condition_icon_url?: string | null;
    weather_code: number;
    weather_description: string;
    observation_time: string;
  } | null;
  forecast_available: boolean;
  forecast_days?: WeatherForecastDay[];
  data_source: string;
  last_update: string | null;
  observed_at?: string | null;
  fetched_at?: string | null;
  is_stale?: boolean;
  provider_status?: string;
  data_freshness: "fresh" | "stale" | "unavailable";
  error: string | null;
  active_advisories: EnvironmentalAdvisory[];
  indicators?: EnvironmentalIndicator[];
  verified_observations?: EnvironmentalVerifiedReport[];
}

export interface EnvironmentalAdvisory {
  id: string;
  venue_id: string;
  title: string;
  description: string;
  concern_category: string;
  location_area: string | null;
  recommended_precautions: string;
  status: "active" | "withdrawn" | "expired";
  created_at: string;
  updated_at: string;
  expires_at: string | null;
  created_by: string;
}

export interface EnvironmentalAdvisoryCreate {
  title: string;
  description: string;
  concern_category: string;
  location_area?: string;
  recommended_precautions: string;
  expires_at?: string;
}

export interface EnvironmentalAdvisoryUpdate {
  title?: string | null;
  description?: string | null;
  concern_category?: string | null;
  location_area?: string | null;
  recommended_precautions?: string | null;
  status?: "active" | "withdrawn" | "expired" | null;
  expires_at?: string | null;
}

export interface EnvironmentalAssessmentResponse {
  venue_id: string;
  venue_name: string;
  assessment_time: string;
  data_source: string;
  weather_freshness: "fresh" | "stale" | "unavailable";
  indicators: EnvironmentalIndicator[];
  verified_observations: EnvironmentalVerifiedReport[];
}

export interface EnvironmentalIndicator {
  concern_type: string;
  title: string;
  description: string;
  precaution: string;
  severity: "info" | "advisory" | "caution";
  source: "weather_observation" | "manual_report";
  details: Record<string, unknown>;
}

export interface EnvironmentalVerifiedReport {
  id: string;
  venue_id: string;
  category: string;
  location_area: string | null;
  description: string;
  status: string;
  created_at: string;
  internal_notes: string | null;
  resolution_info: string | null;
}

export interface EnvironmentalReport {
  id: string;
  venue_id: string;
  category: string;
  location_area: string | null;
  description: string;
  image_url: string | null;
  contact_info: string | null;
  status: string;
  created_at: string;
  updated_at: string | null;
  submission_count: number;
  internal_notes: string | null;
  resolution_info: string | null;
}

// Public Feedback (Phase 4D)
export interface PublicFeedbackCreate {
  venue_id: string;
  category: string;
  location_area?: string | null;
  description: string;
  image_basename?: string | null;
  contact_info?: string | null;
}

export interface PublicFeedbackResponse {
  id: string;
  venue_id: string;
  category: string;
  location_area: string | null;
  description: string;
  image_url: string | null;
  contact_info: string | null;
  status: string;
  created_at: string;
  submission_count: number;
}

export interface PublicFeedbackUpdate {
  status: string;
  internal_notes?: string | null;
  resolution_info?: string | null;
}

export interface PublicFeedbackReport {
  id: string;
  venue_id: string;
  category: string;
  location_area: string | null;
  description: string;
  image_url: string | null;
  contact_info: string | null;
  status: string;
  created_at: string;
  updated_at: string | null;
  submission_count: number;
  internal_notes: string | null;
  resolution_info: string | null;
}