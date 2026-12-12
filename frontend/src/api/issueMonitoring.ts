import { apiRequest } from "./client";
import type { OfficeTask } from "./types";
export type IssueStatus = "new" | "triage" | "under_review" | "confirmed" | "action_required" | "monitoring" | "resolved" | "dismissed";
export type IssuePriority = "low" | "normal" | "high" | "critical";
export interface IssueRecord { id:string; title:string; description:string|null; issue_type:string; status:IssueStatus; priority:IssuePriority; classification:string; constituency_id:string; area_id:string|null; owner_department_id:string|null; created_by_id:string; updated_by_id:string; version:number; created_at:string; updated_at:string; }
export interface IssueObservation { id:string; issue_id:string; observation_kind:string; claim_text:string; assessment:string; source_type:string; source_record_id:string|null; created_by_id:string; reviewed_by_id:string|null; reviewed_at:string|null; review_reason_code:string|null; review_rationale:string|null; created_at:string; }
export interface IssueCreate { title:string; description?:string|null; issue_type?:string; priority?:IssuePriority; constituency_id:string; area_id?:string|null; owner_department_id?:string|null; classification?:"internal"; }
export interface IssueTransitionRequest { to_status:Exclude<IssueStatus,"new">; reason_code:string; rationale:string; expected_version:number; counter_evidence_reviewed?:boolean; }
export const issueMonitoringApi = {
 list(params:{constituency_id?:string;status?:IssueStatus;limit?:number;offset?:number}={}) { return apiRequest<IssueRecord[]>("/api/v1/issues",{query:params}); },
 get(id:string) { return apiRequest<IssueRecord>("/api/v1/issues/"+encodeURIComponent(id)); },
 create(payload:IssueCreate) { return apiRequest<IssueRecord>("/api/v1/issues",{method:"POST",body:payload}); },
 update(id:string,payload:Partial<Pick<IssueRecord,"title"|"description"|"issue_type"|"priority"|"owner_department_id">>) { return apiRequest<IssueRecord>("/api/v1/issues/"+encodeURIComponent(id),{method:"PATCH",body:payload}); },
 observations(id:string) { return apiRequest<IssueObservation[]>("/api/v1/issues/"+encodeURIComponent(id)+"/observations"); },
 addObservation(id:string,payload:{observation_kind:string;claim_text:string;source_type:"manual"}) { return apiRequest<IssueObservation>("/api/v1/issues/"+encodeURIComponent(id)+"/observations",{method:"POST",body:payload}); },
 reviewObservation(id:string,observationId:string,payload:{assessment:"corroborates"|"contradicts"|"context_only"|"unsubstantiated"|"withdrawn";reason_code:string;rationale:string}) { return apiRequest<IssueObservation>("/api/v1/issues/"+encodeURIComponent(id)+"/observations/"+encodeURIComponent(observationId)+"/review",{method:"POST",body:payload}); },
 tasks(id:string) { return apiRequest<OfficeTask[]>("/api/v1/issues/"+encodeURIComponent(id)+"/tasks"); },
 linkTask(id:string,taskId:string) { return apiRequest<OfficeTask>("/api/v1/issues/"+encodeURIComponent(id)+"/tasks",{method:"POST",body:{task_id:taskId}}); },
 history(id:string) { return apiRequest<unknown[]>("/api/v1/issues/"+encodeURIComponent(id)+"/history"); },
 transition(id:string,payload:IssueTransitionRequest) { return apiRequest<IssueRecord>("/api/v1/issues/"+encodeURIComponent(id)+"/transition",{method:"POST",body:payload}); },
};
