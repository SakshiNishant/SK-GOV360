import { apiRequest } from "./client";
import type { AIAssistantRequest, AIAssistantResponse, Language } from "./types";
export interface AISituationSource {ref:string;id:string;headline:string;url:string;published_at:string|null;}
export interface AISituationAnalysisResponse extends AIAssistantResponse {sources:AISituationSource[];advisory_only:true;}

export const aiApi = {
  situationAnalysis(payload:{news_item_ids:string[];language:Language;max_output_tokens?:number}):Promise<AISituationAnalysisResponse>{
    return apiRequest<AISituationAnalysisResponse>("/api/v1/ai/situation-analysis",{method:"POST",body:payload,timeoutMs:60000});
  },
  assistant(payload: AIAssistantRequest): Promise<AIAssistantResponse> {
    return apiRequest<AIAssistantResponse>("/api/v1/ai/assistant", {
      method: "POST",
      body: payload,
      timeoutMs: 45000,
    });
  },
};
