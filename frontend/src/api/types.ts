export type Language = "mr" | "hi" | "en";

export interface LoginRequest {
  identity: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface AuthUserSummary {
  id: string;
  full_name: string;
  username: string;
  email: string | null;
  mobile: string | null;
  is_active: boolean;
  is_super_admin: boolean;
}

export interface AuthMeResponse {
  system: string;
  user: AuthUserSummary;
  roles: string[];
  permissions: string[];
  scope_assignments_enabled: boolean;
}

export interface DashboardMeResponse {
  system: string;
  message: string;
  user: {
    id: string;
    full_name: string;
    username: string;
    is_super_admin: boolean;
  };
}

export interface HealthResponse {
  system: string;
  status: string;
  environment: string;
}

export interface DatabaseHealthResponse {
  database: string;
  status: string;
}

export interface Constituency {
  id: string;
  name: string;
  code: string;
  district: string;
  state: string;
  description: string | null;
  is_active: boolean;
}

export interface ConstituencyCreate {
  name: string;
  code: string;
  district: string;
  state: string;
  description?: string | null;
}

export interface ConstituencyUpdate {
  name?: string;
  district?: string;
  state?: string;
  description?: string | null;
  is_active?: boolean;
}

export type AreaType =
  | "village"
  | "gram_panchayat"
  | "municipal_council"
  | "ward"
  | "other";

export interface Area {
  id: string;
  constituency_id: string;
  name: string;
  code: string;
  area_type: AreaType;
  parent_id: string | null;
  is_active: boolean;
}

export interface AreaCreate {
  constituency_id: string;
  name: string;
  code: string;
  area_type: AreaType;
  parent_id?: string | null;
}

export interface Department {
  id: string;
  code: string;
  name_en: string;
  name_mr: string | null;
  name_hi: string | null;
  department_type: string;
  parent_id: string | null;
  description: string | null;
  is_active: boolean;
}

export interface DepartmentCreate {
  code: string;
  name_en: string;
  name_mr?: string | null;
  name_hi?: string | null;
  department_type: string;
  parent_id?: string | null;
  description?: string | null;
}

export interface DepartmentUpdate {
  name_en?: string;
  name_mr?: string | null;
  name_hi?: string | null;
  department_type?: string;
  parent_id?: string | null;
  description?: string | null;
  is_active?: boolean;
}

export interface DepartmentOffice {
  id: string;
  department_id: string;
  constituency_id: string;
  area_id: string | null;
  name_en: string;
  name_mr: string | null;
  name_hi: string | null;
  address: string | null;
  public_phone: string | null;
  public_email: string | null;
  is_active: boolean;
}

export interface DepartmentOfficeCreate {
  department_id: string;
  constituency_id: string;
  area_id?: string | null;
  name_en: string;
  name_mr?: string | null;
  name_hi?: string | null;
  address?: string | null;
  public_phone?: string | null;
  public_email?: string | null;
}

export interface DepartmentOfficeUpdate {
  name_en?: string;
  name_mr?: string | null;
  name_hi?: string | null;
  address?: string | null;
  public_phone?: string | null;
  public_email?: string | null;
  is_active?: boolean;
}

export type GrievanceStatus =
  | "submitted"
  | "triaged"
  | "in_progress"
  | "waiting_on_department"
  | "resolved"
  | "closed"
  | "rejected";

export type PriorityLevel = "low" | "normal" | "high" | "urgent";

export type GrievanceChannel =
  | "office"
  | "phone"
  | "email"
  | "whatsapp"
  | "web"
  | "other";

export interface Grievance {
  id: string;
  reference_code: string;
  constituency_id: string;
  area_id: string | null;
  department_id: string | null;
  assigned_to_id: string | null;
  created_by_id: string;
  category: string;
  priority: PriorityLevel;
  status: GrievanceStatus;
  language: Language;
  channel: GrievanceChannel;
  created_at: string;
  updated_at: string;
  assigned_at: string | null;
  resolved_at: string | null;
}

export interface GrievanceCreate {
  constituency_id: string;
  area_id?: string | null;
  department_id?: string | null;
  assigned_to_id?: string | null;
  category: string;
  priority: PriorityLevel;
  language: Language;
  channel: GrievanceChannel;
  citizen_name: string;
  citizen_mobile?: string | null;
  citizen_email?: string | null;
  subject: string;
  description: string;
}

export interface GrievanceUpdate {
  status?: Exclude<GrievanceStatus, "submitted">;
  priority?: PriorityLevel;
  department_id?: string | null;
  assigned_to_id?: string | null;
  resolution_summary?: string | null;
}

export interface GrievanceContact {
  citizen_name: string;
  citizen_mobile: string | null;
  citizen_email: string | null;
}

export interface GrievanceContent {
  subject: string;
  description: string;
  resolution_summary: string | null;
}

export type OfficeTaskStatus =
  | "open"
  | "in_progress"
  | "blocked"
  | "completed"
  | "closed"
  | "cancelled";

export interface OfficeTask {
  id: string;
  title: string;
  description: string | null;
  constituency_id: string;
  area_id: string | null;
  department_id: string | null;
  office_id: string | null;
  assigned_to_id: string | null;
  created_by_id: string;
  priority: PriorityLevel;
  status: OfficeTaskStatus;
  due_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface OfficeTaskCreate {
  title: string;
  description?: string | null;
  constituency_id: string;
  area_id?: string | null;
  department_id?: string | null;
  office_id?: string | null;
  assigned_to_id?: string | null;
  priority: PriorityLevel;
  due_at?: string | null;
}

export interface OfficeTaskUpdate {
  title?: string;
  description?: string | null;
  assigned_to_id?: string | null;
  priority?: PriorityLevel;
  status?: OfficeTaskStatus;
  due_at?: string | null;
}

export interface OfficeTaskHistory {
  id: string;
  task_id: string;
  actor_id: string;
  from_status: string | null;
  to_status: string;
  created_at: string;
}

export interface OfficeTaskAssignmentHistory {
  id: string;
  task_id: string;
  actor_id: string;
  from_user_id: string | null;
  to_user_id: string | null;
  created_at: string;
}

export interface OfficeTaskDocument {
  id: string;
  task_id: string;
  document_id: string;
  added_by_id: string;
  created_at: string;
}

export interface OfficeTaskGrievanceLink {
  id: string;
  task_id: string;
  grievance_id: string;
  added_by_id: string;
  created_at: string;
}

export interface OfficeTaskFollowUp {
  id: string;
  task_id: string;
  due_at: string;
  assigned_to_id: string | null;
  created_by_id: string;
  status: "open" | "completed" | "cancelled";
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export type WorkStatus =
  | "planned"
  | "in_progress"
  | "on_hold"
  | "completed"
  | "closed"
  | "cancelled";

export type MilestoneStatus =
  | "pending"
  | "in_progress"
  | "completed"
  | "skipped";

export interface DevelopmentWork {
  id: string;
  title: string;
  description: string | null;
  category: string;
  location_description: string | null;
  constituency_id: string;
  area_id: string | null;
  department_id: string | null;
  office_id: string | null;
  district: string;
  state: string;
  created_by_id: string;
  financial_year: string | null;
  estimated_cost: string | null;
  approved_budget: string | null;
  funding_source: string | null;
  start_date: string | null;
  expected_completion_date: string | null;
  actual_completion_date: string | null;
  status: WorkStatus;
  progress_percent: number;
  created_at: string;
  updated_at: string;
}

export interface DevelopmentWorkCreate {
  title: string;
  description?: string | null;
  category: string;
  location_description?: string | null;
  constituency_id: string;
  area_id?: string | null;
  department_id?: string | null;
  office_id?: string | null;
  financial_year?: string | null;
  estimated_cost?: string | null;
  approved_budget?: string | null;
  funding_source?: string | null;
  start_date?: string | null;
  expected_completion_date?: string | null;
}

export interface DevelopmentWorkUpdate {
  title?: string;
  description?: string | null;
  category?: string;
  location_description?: string | null;
  department_id?: string | null;
  office_id?: string | null;
  financial_year?: string | null;
  estimated_cost?: string | null;
  approved_budget?: string | null;
  funding_source?: string | null;
  start_date?: string | null;
  expected_completion_date?: string | null;
  actual_completion_date?: string | null;
  status?: WorkStatus;
  progress_percent?: number;
}

export interface WorkMilestone {
  id: string;
  work_id: string;
  title: string;
  description: string | null;
  due_date: string | null;
  status: MilestoneStatus;
  completed_at: string | null;
  created_by_id: string;
  created_at: string;
  updated_at: string;
}

export interface WorkMilestoneCreate {
  title: string;
  description?: string | null;
  due_date?: string | null;
}

export interface WorkMilestoneUpdate {
  title?: string;
  description?: string | null;
  due_date?: string | null;
  status?: MilestoneStatus;
}

export interface WorkStatusHistory {
  id: string;
  work_id: string;
  actor_id: string;
  from_status: string | null;
  to_status: string;
  created_at: string;
}

export interface WorkProgressHistory {
  id: string;
  work_id: string;
  actor_id: string;
  from_progress: number;
  to_progress: number;
  created_at: string;
}

export interface WorkDocumentLink {
  id: string;
  work_id: string;
  document_id: string;
  added_by_id: string;
  created_at: string;
}

export interface WorkTaskLink {
  id: string;
  work_id: string;
  task_id: string;
  linked_by_id: string;
  created_at: string;
}

export interface DocumentItem {
  id: string;
  title: string;
  description: string | null;
  category_id: string | null;
  language: string;
  status: string;
  created_by: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface DocumentVersionItem {
  id: string;
  document_id: string;
  version_number: number;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  sha256: string;
  processing_status: "pending" | "processing" | "completed" | "failed" | string;
  uploaded_by: string;
  created_at: string | null;
}

export interface DocumentListResponse {
  items: DocumentItem[];
  skip: number;
  limit: number;
}

export interface DocumentDetailResponse {
  document: DocumentItem;
  latest_version: DocumentVersionItem | null;
}

export interface DocumentVersionsResponse {
  document_id: string;
  items: DocumentVersionItem[];
}

export interface DocumentUploadResponse {
  message: string;
  document: DocumentItem;
  version: DocumentVersionItem;
}

export interface DocumentVersionUploadResponse {
  message: string;
  version: DocumentVersionItem;
}

export interface AIAssistantRequest {
  prompt: string;
  language: Language;
  max_output_tokens?: number;
}

export interface AIAssistantResponse {
  request_id: string;
  content: string;
  language: Language;
  provider: "openai" | "gemini" | "mock";
  input_tokens: number;
  output_tokens: number;
}

export interface UserRecord {
  id: string;
  full_name: string;
  username: string;
  email: string | null;
  mobile: string | null;
  is_active: boolean;
  is_super_admin: boolean;
  created_at: string;
}

export interface UserCreate {
  full_name: string;
  username: string;
  email?: string | null;
  mobile?: string | null;
  password: string;
  role_id: number;
}

export interface RoleRecord {
  id: number;
  name: string;
  description: string | null;
  is_system_role: boolean;
  created_at: string;
}

export interface PermissionRecord {
  id: number;
  code: string;
  description: string | null;
}

export interface RolePermissionsResponse {
  role_id: number;
  role_name: string;
  permissions: PermissionRecord[];
}

export type GeographyLevel = "constituency" | "district" | "state";
export type OrganizationLevel = "department" | "office";

export interface ScopeAssignment {
  id: string;
  user_id: string;
  geography_level: GeographyLevel | null;
  constituency_id: string | null;
  geography_name: string | null;
  organization_level: OrganizationLevel | null;
  department_id: string | null;
  office_id: string | null;
  reason: string;
  granted_by_id: string;
  updated_by_id: string | null;
  revoked_by_id: string | null;
  expires_at: string;
  revoked_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ScopeAssignmentCreate {
  geography_level?: GeographyLevel | null;
  constituency_id?: string | null;
  geography_name?: string | null;
  organization_level?: OrganizationLevel | null;
  department_id?: string | null;
  office_id?: string | null;
  expires_at: string;
  reason: string;
}

export interface AuditLogItem {
  id: number;
  user_id: string | null;
  username: string | null;
  full_name: string | null;
  action: string;
  module: string;
  record_id: string | null;
  description: string | null;
  ip_address: string | null;
  request_id: string | null;
  user_agent: string | null;
  actor_roles: string[] | null;
  created_at: string;
}

export interface AuditLogListResponse {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: AuditLogItem[];
}
