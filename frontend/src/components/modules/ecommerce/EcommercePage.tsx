"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import {
  Link2,
  Upload,
  Sparkles,
  Grid2x2,
  FileText,
  Film,
  Play,
  Download,
  Trash2,
  RefreshCw,
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Plus,
  Settings,
  Save,
  FolderOpen,
  LogIn,
  KeyRound,
  Clapperboard,
  Workflow,
  ListChecks,
} from "lucide-react";
import clsx from "clsx";
import {
  ecommerceApi,
  resolveEcommerceMediaUrl,
  type CapabilitiesResponse,
  type EcommerceProject,
  type PlatformAuthStatus,
  type ProductSellingPoints,
} from "@/lib/ecommerceApi";
import { toast } from "@/store/toastStore";
import StoryBlueprintPanel from "./StoryBlueprintPanel";
import StoryboardEditorPanel from "./StoryboardEditorPanel";
import EcommerceCanvasWorkspace from "./EcommerceCanvasWorkspace";

type StepId = 1 | 2 | 3 | 4 | 5;
type WorkspaceMode = "canvas" | "classic";

const PLATFORM_LABELS: Record<string, string> = {
  douyin: "抖音",
  kuaishou: "快手",
  xiaohongshu: "小红书",
  taobao: "淘宝/天猫",
  jd: "京东",
  generic: "网页链接",
  manual: "手动录入",
};

