import {apiRequest} from "./client";
export interface AnalyticsMetric {total:number;by_status:Record<string,number>;latest_record_at:string|null;}
export interface AnalyticsOverview {metric_version:string;as_of:string;scope:{type:"all"|"constituencies";constituency_ids:string[]|null};metrics:Partial<Record<"grievances"|"office_tasks"|"development_works"|"issues"|"news_items",AnalyticsMetric>>;sources:string[];note:string;}
export const analyticsApi={overview(constituencyId?:string){return apiRequest<AnalyticsOverview>("/api/v1/analytics/overview",{query:{constituency_id:constituencyId}});}};
