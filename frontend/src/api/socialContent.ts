import { apiRequest } from "./client";
export type ContentStatus="draft"|"in_review"|"approved"|"rejected"|"withdrawn";
export type ContentType="post"|"story"|"reel"|"carousel"|"video_script"|"press_note";
export type ContentPlatform="facebook"|"instagram"|"x"|"youtube"|"whatsapp"|"print"|"generic";
export interface ContentDraft {id:string;title:string;content_type:ContentType;platform:ContentPlatform;language:"mr"|"hi"|"en";status:ContentStatus;constituency_id:string;created_by_id:string;current_version:number;approved_version:number|null;created_at:string;updated_at:string;}
export interface ContentVersion {id:string;draft_id:string;version:number;body:string;created_by_id:string;created_at:string;}
export interface ContentApproval {id:string;draft_id:string;version:number;decision:"approved"|"rejected";rationale:string;reviewed_by_id:string;reviewed_at:string;}
export const socialContentApi={
 list(){return apiRequest<ContentDraft[]>("/api/v1/content");},
 create(payload:{title:string;content_type:ContentType;platform:ContentPlatform;language:"mr"|"hi"|"en";constituency_id:string;body:string}){return apiRequest<ContentDraft>("/api/v1/content",{method:"POST",body:payload});},
 update(id:string,payload:{title?:string;body:string}){return apiRequest<ContentDraft>(`/api/v1/content/${encodeURIComponent(id)}`,{method:"PATCH",body:payload});},
 versions(id:string){return apiRequest<ContentVersion[]>(`/api/v1/content/${encodeURIComponent(id)}/versions`);},
 approvals(id:string){return apiRequest<ContentApproval[]>(`/api/v1/content/${encodeURIComponent(id)}/approvals`);},
 submit(id:string){return apiRequest<ContentDraft>(`/api/v1/content/${encodeURIComponent(id)}/submit`,{method:"POST"});},
 review(id:string,payload:{decision:"approved"|"rejected";rationale:string}){return apiRequest<ContentDraft>(`/api/v1/content/${encodeURIComponent(id)}/review`,{method:"POST",body:payload});},
};