export default function EcommercePage() {
  const [capabilities, setCapabilities] = useState<CapabilitiesResponse | null>(null);
  const [platformAuth, setPlatformAuth] = useState<PlatformAuthStatus | null>(null);
  const [showCookiePanel, setShowCookiePanel] = useState(false);
  const [cookiePlatform, setCookiePlatform] = useState<"douyin" | "xiaohongshu" | "kuaishou">("douyin");
  const [cookieValue, setCookieValue] = useState("");
  const [projects, setProjects] = useState<EcommerceProject[]>([]);
  const [activeProject, setActiveProject] = useState<EcommerceProject | null>(null);
  const [step, setStep] = useState<StepId>(1);
  const [viewMode, setViewMode] = useState<WorkspaceMode>("canvas");

  // Step 1 form state (create from link)
  const [linkInput, setLinkInput] = useState("");
  const [titleInput, setTitleInput] = useState("");
  const [priceInput, setPriceInput] = useState("");
  const [detailInput, setDetailInput] = useState("");
  const [useMockMode, setUseMockMode] = useState(false);

  // Step 2 state
  const [imageModel, setImageModel] = useState("wan2.7-image");
  const [threeViewInstruction, setThreeViewInstruction] = useState("");
  const [editingPoints, setEditingPoints] = useState<ProductSellingPoints | null>(null);

  // Step 5 state
  const [videoModel, setVideoModel] = useState("wan2.7-video");
  const [ttsVoice, setTtsVoice] = useState("longanhuan");
  const [exportJianying, setExportJianying] = useState(true);

  // Loading indicators
  const [isCreating, setIsCreating] = useState(false);
  const [isReparsing, setIsReparsing] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isExtracting, setIsExtracting] = useState(false);
  const [isGeneratingViews, setIsGeneratingViews] = useState(false);
  const [regeneratingView, setRegeneratingView] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [isStartingRender, setIsStartingRender] = useState(false);

  const mainFileRef = useRef<HTMLInputElement>(null);
  const detailFileRef = useRef<HTMLInputElement>(null);

  const syncProjectIntoEditors = useCallback((proj: EcommerceProject) => {
    setActiveProject(proj);
    setEditingPoints(proj.selling_points || null);
    setImageModel(proj.image_model || "wan2.7-image");
    setVideoModel(proj.video_model || "wan2.7-video");
    setTtsVoice(proj.tts_voice || "longanhuan");
  }, []);

  const loadInitial = useCallback(async () => {
    try {
      const [caps, auth, list] = await Promise.all([
        ecommerceApi.getCapabilities(),
        ecommerceApi.getPlatformAuthStatus(),
        ecommerceApi.listProjects(),
      ]);
      setCapabilities(caps);
      setPlatformAuth(auth);
      setProjects(list);
      if (
        !caps.llm_configured &&
        !caps.dashscope_configured &&
        !caps.minimax_configured &&
        !caps.mulerouter_configured
      ) {
        setUseMockMode(true);
      } else {
        setUseMockMode(false);
      }
      if (list.length > 0 && !activeProject) {
        syncProjectIntoEditors(list[0]);
      }
    } catch (err) {
      console.error("Failed to initialize ecommerce workspace:", err);
      toast.error("加载带货工作台失败，请确认后端服务已启动");
    }
  }, [activeProject, syncProjectIntoEditors]);

  useEffect(() => {
    loadInitial();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Allow Cmd+V / Ctrl+V pasting of product screenshots directly on Step 2
  useEffect(() => {
    if (step !== 2 || !activeProject) return;
    const onPaste = (e: ClipboardEvent) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      const files: File[] = [];
      for (const item of Array.from(items)) {
        if (item.kind === "file" && item.type.startsWith("image/")) {
          const f = item.getAsFile();
          if (f) files.push(f);
        }
      }
      if (files.length === 0) return;
      const dt = new DataTransfer();
      files.forEach((f) => dt.items.add(f));
      handleUploadFiles(dt.files, "main");
    };
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, activeProject]);

  // Poll render status while rendering
  useEffect(() => {
    if (!activeProject) return;
    const activeStatuses = ["queued", "generating_audio", "generating_videos", "composing"];
    if (!activeStatuses.includes(activeProject.render_status)) return;

    const timer = setInterval(async () => {
      try {
        const statusData = await ecommerceApi.getRenderStatus(activeProject.id);
        setActiveProject((prev) =>
          prev && prev.id === statusData.id
            ? {
                ...prev,
                render_status: statusData.render_status,
                render_progress: statusData.render_progress,
                render_message: statusData.render_message,
                render_error: statusData.render_error,
                final_video_path: statusData.final_video_path,
                jianying_draft_path: statusData.jianying_draft_path,
                shots: statusData.shots,
              }
            : prev
        );
        if (statusData.render_status === "completed") {
          toast.success("带货视频成片已生成！");
          const updated = await ecommerceApi.listProjects();
          setProjects(updated);
        } else if (statusData.render_status === "failed") {
          toast.error(`视频生成失败：${statusData.render_error || "未知错误"}`);
        }
      } catch {
        // Ignore transient polling errors
      }
    }, 2000);

    return () => clearInterval(timer);
  }, [activeProject]);

  // Support Cmd+V / Ctrl+V clipboard screenshot paste directly into product main images on Step 2
  useEffect(() => {
    if (step !== 2 || !activeProject) return;
    const onPaste = async (e: ClipboardEvent) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      const imageFiles: File[] = [];
      for (const item of Array.from(items)) {
        if (item.type.startsWith("image/")) {
          const f = item.getAsFile();
          if (f) imageFiles.push(f);
        }
      }
      if (imageFiles.length === 0) return;
      e.preventDefault();
      setIsUploading(true);
      try {
        let latest = activeProject;
        for (const f of imageFiles) {
          latest = await ecommerceApi.uploadImage(latest.id, f, "main");
        }
        setProjects((prev) => [latest, ...prev.filter((p) => p.id !== latest.id)]);
        syncProjectIntoEditors(latest);
        toast.success(`已从剪贴板粘贴 ${imageFiles.length} 张商品主图`);
      } catch (err) {
        console.error(err);
        toast.error("剪贴板图片上传失败");
      } finally {
        setIsUploading(false);
      }
    };
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [step, activeProject, syncProjectIntoEditors]);

  const handleOpenPlatformLogin = async (platform: "douyin" | "xiaohongshu" | "kuaishou") => {
    try {
      const res = await ecommerceApi.openPlatformLogin(platform);
      toast.info(res.message);
    } catch (err) {
      console.error(err);
      toast.error("无法打开登录浏览器，请检查是否安装了 Edge 或 Chrome");
    }
  };

  const handleSavePlatformCookie = async () => {
    try {
      const auth = await ecommerceApi.savePlatformCookie(cookiePlatform, cookieValue);
      setPlatformAuth(auth);
      setCookieValue("");
      setShowCookiePanel(false);
      toast.success(`已保存 ${PLATFORM_LABELS[cookiePlatform]} Cookie，重新解析链接即可生效`);
    } catch (err) {
      console.error(err);
      toast.error("保存 Cookie 失败");
    }
  };

  const handleReparseProject = async () => {
    if (!activeProject) return;
    setIsReparsing(true);
    try {
      const updated = await ecommerceApi.reparseProject(activeProject.id);
      upsertProjectInList(updated);
      if (updated.parse_warning) {
        toast.info(updated.parse_warning);
      } else {
        toast.success(`重新解析成功，已获取 ${updated.main_images.length} 张商品图`);
      }
    } catch (err) {
      console.error(err);
      toast.error("重新解析链接失败");
    } finally {
      setIsReparsing(false);
    }
  };

  const upsertProjectInList = (proj: EcommerceProject) => {
    setProjects((prev) => [proj, ...prev.filter((p) => p.id !== proj.id)]);
    syncProjectIntoEditors(proj);
  };

  const handleCreateFromLink = async () => {
    if (!linkInput.trim() && !titleInput.trim()) {
      toast.error("请先粘贴抖音/快手/小红书商品链接或填写商品标题");
      return;
    }
    setIsCreating(true);
    try {
      const created = await ecommerceApi.createFromLink({
        link_or_text: linkInput.trim(),
        title: titleInput.trim() || undefined,
        price: priceInput.trim() || undefined,
        raw_detail_text: detailInput.trim() || undefined,
        use_mock: useMockMode,
      });
      upsertProjectInList(created);
      setLinkInput("");
      setTitleInput("");
      setPriceInput("");
      setDetailInput("");
      if (created.parse_warning) {
        toast.info(created.parse_warning);
      } else {
        toast.success(`已导入商品「${created.title}」`);
      }
      setStep(2);
    } catch (err) {
      console.error(err);
      toast.error("解析商品链接失败");
    } finally {
      setIsCreating(false);
    }
  };

  const handleUploadFiles = async (files: FileList | null, kind: "main" | "detail") => {
    if (!activeProject || !files || files.length === 0) return;
    setIsUploading(true);
    try {
      let latest = activeProject;
      for (const file of Array.from(files)) {
        latest = await ecommerceApi.uploadImage(latest.id, file, kind);
      }
      upsertProjectInList(latest);
      toast.success(`已上传 ${files.length} 张${kind === "main" ? "商品主图" : "详情图"}`);
    } catch (err) {
      console.error(err);
      toast.error("图片上传失败");
    } finally {
      setIsUploading(false);
    }
  };

  const handleSaveBasicInfo = async () => {
    if (!activeProject) return;
    setIsSaving(true);
    try {
      const updated = await ecommerceApi.updateProject(activeProject.id, {
        title: activeProject.title,
        price: activeProject.price || undefined,
        raw_detail_text: activeProject.raw_detail_text,
        selling_points: editingPoints || undefined,
        use_mock: useMockMode,
      });
      upsertProjectInList(updated);
      toast.success("商品信息与卖点已保存");
    } catch (err) {
      console.error(err);
      toast.error("保存失败");
    } finally {
      setIsSaving(false);
    }
  };

  const handleExtractPoints = async () => {
    if (!activeProject) return;
    setIsExtracting(true);
    try {
      await ecommerceApi.updateProject(activeProject.id, {
        title: activeProject.title,
        price: activeProject.price || undefined,
        raw_detail_text: activeProject.raw_detail_text,
        use_mock: useMockMode,
      });
      const updated = await ecommerceApi.extractSellingPoints(activeProject.id, useMockMode);
      upsertProjectInList(updated);
      toast.success("已提炼商品核心功能、优点与特色");
    } catch (err) {
      console.error(err);
      toast.error("卖点提取失败");
    } finally {
      setIsExtracting(false);
    }
  };

  const handleGenerateThreeViews = async (singleView?: "sheet" | "front" | "side" | "back") => {
    if (!activeProject) return;
    if (singleView) {
      setRegeneratingView(singleView);
    } else {
      setIsGeneratingViews(true);
    }
    try {
      const updated = await ecommerceApi.generateThreeViews(activeProject.id, {
        image_model: useMockMode ? "mock" : imageModel,
        views: singleView ? [singleView] : undefined,
        custom_instruction: threeViewInstruction.trim() || undefined,
        use_mock: useMockMode,
      });
      upsertProjectInList(updated);
      toast.success(singleView ? "已重新生成该视角参考图" : "商品三视图参考素材已生成");
    } catch (err) {
      console.error(err);
      toast.error("三视图生成失败");
    } finally {
      setIsGeneratingViews(false);
      setRegeneratingView(null);
    }
  };

  const handleStartRender = async () => {
    if (!activeProject) return;
    if (!activeProject.shots || activeProject.shots.length === 0) {
      toast.error("请先在第 4 步生成或编写带货分镜脚本");
      setStep(4);
      return;
    }
    setIsStartingRender(true);
    try {
      const updated = await ecommerceApi.startRender(activeProject.id, {
        video_model: useMockMode ? "mock" : videoModel,
        tts_voice: ttsVoice,
        aspect_ratio: "9:16",
        export_jianying_draft: exportJianying,
        use_mock: useMockMode,
      });
      upsertProjectInList(updated);
      toast.info("已启动按确定脚本生成带货视频流水线...");
    } catch (err) {
      console.error(err);
      toast.error("启动渲染失败");
    } finally {
      setIsStartingRender(false);
    }
  };

  const handleDeleteProject = async (pid: string) => {
    try {
      await ecommerceApi.deleteProject(pid);
      const remaining = projects.filter((p) => p.id !== pid);
      setProjects(remaining);
      if (activeProject?.id === pid) {
        if (remaining.length > 0) {
          syncProjectIntoEditors(remaining[0]);
        } else {
          setActiveProject(null);
          setStep(1);
        }
      }
      toast.success("已删除项目");
    } catch (err) {
      console.error(err);
      toast.error("删除失败");
    }
  };

  const updatePointList = (
    field: "core_functions" | "advantages" | "features" | "pain_points" | "usage_scenarios",
    raw: string
  ) => {
    const items = raw
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
    setEditingPoints((prev) => ({
      product_summary: prev?.product_summary || "",
      core_functions: prev?.core_functions || [],
      advantages: prev?.advantages || [],
      features: prev?.features || [],
      target_audience: prev?.target_audience || "",
      usage_scenarios: prev?.usage_scenarios || [],
      pain_points: prev?.pain_points || [],
      suggested_hooks: prev?.suggested_hooks || [],
      [field]: items,
    }));
  };

  const anyCloudConfigured = Boolean(
    capabilities?.dashscope_configured ||
      capabilities?.minimax_configured ||
      capabilities?.llm_configured ||
      capabilities?.mulerouter_configured ||
      capabilities?.kling_configured
  );

  const isRendering = Boolean(
    activeProject &&
      ["queued", "generating_audio", "generating_videos", "composing"].includes(
        activeProject.render_status
      )
  );

  return (
    <div className="flex h-full w-full overflow-hidden bg-background text-foreground">
      {/* Left Project List Rail */}
      <aside className="w-72 flex-shrink-0 border-r border-border bg-surface/50 flex flex-col">
        <div className="p-4 border-b border-border flex items-center justify-between">
          <div>
            <h1 className="text-base font-bold">带货视频工坊</h1>
            <p className="text-xs text-text-muted mt-0.5">链接 → 三视图 → 脚本 → 成片</p>
          </div>
          <button
            type="button"
            onClick={() => {
              setActiveProject(null);
              setStep(1);
            }}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-primary text-white text-xs font-medium hover:opacity-90"
          >
            <Plus size={14} /> 新建
          </button>
        </div>

        {/* Cloud API & Mock status card */}
        <div className="p-3 border-b border-border bg-elevated/40 space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="text-text-secondary font-medium">云端模型状态</span>
            <button
              type="button"
              onClick={() => {
                window.location.hash = "#/settings";
              }}
              className="inline-flex items-center gap-1 text-primary hover:underline"
            >
              <Settings size={12} /> 统一设置 Key
            </button>
          </div>
          <div className="flex flex-wrap gap-1.5 text-[11px]">
            <span
              className={clsx(
                "px-2 py-0.5 rounded-full border",
                capabilities?.minimax_configured
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-400"
                  : "border-border text-text-muted"
              )}
            >
              MiniMax {capabilities?.minimax_configured ? "✓" : "未配"}
            </span>
            <span
              className={clsx(
                "px-2 py-0.5 rounded-full border",
                capabilities?.dashscope_configured
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-400"
                  : "border-border text-text-muted"
              )}
            >
              DashScope {capabilities?.dashscope_configured ? "✓" : "未配"}
            </span>
            <span
              className={clsx(
                "px-2 py-0.5 rounded-full border",
                capabilities?.llm_configured
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-400"
                  : "border-border text-text-muted"
              )}
            >
              LLM {capabilities?.llm_configured ? "✓" : "未配"}
            </span>
            <span
              className={clsx(
                "px-2 py-0.5 rounded-full border",
                capabilities?.ffmpeg_available
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-400"
                  : "border-rose-500/40 text-rose-400"
              )}
            >
              FFmpeg {capabilities?.ffmpeg_available ? "✓" : "缺失"}
            </span>
          </div>
          <label className="flex items-center justify-between pt-1 text-xs cursor-pointer">
            <span className="text-text-secondary">
              Mock 演示模式（免 API 费用联调）
            </span>
            <input
              type="checkbox"
              checked={useMockMode}
              onChange={(e) => setUseMockMode(e.target.checked)}
              className="accent-primary"
            />
          </label>
          {!anyCloudConfigured && (
            <p className="text-[11px] text-amber-400/90 leading-relaxed">
              当前未检测到云端 API Key，已自动启用 Mock 演示模式，可直接体验全流程出片；在「设置」填入 Key 后即可切换真实云端 AI。
            </p>
          )}
        </div>

        {/* Project List */}
        <div className="flex-1 overflow-y-auto p-2.5 space-y-1.5">
          {projects.length === 0 ? (
            <div className="text-center text-xs text-text-muted py-10 px-4">
              还没有带货商品项目，点击右上角「新建」粘贴商品链接开始。
            </div>
          ) : (
            projects.map((proj) => {
              const selected = activeProject?.id === proj.id;
              return (
                <div
                  key={proj.id}
                  onClick={() => {
                    syncProjectIntoEditors(proj);
                    if (step === 1) setStep(2);
                  }}
                  className={clsx(
                    "group p-2.5 rounded-xl border cursor-pointer transition-all",
                    selected
                      ? "border-primary bg-primary/15 ring-1 ring-primary/40 shadow-sm"
                      : "border-border/60 hover:bg-hover-bg"
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="text-sm font-medium truncate flex items-center gap-1.5">
                        {selected && <span className="w-1.5 h-1.5 rounded-full bg-primary flex-shrink-0" />}
                        <span className="truncate">{proj.title}</span>
                      </p>
                      <div className="flex items-center gap-1.5 mt-1 text-[11px] text-text-muted">
                        <span className="px-1.5 py-0.5 rounded bg-surface border border-border">
                          {PLATFORM_LABELS[proj.platform] || proj.platform}
                        </span>
                        {proj.price && <span>¥{proj.price}</span>}
                        {proj.final_video_path && (
                          <span className="text-emerald-400">已出片</span>
                        )}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDeleteProject(proj.id);
                      }}
                      className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-rose-500/15 text-text-muted hover:text-rose-400 transition-opacity"
                      title="删除项目"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </aside>

      {/* Main Workspace (Canvas Flow / Classic 5-Step) */}
      <main className="flex-1 flex flex-col min-w-0 overflow-hidden">
        {/* Top Mode & Stepper Header */}
        <header className="px-5 py-3 border-b border-border bg-surface/40 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            {/* Workspace Mode Switcher */}
            <div className="inline-flex items-center p-0.5 rounded-xl bg-background border border-border">
              <button
                type="button"
                onClick={() => setViewMode("canvas")}
                className={clsx(
                  "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all",
                  viewMode === "canvas"
                    ? "bg-primary text-white shadow-sm"
                    : "text-text-secondary hover:text-foreground"
                )}
              >
                <Workflow size={13} /> 节点画布
              </button>
              <button
                type="button"
                onClick={() => setViewMode("classic")}
                className={clsx(
                  "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all",
                  viewMode === "classic"
                    ? "bg-primary text-white shadow-sm"
                    : "text-text-secondary hover:text-foreground"
                )}
              >
                <ListChecks size={13} /> 分步精修
              </button>
            </div>

            {viewMode === "classic" && (
              <div className="flex flex-wrap items-center gap-1.5">
                {(
                  [
                    { id: 1, label: "1. 导入商品", icon: Link2 },
                    { id: 2, label: "2. 三视图 & 卖点", icon: Grid2x2 },
                    { id: 3, label: "3. 剧情策划与角色", icon: Clapperboard },
                    { id: 4, label: "4. 分镜 & 首帧生图", icon: FileText },
                    { id: 5, label: "5. 生成带货视频", icon: Film },
                  ] as const
                ).map((item) => {
                  const Icon = item.icon;
                  const disabled = item.id > 1 && !activeProject;
                  const isCurrent = step === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      disabled={disabled}
                      onClick={() => setStep(item.id)}
                      className={clsx(
                        "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium transition-all border",
                        isCurrent
                          ? "bg-primary text-white border-primary shadow-sm"
                          : disabled
                          ? "opacity-40 cursor-not-allowed border-transparent text-text-muted"
                          : "border-border bg-elevated/50 text-text-secondary hover:text-foreground hover:border-primary/40"
                      )}
                    >
                      <Icon size={13} />
                      {item.label}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
          {activeProject && (
            <div className="text-xs text-text-secondary truncate max-w-xs">
              当前商品：<span className="font-semibold text-foreground">{activeProject.title}</span>
            </div>
          )}
        </header>

        {/* Canvas Mode */}
        {viewMode === "canvas" ? (
          <div className="flex-1 min-h-0 flex">
            <EcommerceCanvasWorkspace
              project={activeProject}
              capabilities={capabilities}
              useMockMode={useMockMode}
              onProjectUpdated={(updated) => {
                syncProjectIntoEditors(updated);
                setProjects((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
              }}
              onProjectCreated={(created) => {
                syncProjectIntoEditors(created);
                setProjects((prev) => [created, ...prev.filter((p) => p.id !== created.id)]);
              }}
              onOpenClassicStep={(targetStep) => {
                setStep(targetStep);
                setViewMode("classic");
              }}
            />
          </div>
        ) : (
        /* Classic Scrollable Content Body */
        <div className="flex-1 overflow-y-auto p-6">
          {/* STEP 1: Paste Product Link */}
          {step === 1 && (
            <div className="max-w-3xl mx-auto space-y-6">
              {activeProject && (
                <div className="rounded-xl border border-primary/30 bg-primary/10 px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
                  <span className="text-foreground">
                    正在新建商品项目（左侧当前选中：<span className="font-semibold">{activeProject.title}</span>）
                  </span>
                  <button
                    type="button"
                    onClick={() => setStep(2)}
                    className="px-3 py-1.5 rounded-lg bg-primary text-white font-medium hover:opacity-90"
                  >
                    继续编辑当前项目第 2 步 →
                  </button>
                </div>
              )}
              <div className="rounded-2xl border border-border bg-elevated/50 p-6 space-y-5">
                <div>
                  <h2 className="text-lg font-bold flex items-center gap-2">
                    <Link2 className="text-primary" size={20} />
                    粘贴商品链接或分享口令
                  </h2>
                  <p className="text-sm text-text-secondary mt-1">
                    支持抖音、快手、小红书等平台的商品分享链接或完整口令，系统将自动解析商品标题、主图与详情信息；如遇平台防爬登录墙，可在下一步直接拖入主图和详情截图。
                  </p>
                </div>

                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium mb-1.5">
                      商品链接 / 分享文案
                    </label>
                    <textarea
                      rows={3}
                      value={linkInput}
                      onChange={(e) => setLinkInput(e.target.value)}
                      placeholder="例如：8.25 复制打开抖音，看看【某某无线便携榨汁杯 300ml 充电款...】 https://v.douyin.com/xxxx/"
                      className="w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm focus:outline-none focus:border-primary"
                    />
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <div className="md:col-span-2">
                      <label className="block text-xs font-medium text-text-secondary mb-1">
                        商品标题（可选，覆盖自动解析）
                      </label>
                      <input
                        type="text"
                        value={titleInput}
                        onChange={(e) => setTitleInput(e.target.value)}
                        placeholder="如：无线便携榨汁杯 食品级材质 30秒鲜榨"
                        className="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:border-primary"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-text-secondary mb-1">
                        售价（可选，元）
                      </label>
                      <input
                        type="text"
                        value={priceInput}
                        onChange={(e) => setPriceInput(e.target.value)}
                        placeholder="如：89.9"
                        className="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:border-primary"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-text-secondary mb-1">
                      商品详情补充文案（可选，粘贴商品详情页参数/卖点）
                    </label>
                    <textarea
                      rows={4}
                      value={detailInput}
                      onChange={(e) => setDetailInput(e.target.value)}
                      placeholder="可粘贴商品详情页的核心参数、材质、核心功能、产品优势等..."
                      className="w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm focus:outline-none focus:border-primary"
                    />
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-border/60">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="text-text-muted">平台登录态（遇登录限制时扫码一次即可复用）：</span>
                    <button
                      type="button"
                      onClick={() => handleOpenPlatformLogin("douyin")}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-border bg-background hover:border-primary"
                    >
                      <LogIn size={12} /> 登录抖音
                    </button>
                    <button
                      type="button"
                      onClick={() => handleOpenPlatformLogin("xiaohongshu")}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-border bg-background hover:border-primary"
                    >
                      <LogIn size={12} /> 登录小红书
                    </button>
                    <button
                      type="button"
                      onClick={() => handleOpenPlatformLogin("kuaishou")}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-border bg-background hover:border-primary"
                    >
                      <LogIn size={12} /> 登录快手
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowCookiePanel((v) => !v)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-border bg-background hover:border-primary text-text-secondary"
                    >
                      <KeyRound size={12} /> 手动贴 Cookie
                    </button>
                  </div>
                  <button
                    type="button"
                    disabled={isCreating}
                    onClick={handleCreateFromLink}
                    className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-primary text-white text-sm font-semibold hover:opacity-90 disabled:opacity-50"
                  >
                    {isCreating ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />}
                    解析链接并进入下一步
                  </button>
                </div>

                {showCookiePanel && (
                  <div className="rounded-xl border border-border bg-background/80 p-4 space-y-3">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium">保存平台 Cookie（仅存本地，用于访问需登录的商品详情页）</span>
                      <select
                        value={cookiePlatform}
                        onChange={(e) => setCookiePlatform(e.target.value as "douyin" | "xiaohongshu" | "kuaishou")}
                        className="rounded-lg border border-border bg-surface px-2 py-1 text-xs"
                      >
                        <option value="douyin">抖音 {platformAuth?.cookies_configured.douyin ? "(已配置)" : ""}</option>
                        <option value="xiaohongshu">小红书 {platformAuth?.cookies_configured.xiaohongshu ? "(已配置)" : ""}</option>
                        <option value="kuaishou">快手 {platformAuth?.cookies_configured.kuaishou ? "(已配置)" : ""}</option>
                      </select>
                    </div>
                    <textarea
                      rows={2}
                      value={cookieValue}
                      onChange={(e) => setCookieValue(e.target.value)}
                      placeholder="从浏览器开发者工具 (F12 → Network → Request Headers → Cookie) 复制粘贴..."
                      className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-xs font-mono"
                    />
                    <div className="flex justify-end">
                      <button
                        type="button"
                        onClick={handleSavePlatformCookie}
                        className="px-3 py-1.5 rounded-lg bg-primary text-white text-xs font-medium hover:opacity-90"
                      >
                        保存 Cookie
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* STEP 2: Three-View Generation & Feature Extraction */}
          {step === 2 && activeProject && (
            <div className="max-w-7xl mx-auto space-y-6">
              {activeProject.parse_warning && (
                <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 flex flex-wrap items-center justify-between gap-3 text-sm text-amber-300">
                  <div className="flex items-start gap-3">
                    <AlertTriangle size={18} className="flex-shrink-0 mt-0.5" />
                    <div>
                      <p className="font-medium">平台访问提示</p>
                      <p className="text-xs mt-0.5 opacity-90">{activeProject.parse_warning}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {["douyin", "xiaohongshu", "kuaishou"].includes(activeProject.platform) && (
                      <>
                        <button
                          type="button"
                          onClick={() =>
                            handleOpenPlatformLogin(
                              activeProject.platform as "douyin" | "xiaohongshu" | "kuaishou"
                            )
                          }
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500/20 border border-amber-400/40 text-xs font-medium text-amber-200 hover:bg-amber-500/30"
                        >
                          <LogIn size={13} /> 打开浏览器扫码登录
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setCookiePlatform(
                              activeProject.platform as "douyin" | "xiaohongshu" | "kuaishou"
                            );
                            setShowCookiePanel((v) => !v);
                          }}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-amber-400/40 bg-background/60 text-xs font-medium text-amber-200 hover:bg-amber-500/20"
                        >
                          <KeyRound size={13} /> 贴 Cookie
                        </button>
                      </>
                    )}
                    <button
                      type="button"
                      disabled={isReparsing}
                      onClick={handleReparseProject}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary text-white text-xs font-medium hover:opacity-90 disabled:opacity-50"
                    >
                      <RefreshCw size={13} className={clsx(isReparsing && "animate-spin")} />
                      {isReparsing ? "解析中..." : "重新解析链接"}
                    </button>
                  </div>
                </div>
              )}

              {showCookiePanel && (
                <div className="rounded-xl border border-border bg-elevated/70 p-4 space-y-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium">保存平台 Cookie（仅存本地，保存后点击「重新解析链接」即可生效）</span>
                    <select
                      value={cookiePlatform}
                      onChange={(e) => setCookiePlatform(e.target.value as "douyin" | "xiaohongshu" | "kuaishou")}
                      className="rounded-lg border border-border bg-surface px-2 py-1 text-xs"
                    >
                      <option value="douyin">抖音 {platformAuth?.cookies_configured.douyin ? "(已配置)" : ""}</option>
                      <option value="xiaohongshu">小红书 {platformAuth?.cookies_configured.xiaohongshu ? "(已配置)" : ""}</option>
                      <option value="kuaishou">快手 {platformAuth?.cookies_configured.kuaishou ? "(已配置)" : ""}</option>
                    </select>
                  </div>
                  <textarea
                    rows={2}
                    value={cookieValue}
                    onChange={(e) => setCookieValue(e.target.value)}
                    placeholder="从浏览器开发者工具 (F12 → Network → Request Headers → Cookie) 复制粘贴..."
                    className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs font-mono"
                  />
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setShowCookiePanel(false)}
                      className="px-3 py-1.5 rounded-lg border border-border text-xs text-text-secondary hover:text-foreground"
                    >
                      收起
                    </button>
                    <button
                      type="button"
                      onClick={handleSavePlatformCookie}
                      className="px-3 py-1.5 rounded-lg bg-primary text-white text-xs font-medium hover:opacity-90"
                    >
                      保存 Cookie
                    </button>
                  </div>
                </div>
              )}

              {/* Product images & basic details bar */}
              <div className="rounded-2xl border border-border bg-elevated/40 p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-base font-bold">商品基础图片与详情资料</h2>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      ref={mainFileRef}
                      type="file"
                      accept="image/*,video/mp4,video/quicktime,video/webm"
                      multiple
                      className="hidden"
                      onChange={(e) => handleUploadFiles(e.target.files, "main")}
                    />
                    <input
                      ref={detailFileRef}
                      type="file"
                      accept="image/*"
                      multiple
                      className="hidden"
                      onChange={(e) => handleUploadFiles(e.target.files, "detail")}
                    />
                    {activeProject.source_url && (
                      <button
                        type="button"
                        disabled={isReparsing}
                        onClick={handleReparseProject}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-background text-xs font-medium hover:border-primary"
                      >
                        <RefreshCw size={14} className={clsx(isReparsing && "animate-spin")} />
                        {isReparsing ? "解析中..." : "重新解析链接"}
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={isUploading}
                      onClick={() => mainFileRef.current?.click()}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-background text-xs font-medium hover:border-primary"
                    >
                      <Upload size={14} /> 上传主图/视频抽帧 ({activeProject.main_images.length})
                    </button>
                    <button
                      type="button"
                      disabled={isUploading}
                      onClick={() => detailFileRef.current?.click()}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-background text-xs font-medium hover:border-primary"
                    >
                      <Upload size={14} /> 上传详情图 ({activeProject.detail_images.length})
                    </button>
                    <button
                      type="button"
                      disabled={isSaving}
                      onClick={handleSaveBasicInfo}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface border border-border text-xs font-medium hover:border-primary"
                    >
                      <Save size={14} /> 保存修改
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                  <div className="space-y-3">
                    <input
                      type="text"
                      value={activeProject.title}
                      onChange={(e) =>
                        setActiveProject({ ...activeProject, title: e.target.value })
                      }
                      className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm font-medium"
                      placeholder="商品标题"
                    />
                    <input
                      type="text"
                      value={activeProject.price || ""}
                      onChange={(e) =>
                        setActiveProject({ ...activeProject, price: e.target.value })
                      }
                      className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                      placeholder="商品价格（元）"
                    />
                    <textarea
                      rows={3}
                      value={activeProject.raw_detail_text}
                      onChange={(e) =>
                        setActiveProject({ ...activeProject, raw_detail_text: e.target.value })
                      }
                      className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs"
                      placeholder="商品详情文案 / 核心参数..."
                    />
                  </div>

                  <div className="lg:col-span-2">
                    <p className="text-xs text-text-secondary mb-2">
                      已收录商品主图 & 详情图（作为三视图生成和卖点提取的原始参考）
                    </p>
                    {activeProject.main_images.length === 0 &&
                    activeProject.detail_images.length === 0 ? (
                      <div className="h-36 rounded-xl border border-dashed border-border flex flex-col items-center justify-center text-xs text-text-muted gap-2">
                        <span>暂无商品图片：可点击「重新解析链接」、上传主图/MP4视频，或直接按 Ctrl/Cmd+V 粘贴截图</span>
                      </div>
                    ) : (
                      <div className="grid grid-cols-4 sm:grid-cols-6 gap-2.5">
                        {activeProject.main_images.map((img, i) => (
                          <div
                            key={`main-${i}`}
                            className="relative aspect-square rounded-lg overflow-hidden border border-primary/50 bg-background"
                          >
                            <img
                              src={resolveEcommerceMediaUrl(img)}
                              alt={`主图 ${i + 1}`}
                              className="w-full h-full object-cover"
                            />
                            <span className="absolute top-1 left-1 px-1.5 py-0.5 rounded bg-primary/90 text-[10px] text-white">
                              主图
                            </span>
                          </div>
                        ))}
                        {activeProject.detail_images.map((img, i) => (
                          <div
                            key={`detail-${i}`}
                            className="relative aspect-square rounded-lg overflow-hidden border border-border bg-background"
                          >
                            <img
                              src={resolveEcommerceMediaUrl(img)}
                              alt={`详情图 ${i + 1}`}
                              className="w-full h-full object-cover"
                            />
                            <span className="absolute top-1 left-1 px-1.5 py-0.5 rounded bg-black/70 text-[10px] text-white">
                              详情
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </div>

              {/* Split Panel: Left Three-Views, Right Selling Points */}
              <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
                {/* Left: Product Three-View Reference Generator */}
                <section className="rounded-2xl border border-border bg-elevated/40 p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-base font-bold flex items-center gap-2">
                        <Grid2x2 size={18} className="text-primary" />
                        商品三视图参考素材（正 / 侧 / 背）
                      </h3>
                      <p className="text-xs text-text-muted mt-0.5">
                        锁定商品多角度外观细节，供后续视频生成模型引用防变形
                      </p>
                    </div>
                    <button
                      type="button"
                      disabled={isGeneratingViews}
                      onClick={() => handleGenerateThreeViews()}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-primary text-white text-xs font-semibold hover:opacity-90 disabled:opacity-50"
                    >
                      {isGeneratingViews ? (
                        <Loader2 size={14} className="animate-spin" />
                      ) : (
                        <Sparkles size={14} />
                      )}
                      一键生成商品三视图
                    </button>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-12 gap-2.5">
                    <select
                      value={imageModel}
                      onChange={(e) => setImageModel(e.target.value)}
                      className="sm:col-span-5 rounded-lg border border-border bg-background px-2.5 py-2 text-xs truncate"
                    >
                      {(capabilities?.available_image_models || []).map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.label}
                        </option>
                      ))}
                    </select>
                    <input
                      type="text"
                      value={threeViewInstruction}
                      onChange={(e) => setThreeViewInstruction(e.target.value)}
                      placeholder="补充要求（如：磨砂质感、保留Logo）"
                      className="sm:col-span-7 rounded-lg border border-border bg-background px-3 py-2 text-xs"
                    />
                  </div>

                  {activeProject.three_views.length === 0 ? (
                    <div className="h-64 rounded-xl border border-dashed border-border flex flex-col items-center justify-center text-xs text-text-muted gap-2">
                      <Grid2x2 size={28} className="opacity-40" />
                      <span>点击「一键生成商品三视图」产出三视图合图及正/侧/背参考图</span>
                    </div>
                  ) : (
                    <div className="grid grid-cols-2 gap-3">
                      {activeProject.three_views.map((view) => (
                        <div
                          key={view.view_type}
                          className={clsx(
                            "rounded-xl border border-border bg-background overflow-hidden flex flex-col",
                            view.view_type === "sheet" && "col-span-2"
                          )}
                        >
                          <div className="px-3 py-2 border-b border-border flex items-center justify-between text-xs">
                            <span className="font-medium">{view.label}</span>
                            <button
                              type="button"
                              disabled={regeneratingView === view.view_type}
                              onClick={() =>
                                handleGenerateThreeViews(
                                  view.view_type as "sheet" | "front" | "side" | "back"
                                )
                              }
                              className="inline-flex items-center gap-1 text-text-secondary hover:text-primary"
                            >
                              <RefreshCw
                                size={12}
                                className={clsx(
                                  regeneratingView === view.view_type && "animate-spin"
                                )}
                              />
                              重绘
                            </button>
                          </div>
                          {view.status === "completed" && view.image_path ? (
                            <img
                              src={`${resolveEcommerceMediaUrl(view.image_path)}?t=${encodeURIComponent(
                                activeProject.updated_at
                              )}`}
                              alt={view.label}
                              className={clsx(
                                "w-full object-contain bg-white/5",
                                view.view_type === "sheet" ? "max-h-56" : "aspect-square"
                              )}
                            />
                          ) : (
                            <div className="p-6 text-xs text-rose-400">
                              生成失败：{view.error || "请检查模型配置"}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </section>

                {/* Right: Selling Points & Core Features */}
                <section className="rounded-2xl border border-border bg-elevated/40 p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-base font-bold flex items-center gap-2">
                        <Sparkles size={18} className="text-primary" />
                        商品核心功能 / 优点 / 特色提炼
                      </h3>
                      <p className="text-xs text-text-muted mt-0.5">
                        云端多模态模型从商品主图、详情图和文案中提炼卖点，可自由增删微调
                      </p>
                    </div>
                    <button
                      type="button"
                      disabled={isExtracting}
                      onClick={handleExtractPoints}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-primary text-white text-xs font-semibold hover:opacity-90 disabled:opacity-50"
                    >
                      {isExtracting ? (
                        <Loader2 size={14} className="animate-spin" />
                      ) : (
                        <Sparkles size={14} />
                      )}
                      AI 提炼商品卖点
                    </button>
                  </div>

                  {!editingPoints ? (
                    <div className="h-64 rounded-xl border border-dashed border-border flex flex-col items-center justify-center text-xs text-text-muted gap-2">
                      <Sparkles size={28} className="opacity-40" />
                      <span>点击「AI 提炼商品卖点」，自动提取核心功能、优点与特色亮点</span>
                    </div>
                  ) : (
                    <div className="space-y-3 text-xs">
                      <div>
                        <label className="block font-medium text-text-secondary mb-1">
                          商品一句话定位
                        </label>
                        <input
                          type="text"
                          value={editingPoints.product_summary}
                          onChange={(e) =>
                            setEditingPoints({ ...editingPoints, product_summary: e.target.value })
                          }
                          className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                        />
                      </div>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                        <div>
                          <label className="block font-medium text-text-secondary mb-1">
                            核心功能（每行一条）
                          </label>
                          <textarea
                            rows={4}
                            value={editingPoints.core_functions.join("\n")}
                            onChange={(e) => updatePointList("core_functions", e.target.value)}
                            className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs leading-relaxed"
                          />
                        </div>
                        <div>
                          <label className="block font-medium text-text-secondary mb-1">
                            商品优点（每行一条）
                          </label>
                          <textarea
                            rows={4}
                            value={editingPoints.advantages.join("\n")}
                            onChange={(e) => updatePointList("advantages", e.target.value)}
                            className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs leading-relaxed"
                          />
                        </div>
                      </div>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                        <div>
                          <label className="block font-medium text-text-secondary mb-1">
                            商品特色 / 工艺亮点（每行一条）
                          </label>
                          <textarea
                            rows={3}
                            value={editingPoints.features.join("\n")}
                            onChange={(e) => updatePointList("features", e.target.value)}
                            className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs leading-relaxed"
                          />
                        </div>
                        <div>
                          <label className="block font-medium text-text-secondary mb-1">
                            目标人群痛点（每行一条）
                          </label>
                          <textarea
                            rows={3}
                            value={editingPoints.pain_points.join("\n")}
                            onChange={(e) => updatePointList("pain_points", e.target.value)}
                            className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs leading-relaxed"
                          />
                        </div>
                      </div>

                      <div className="flex items-center justify-end gap-2 pt-2">
                        <button
                          type="button"
                          onClick={handleSaveBasicInfo}
                          className="px-3.5 py-2 rounded-lg border border-border text-xs font-medium hover:border-primary"
                        >
                          保存卖点
                        </button>
                        <button
                          type="button"
                          onClick={() => setStep(3)}
                          className="px-4 py-2 rounded-lg bg-primary text-white text-xs font-semibold hover:opacity-90"
                        >
                          下一步：策划剧情与角色 →
                        </button>
                      </div>
                    </div>
                  )}
                </section>
              </div>
            </div>
          )}

          {/* STEP 3: Customizable Story Blueprint, Beats, Characters & Scenes */}
          {step === 3 && activeProject && (
            <StoryBlueprintPanel
              key={activeProject.id}
              project={activeProject}
              capabilities={capabilities}
              imageModel={imageModel}
              useMockMode={useMockMode}
              onProjectUpdated={upsertProjectInList}
              onNextStep={() => setStep(4)}
            />
          )}

          {/* STEP 4: Customizable Storyboard Script & 9:16 Keyframe Image Generation */}
          {step === 4 && activeProject && (
            <StoryboardEditorPanel
              project={activeProject}
              imageModel={imageModel}
              useMockMode={useMockMode}
              onProjectUpdated={upsertProjectInList}
              onLockAndProceed={() => setStep(5)}
            />
          )}

          {/* STEP 5: Render & Final Video Preview */}
          {step === 5 && activeProject && (
            <div className="max-w-6xl mx-auto grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Left Config & Progress */}
              <div className="lg:col-span-7 space-y-5">
                <div className="rounded-2xl border border-border bg-elevated/40 p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-base font-bold flex items-center gap-2">
                      <Film size={18} className="text-primary" />
                      按确定脚本生成带货视频
                    </h2>
                    <span className="text-xs px-2.5 py-1 rounded-full bg-primary/15 text-primary font-medium">
                      共 {activeProject.shots.length} 镜 · 已定帧{" "}
                      {activeProject.shots.filter((s) => s.keyframe_image_path).length}/
                      {activeProject.shots.length}
                    </span>
                  </div>

                  <div className="space-y-3">
                    <div>
                      <label className="block text-xs font-medium text-text-secondary mb-1">
                        云端视频生成模型（参考商品三视图生成动态镜头）
                      </label>
                      <select
                        value={videoModel}
                        onChange={(e) => setVideoModel(e.target.value)}
                        className="w-full rounded-xl border border-border bg-background px-3 py-2.5 text-sm"
                      >
                        {(capabilities?.available_video_models || []).map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-text-secondary mb-1">
                        带货口播音色（云端 TTS）
                      </label>
                      <select
                        value={ttsVoice}
                        onChange={(e) => setTtsVoice(e.target.value)}
                        className="w-full rounded-xl border border-border bg-background px-3 py-2.5 text-sm"
                      >
                        {(capabilities?.available_tts_voices || []).map((v) => (
                          <option key={v.id} value={v.id}>
                            {v.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    <label className="flex items-center gap-2 text-sm cursor-pointer pt-1">
                      <input
                        type="checkbox"
                        checked={exportJianying}
                        onChange={(e) => setExportJianying(e.target.checked)}
                        className="accent-primary"
                      />
                      <span>同步导出剪映工程草稿（含视频轨、口播音轨、字幕轨）</span>
                    </label>
                  </div>

                  <button
                    type="button"
                    disabled={isStartingRender || isRendering}
                    onClick={handleStartRender}
                    className="w-full inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-primary text-white text-sm font-semibold hover:opacity-90 disabled:opacity-50"
                  >
                    {isRendering || isStartingRender ? (
                      <Loader2 size={18} className="animate-spin" />
                    ) : (
                      <Play size={18} />
                    )}
                    {isRendering ? "正在按脚本生成带货视频..." : "一键生成 9:16 带货视频成片"}
                  </button>
                </div>

                {/* Live Progress Box */}
                <div className="rounded-2xl border border-border bg-elevated/40 p-5 space-y-3">
                  <div className="flex items-center justify-between text-sm">
                    <span className="font-semibold">生成进度</span>
                    <span className="font-mono text-primary font-bold">
                      {activeProject.render_progress}%
                    </span>
                  </div>
                  <div className="w-full h-2.5 rounded-full bg-background overflow-hidden border border-border">
                    <div
                      className="h-full bg-primary transition-all duration-500"
                      style={{ width: `${activeProject.render_progress}%` }}
                    />
                  </div>
                  <p className="text-xs text-text-secondary">
                    {activeProject.render_message || "等待启动生成任务"}
                  </p>
                  {activeProject.render_error && (
                    <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300">
                      {activeProject.render_error}
                    </div>
                  )}

                  {/* Per-shot status checklist */}
                  {activeProject.shots.length > 0 && (
                    <div className="pt-2 space-y-1.5">
                      {activeProject.shots.map((s) => (
                        <div
                          key={s.index}
                          className="flex items-center justify-between text-xs px-3 py-2 rounded-lg bg-background/70 border border-border/60"
                        >
                          <span className="truncate">
                            #{s.index} {s.stage_label} · {s.title}
                          </span>
                          <span
                            className={clsx(
                              "flex-shrink-0 font-medium",
                              s.status === "completed"
                                ? "text-emerald-400"
                                : s.status === "generating"
                                ? "text-primary"
                                : s.status === "failed"
                                ? "text-rose-400"
                                : "text-text-muted"
                            )}
                          >
                            {s.status === "completed"
                              ? "已完成"
                              : s.status === "generating"
                              ? "生成中..."
                              : s.status === "failed"
                              ? "失败"
                              : "待执行"}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Right 9:16 Video Player Preview */}
              <div className="lg:col-span-5">
                <div className="rounded-2xl border border-border bg-elevated/40 p-5 space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-base font-bold">9:16 竖屏成片预览</h3>
                    {activeProject.final_video_path && (
                      <a
                        href={resolveEcommerceMediaUrl(activeProject.final_video_path)}
                        download={`goodvideo_${activeProject.id}.mp4`}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:opacity-90"
                      >
                        <Download size={14} /> 下载 MP4
                      </a>
                    )}
                  </div>

                  {activeProject.final_video_path ? (
                    <div className="space-y-3">
                      <div className="mx-auto max-w-[320px] aspect-[9/16] rounded-2xl overflow-hidden border border-border bg-black shadow-xl">
                        <video
                          key={activeProject.final_video_path}
                          src={resolveEcommerceMediaUrl(activeProject.final_video_path)}
                          controls
                          playsInline
                          className="w-full h-full object-contain"
                        />
                      </div>
                      {activeProject.jianying_draft_path && (
                        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-300 flex items-start gap-2">
                          <CheckCircle2 size={15} className="flex-shrink-0 mt-0.5" />
                          <div className="min-w-0">
                            <p className="font-semibold flex items-center gap-1">
                              <FolderOpen size={13} /> 已同步导出剪映工程草稿
                            </p>
                            <p className="font-mono text-[11px] opacity-90 break-all mt-1">
                              {activeProject.jianying_draft_path}
                            </p>
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="mx-auto max-w-[300px] aspect-[9/16] rounded-2xl border border-dashed border-border bg-background/40 flex flex-col items-center justify-center text-xs text-text-muted gap-2 p-6 text-center">
                      <Film size={32} className="opacity-40" />
                      <span>点击左侧「一键生成 9:16 带货视频成片」后将在此预览播放</span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
        )}
      </main>
    </div>
  );
}
