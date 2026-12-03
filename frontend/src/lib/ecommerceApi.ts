import axios from "axios";
import { API_URL } from "./api";

export type PlatformType =
  | "douyin"
  | "kuaishou"
  | "xiaohongshu"
  | "taobao"
  | "jd"
  | "generic"
  | "manual";

export type ScriptStyle =
  | "story_drama"
  | "custom"
  | "pain_point"
  | "feature_review"
  | "viral_recommend";

export type RenderStatus =
  | "idle"
  | "queued"
  | "generating_audio"
  | "generating_videos"
  | "composing"
  | "completed"
  | "failed";

export interface ProductSellingPoints {
  product_summary: string;
  core_functions: string[];
  advantages: string[];
  features: string[];
  target_audience: string;
  usage_scenarios: string[];
  pain_points: string[];
  suggested_hooks: string[];
}

export interface ThreeViewAsset {
  view_type: "sheet" | "front" | "side" | "back" | "detail";
  label: string;
  image_path: string;
  prompt: string;
  model_id: string;
  status: "pending" | "completed" | "failed";
  error?: string | null;
}

export interface StoryBeat {
  id: string;
  title: string;
  goal: string;
  emotion: string;
  product_role: string;
  duration_sec: number;
}

export interface StoryCharacter {
  id: string;
  name: string;
  role: string;
  persona: string;
  appearance: string;
  voice_id: string;
  ref_image_path?: string | null;
  model_id: string;
  status: "pending" | "completed" | "failed";
  error?: string | null;
}

export interface StoryScene {
  id: string;
  name: string;
  description: string;
  lighting_mood: string;
  ref_image_path?: string | null;
  model_id: string;
  status: "pending" | "completed" | "failed";
  error?: string | null;
}

export interface StoryBlueprint {
  genre: string;
  tone: string;
  visual_style: string;
  logline: string;
  product_integration: string;
  beats: StoryBeat[];
  characters: StoryCharacter[];
  scenes: StoryScene[];
  script_locked: boolean;
}

export interface EcommerceShot {
  index: number;
  beat_id?: string | null;
  stage: string;
  stage_label: string;
  title: string;
  scene_id?: string | null;
  character_ids: string[];
  speaker_id?: string | null;
  dialogue_type: "dialogue" | "voiceover" | "silent";
  narration: string;
  action_description: string;
  emotion: string;
  shot_size: string;
  visual_prompt: string;
  keyframe_prompt: string;
  camera_movement: string;
  overlay_headline: string;
  overlay_subtext: string;
  ref_image_paths: string[];
  keyframe_image_path?: string | null;
  keyframe_status: "pending" | "generating" | "completed" | "failed";
  keyframe_error?: string | null;
  duration_sec: number;
  compliance_warnings: string[];
  video_path?: string | null;
  audio_path?: string | null;
  status: "pending" | "generating" | "completed" | "failed";
  error?: string | null;
}

export interface EcommerceProject {
  id: string;
  created_at: string;
  updated_at: string;
  platform: PlatformType;
  source_url?: string | null;
  raw_share_text: string;
  title: string;
  price?: string | null;
  original_price?: string | null;
  brand?: string | null;
  category?: string | null;
  raw_detail_text: string;
  main_images: string[];
  detail_images: string[];
  parse_warning?: string | null;
  selling_points?: ProductSellingPoints | null;
  three_views: ThreeViewAsset[];
  story_blueprint?: StoryBlueprint | null;
  script_style: ScriptStyle;
  shots: EcommerceShot[];
  image_model: string;
  video_model: string;
  tts_voice: string;
  aspect_ratio: string;
  use_mock: boolean;
  render_status: RenderStatus;
  render_progress: number;
  render_message: string;
  render_error?: string | null;
  final_video_path?: string | null;
  jianying_draft_path?: string | null;
}

export interface PlatformAuthStatus {
  browser_available: boolean;
  browser_name?: string | null;
  profile_initialized: boolean;
  cookies_configured: {
    douyin: boolean;
    xiaohongshu: boolean;
    kuaishou: boolean;
  };
}

export interface CapabilitiesResponse {
  llm_configured: boolean;
  llm_provider: string;
  dashscope_configured: boolean;
  minimax_configured?: boolean;
  mulerouter_configured: boolean;
  kling_configured: boolean;
  vidu_configured: boolean;
  ffmpeg_available: boolean;
  ffmpeg_path?: string | null;
  recommended_image_model: string;
  recommended_video_model: string;
  recommended_tts_voice: string;
  available_image_models: { id: string; label: string; provider: string }[];
  available_video_models: { id: string; label: string; provider: string }[];
  available_tts_voices: { id: string; label: string; provider: string }[];
}

export function resolveEcommerceMediaUrl(path?: string | null): string {
  if (!path) return "";
  if (path.startsWith("http://") || path.startsWith("https://") || path.startsWith("data:")) {
    return path;
  }
  const normalized = path.replace(/^\/+/, "");
  if (normalized.startsWith("files/")) {
    return `${API_URL}/${normalized}`;
  }
  if (normalized.startsWith("output/")) {
    return `${API_URL}/files/${normalized.slice("output/".length)}`;
  }
  return `${API_URL}/files/${normalized}`;
}

const client = axios.create({
  baseURL: `${API_URL}/ecommerce`,
  timeout: 180000,
});

export const ecommerceApi = {
  async getCapabilities(): Promise<CapabilitiesResponse> {
    const res = await client.get<CapabilitiesResponse>("/capabilities");
    return res.data;
  },

  async saveMiniMaxConfig(apiKey: string, baseUrl?: string): Promise<{ status: string; message: string }> {
    const res = await axios.post<{ status: string; message: string }>(`${API_URL}/config/env`, {
      MINIMAX_API_KEY: apiKey.trim(),
      ...(baseUrl ? { MINIMAX_BASE_URL: baseUrl.trim() } : {}),
    });
    return res.data;
  },

  async getPlatformAuthStatus(): Promise<PlatformAuthStatus> {
    const res = await client.get<PlatformAuthStatus>("/platform-auth/status");
    return res.data;
  },

  async openPlatformLogin(platform: "douyin" | "xiaohongshu" | "kuaishou"): Promise<{ ok: boolean; message: string }> {
    const res = await client.post<{ ok: boolean; message: string }>("/platform-auth/open-login", { platform });
    return res.data;
  },

  async savePlatformCookie(platform: "douyin" | "xiaohongshu" | "kuaishou", cookie: string): Promise<PlatformAuthStatus> {
    const res = await client.post<PlatformAuthStatus>("/platform-auth/cookies", { platform, cookie });
    return res.data;
  },

  async reparseProject(projectId: string): Promise<EcommerceProject> {
    const res = await client.post<EcommerceProject>(`/projects/${projectId}/reparse`);
    return res.data;
  },

  async listProjects(): Promise<EcommerceProject[]> {
    const res = await client.get<EcommerceProject[]>("/projects");
    return res.data;
  },

  async getProject(projectId: string): Promise<EcommerceProject> {
    const res = await client.get<EcommerceProject>(`/projects/${projectId}`);
    return res.data;
  },

  async createFromLink(payload: {
    link_or_text: string;
    title?: string;
    price?: string;
    raw_detail_text?: string;
    use_mock?: boolean;
  }): Promise<EcommerceProject> {
    const res = await client.post<EcommerceProject>("/projects/from-link", payload);
    return res.data;
  },

  async updateProject(
    projectId: string,
    payload: Partial<
      Pick<
        EcommerceProject,
        | "title"
        | "price"
        | "raw_detail_text"
        | "selling_points"
        | "story_blueprint"
        | "image_model"
        | "video_model"
        | "tts_voice"
        | "use_mock"
      >
    >
  ): Promise<EcommerceProject> {
    const res = await client.patch<EcommerceProject>(`/projects/${projectId}`, payload);
    return res.data;
  },

  async uploadImage(projectId: string, file: File, kind: "main" | "detail"): Promise<EcommerceProject> {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("kind", kind);
    const res = await client.post<EcommerceProject>(`/projects/${projectId}/images`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return res.data;
  },

  async extractSellingPoints(projectId: string, useMock?: boolean): Promise<EcommerceProject> {
    const res = await client.post<EcommerceProject>(`/projects/${projectId}/extract`, {
      use_mock: useMock,
    });
    return res.data;
  },

  async generateThreeViews(
    projectId: string,
    payload: {
      image_model?: string;
      views?: ("sheet" | "front" | "side" | "back")[];
      custom_instruction?: string;
      use_mock?: boolean;
    }
  ): Promise<EcommerceProject> {
    const res = await client.post<EcommerceProject>(`/projects/${projectId}/three-views`, payload);
    return res.data;
  },

  async generateBlueprint(
    projectId: string,
    payload: {
      genre?: string;
      tone?: string;
      visual_style?: string;
      user_idea?: string;
      beat_count?: number;
      refine_instruction?: string;
      use_mock?: boolean;
    }
  ): Promise<EcommerceProject> {
    const res = await client.post<EcommerceProject>(`/projects/${projectId}/blueprint/ai-generate`, payload);
    return res.data;
  },

  async generateStoryAssets(
    projectId: string,
    payload: {
      image_model?: string;
      character_ids?: string[];
      scene_ids?: string[];
      use_mock?: boolean;
    }
  ): Promise<EcommerceProject> {
    const res = await client.post<EcommerceProject>(`/projects/${projectId}/blueprint/assets/generate`, payload);
    return res.data;
  },

  async generateScript(
    projectId: string,
    payload: {
      script_style: ScriptStyle;
      target_duration_sec?: number;
      extra_requirements?: string;
      use_mock?: boolean;
    }
  ): Promise<EcommerceProject> {
    const res = await client.post<EcommerceProject>(`/projects/${projectId}/script`, payload);
    return res.data;
  },

  async updateShots(
    projectId: string,
    shots: EcommerceShot[],
    scriptLocked?: boolean
  ): Promise<EcommerceProject> {
    const res = await client.put<EcommerceProject>(`/projects/${projectId}/shots`, {
      shots,
      script_locked: scriptLocked,
    });
    return res.data;
  },

  async rewriteShot(
    projectId: string,
    shotIndex: number,
    instruction: string,
    useMock?: boolean
  ): Promise<EcommerceProject> {
    const res = await client.post<EcommerceProject>(`/projects/${projectId}/shots/${shotIndex}/ai-rewrite`, {
      instruction,
      use_mock: useMock,
    });
    return res.data;
  },

  async generateShotKeyframes(
    projectId: string,
    payload: {
      image_model?: string;
      shot_indices?: number[];
      use_mock?: boolean;
    }
  ): Promise<EcommerceProject> {
    const res = await client.post<EcommerceProject>(`/projects/${projectId}/shots/keyframes`, payload);
    return res.data;
  },

  async startRender(
    projectId: string,
    payload: {
      video_model?: string;
      tts_voice?: string;
      aspect_ratio?: string;
      export_jianying_draft?: boolean;
      use_mock?: boolean;
    }
  ): Promise<EcommerceProject> {
    const res = await client.post<EcommerceProject>(`/projects/${projectId}/render`, payload);
    return res.data;
  },

  async getRenderStatus(projectId: string): Promise<{
    id: string;
    render_status: RenderStatus;
    render_progress: number;
    render_message: string;
    render_error?: string | null;
    final_video_path?: string | null;
    jianying_draft_path?: string | null;
    shots: EcommerceShot[];
  }> {
    const res = await client.get(`/projects/${projectId}/render-status`);
    return res.data;
  },

  async deleteProject(projectId: string): Promise<void> {
    await client.delete(`/projects/${projectId}`);
  },
};
