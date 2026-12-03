"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ReactFlow,
  ReactFlowProvider,
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  Panel,
  Handle,
  Position,
  useNodesState,
  useEdgesState,
  useReactFlow,
  type Node,
  type Edge,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  Link2,
  Upload,
  Sparkles,
  Grid2x2,
  Clapperboard,
  FileText,
  Film,
  Play,
  Download,
  RefreshCw,
  Loader2,
  CheckCircle2,
  AlertTriangle,
  LayoutGrid,
  Wand2,
  Image as ImageIcon,
  X,
  Maximize2,
} from "lucide-react";
import clsx from "clsx";
import {
  ecommerceApi,
  resolveEcommerceMediaUrl,
  type CapabilitiesResponse,
  type EcommerceProject,
  type EcommerceShot,
  type ScriptStyle,
} from "@/lib/ecommerceApi";
import { toast } from "@/store/toastStore";

export interface EcommerceCanvasWorkspaceProps {
  project: EcommerceProject | null;
  capabilities: CapabilitiesResponse | null;
  useMockMode: boolean;
  onProjectUpdated: (proj: EcommerceProject) => void;
  onProjectCreated: (proj: EcommerceProject) => void;
  onOpenClassicStep: (step: 1 | 2 | 3 | 4 | 5) => void;
}

type CanvasActions = {
  busyMap: Record<string, boolean>;
  capabilities: CapabilitiesResponse | null;
  useMockMode: boolean;
  imageModel: string;
  setImageModel: (v: string) => void;
  videoModel: string;
  setVideoModel: (v: string) => void;
  ttsVoice: string;
  setTtsVoice: (v: string) => void;
  scriptStyle: ScriptStyle;
  setScriptStyle: (v: ScriptStyle) => void;
  exportJianying: boolean;
  setExportJianying: (v: boolean) => void;
  onCreateFromLink: (linkText: string, title?: string, price?: string) => Promise<void>;
  onUploadMainImage: (file: File) => Promise<void>;
  onReparse: () => Promise<void>;
  onExtractPoints: () => Promise<void>;
  onGenerateThreeViews: (instruction?: string) => Promise<void>;
  onGenerateBlueprint: () => Promise<void>;
  onGenerateScript: () => Promise<void>;
  onGenerateShotKeyframe: (shotIndex: number) => Promise<void>;
  onGenerateAllKeyframes: () => Promise<void>;
  onRewriteShot: (shotIndex: number, instruction: string) => Promise<void>;
  onStartRender: () => Promise<void>;
  onOpenClassicStep: (step: 1 | 2 | 3 | 4 | 5) => void;
  onPreviewImage: (url: string, caption?: string) => void;
};

type BaseNodeData = {
  project: EcommerceProject | null;
  actions: CanvasActions;
};

type ShotNodeData = BaseNodeData & {
  shot?: EcommerceShot;
  isPlaceholder?: boolean;
};

function StatusBadge({
  busy,
  done,
  error,
  labelDone = "就绪",
  labelPending = "待生成",
}: {
  busy?: boolean;
  done?: boolean;
  error?: boolean;
  labelDone?: string;
  labelPending?: string;
}) {
  if (busy) {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] text-amber-400">
        <Loader2 size={11} className="animate-spin" /> 生成中
      </span>
    );
  }
  if (error) {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] text-rose-400">
        <AlertTriangle size={11} /> 失败
      </span>
    );
  }
  if (done) {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] text-emerald-400">
        <CheckCircle2 size={11} /> {labelDone}
      </span>
    );
  }
  return <span className="text-[11px] text-text-muted">{labelPending}</span>;
}

/* ==================== 1. Product Input & Selling Points Node ==================== */
function ProductNode({ data }: NodeProps<Node<BaseNodeData>>) {
  const { project, actions } = data;
  const [linkText, setLinkText] = useState("");
  const [titleText, setTitleText] = useState("");
  const [priceText, setPriceText] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  if (!project) {
    const busy = actions.busyMap["create"];
    return (
      <div className="w-[310px] rounded-2xl border border-primary/50 bg-elevated/95 shadow-xl backdrop-blur p-4 space-y-3">
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md bg-primary/15 text-primary text-xs font-semibold">
            <Link2 size={12} /> 1. 商品输入
          </span>
          <StatusBadge busy={busy} labelPending="起点" />
        </div>
        <div className="text-sm font-bold">粘贴商品链接或直接录入</div>
        <textarea
          value={linkText}
          onChange={(e) => setLinkText(e.target.value)}
          rows={3}
          placeholder="粘贴抖音/小红书/淘宝/京东分享口令或商品链接..."
          className="nodrag nopan w-full rounded-xl bg-background border border-border px-3 py-2 text-xs text-foreground focus:outline-none focus:border-primary resize-none"
        />
        <div className="grid grid-cols-2 gap-2">
          <input
            value={titleText}
            onChange={(e) => setTitleText(e.target.value)}
            placeholder="商品名称（可选）"
            className="nodrag nopan rounded-lg bg-background border border-border px-2.5 py-1.5 text-xs text-foreground focus:outline-none focus:border-primary"
          />
          <input
            value={priceText}
            onChange={(e) => setPriceText(e.target.value)}
            placeholder="价格（可选）"
            className="nodrag nopan rounded-lg bg-background border border-border px-2.5 py-1.5 text-xs text-foreground focus:outline-none focus:border-primary"
          />
        </div>
        <button
          type="button"
          disabled={busy || (!linkText.trim() && !titleText.trim())}
          onClick={() => actions.onCreateFromLink(linkText, titleText, priceText)}
          className="nodrag nopan w-full py-2 rounded-xl bg-primary text-white text-xs font-semibold hover:opacity-90 disabled:opacity-40 inline-flex items-center justify-center gap-1.5"
        >
          {busy ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
          解析商品并展开画布
        </button>
        <Handle type="source" position={Position.Right} className="!w-3 !h-3 !bg-primary !border-2 !border-background" />
      </div>
    );
  }

  const cover = resolveEcommerceMediaUrl(project.main_images?.[0]);
  const points = project.selling_points;
  const tags = [
    ...(points?.core_functions || []).slice(0, 2),
    ...(points?.advantages || []).slice(0, 2),
  ];

  return (
    <div className="w-[290px] rounded-2xl border border-border bg-elevated/95 shadow-lg backdrop-blur p-3.5 space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-primary/15 text-primary text-[11px] font-semibold">
          <Link2 size={11} /> 1. 商品 & 卖点
        </span>
        <StatusBadge
          busy={actions.busyMap["extract"] || actions.busyMap["reparse"] || actions.busyMap["upload"]}
          done={Boolean(points)}
          labelDone="卖点已提炼"
          labelPending="待提炼"
        />
      </div>

      <div className="flex items-start gap-2.5">
        <div
          onClick={() => cover && actions.onPreviewImage(cover, project.title)}
          className="nodrag w-16 h-16 rounded-xl border border-border bg-background overflow-hidden flex-shrink-0 flex items-center justify-center cursor-pointer group relative"
        >
          {cover ? (
            <>
              <img src={cover} alt={project.title} className="w-full h-full object-cover" />
              <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 flex items-center justify-center transition">
                <Maximize2 size={12} className="text-white" />
              </div>
            </>
          ) : (
            <ImageIcon size={18} className="text-text-muted" />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <div className="text-xs font-bold line-clamp-2 leading-snug">{project.title}</div>
          <div className="flex items-center gap-2 mt-1 text-[11px] text-text-muted">
            {project.price && <span className="text-amber-400 font-semibold">¥{project.price}</span>}
            <span>主图 {project.main_images.length} 张</span>
          </div>
        </div>
      </div>

      {points?.product_summary && (
        <div className="text-[11px] text-text-secondary bg-background/70 border border-border/70 rounded-lg p-2 line-clamp-2 leading-relaxed">
          {points.product_summary}
        </div>
      )}

      {tags.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {tags.map((t, idx) => (
            <span
              key={idx}
              className="px-1.5 py-0.5 rounded bg-background border border-border text-[10px] text-text-secondary max-w-[125px] truncate"
              title={t}
            >
              {t}
            </span>
          ))}
        </div>
      )}

      <input
        ref={fileInputRef}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) actions.onUploadMainImage(f);
          e.target.value = "";
        }}
      />

      <div className="grid grid-cols-2 gap-1.5 pt-0.5">
        <button
          type="button"
          disabled={actions.busyMap["extract"]}
          onClick={() => actions.onExtractPoints()}
          className="nodrag nopan py-1.5 px-2 rounded-lg bg-primary/15 text-primary border border-primary/30 text-[11px] font-medium hover:bg-primary/25 disabled:opacity-40 inline-flex items-center justify-center gap-1"
        >
          {actions.busyMap["extract"] ? <Loader2 size={11} className="animate-spin" /> : <Sparkles size={11} />}
          {points ? "重提卖点" : "提炼卖点"}
        </button>
        <button
          type="button"
          disabled={actions.busyMap["upload"]}
          onClick={() => fileInputRef.current?.click()}
          className="nodrag nopan py-1.5 px-2 rounded-lg bg-background border border-border text-[11px] text-text-secondary hover:text-foreground hover:border-primary/40 inline-flex items-center justify-center gap-1"
        >
          <Upload size={11} /> 传主图
        </button>
      </div>

      <Handle type="source" position={Position.Right} className="!w-3 !h-3 !bg-primary !border-2 !border-background" />
    </div>
  );
}

/* ==================== 2. Three-View Reference Node ==================== */
function ThreeViewNode({ data }: NodeProps<Node<BaseNodeData>>) {
  const { project, actions } = data;
  const [instruction, setInstruction] = useState("");
  const busy = actions.busyMap["threeviews"];
  const views = project?.three_views || [];
  const completedViews = views.filter((v) => v.status === "completed" && v.image_path);
  const failedViewError = views.find((v) => v.status === "failed" && v.error)?.error;

  return (
    <div className="w-[290px] rounded-2xl border border-border bg-elevated/95 shadow-lg backdrop-blur p-3.5 space-y-2.5">
      <Handle type="target" position={Position.Left} className="!w-3 !h-3 !bg-primary !border-2 !border-background" />
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-cyan-500/15 text-cyan-400 text-[11px] font-semibold">
          <Grid2x2 size={11} /> 2. 商品三视图
        </span>
        <StatusBadge
          busy={busy}
          done={completedViews.length > 0}
          error={Boolean(failedViewError && completedViews.length === 0)}
          labelDone={`已生成 ${completedViews.length} 张`}
          labelPending="锁定外观"
        />
      </div>

      {failedViewError && (
        <div className="text-[11px] text-rose-400 bg-rose-500/10 border border-rose-500/30 rounded-lg p-2 break-words leading-snug">
          {failedViewError}
        </div>
      )}

      {completedViews.length > 0 ? (
        <div className="grid grid-cols-3 gap-1.5">
          {completedViews.slice(0, 3).map((v) => {
            const url = resolveEcommerceMediaUrl(v.image_path);
            return (
              <div
                key={v.view_type}
                onClick={() => actions.onPreviewImage(url, v.label)}
                className="nodrag relative rounded-lg overflow-hidden border border-border bg-background aspect-square cursor-pointer group"
              >
                <img src={url} alt={v.label} className="w-full h-full object-cover" />
                <span className="absolute bottom-0 inset-x-0 bg-black/60 text-[10px] text-white text-center py-0.5 truncate">
                  {v.label}
                </span>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="h-20 rounded-xl border border-dashed border-border bg-background/50 flex flex-col items-center justify-center text-[11px] text-text-muted px-3 text-center">
          生成正/侧/背商品三视图，让后续分镜商品不变形
        </div>
      )}

      <div className="space-y-1.5">
        <select
          value={actions.imageModel}
          onChange={(e) => actions.setImageModel(e.target.value)}
          className="nodrag nopan w-full rounded-lg bg-background border border-border px-2 py-1 text-[11px] text-foreground focus:outline-none focus:border-primary"
        >
          {(actions.capabilities?.available_image_models || [{ id: "wan2.7-image", label: "Wan 2.7 Image" }]).map(
            (m) => (
              <option key={m.id} value={m.id}>
                模型：{m.label}
              </option>
            )
          )}
        </select>
        <input
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          placeholder="补充指令（如：纯白棚拍/突出金属光泽）"
          className="nodrag nopan w-full rounded-lg bg-background border border-border px-2 py-1 text-[11px] text-foreground focus:outline-none focus:border-primary"
        />
      </div>

      <button
        type="button"
        disabled={!project || busy}
        onClick={() => actions.onGenerateThreeViews(instruction)}
        className="nodrag nopan w-full py-1.5 rounded-lg bg-primary text-white text-[11px] font-semibold hover:opacity-90 disabled:opacity-40 inline-flex items-center justify-center gap-1.5"
      >
        {busy ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />}
        {completedViews.length > 0 ? "重新生成三视图" : "生成商品三视图"}
      </button>

      <Handle type="source" position={Position.Right} className="!w-3 !h-3 !bg-primary !border-2 !border-background" />
    </div>
  );
}

/* ==================== 3. Story Blueprint & Script Node ==================== */
function BlueprintNode({ data }: NodeProps<Node<BaseNodeData>>) {
  const { project, actions } = data;
  const bp = project?.story_blueprint;
  const busyBp = actions.busyMap["blueprint"];
  const busyScript = actions.busyMap["script"];

  return (
    <div className="w-[290px] rounded-2xl border border-border bg-elevated/95 shadow-lg backdrop-blur p-3.5 space-y-2.5">
      <Handle type="target" position={Position.Left} className="!w-3 !h-3 !bg-primary !border-2 !border-background" />
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-violet-500/15 text-violet-400 text-[11px] font-semibold">
          <Clapperboard size={11} /> 3. 剧情 & 分镜策划
        </span>
        <StatusBadge
          busy={busyBp || busyScript}
          done={Boolean(project?.shots?.length)}
          labelDone={`${project?.shots?.length || 0} 个分镜`}
          labelPending="待策划"
        />
      </div>

      {bp?.logline ? (
        <div className="text-[11px] text-text-secondary bg-background/70 border border-border/70 rounded-lg p-2 space-y-1">
          <div className="font-semibold text-foreground line-clamp-2">{bp.logline}</div>
          <div className="text-[10px] text-text-muted flex items-center gap-2">
            <span>{bp.genre || "故事短片"}</span>
            <span>·</span>
            <span>角色 {bp.characters?.length || 0}</span>
            <span>·</span>
            <span>场景 {bp.scenes?.length || 0}</span>
          </div>
        </div>
      ) : (
        <div className="h-16 rounded-xl border border-dashed border-border bg-background/50 flex items-center justify-center text-[11px] text-text-muted px-3 text-center">
          AI 自动规划剧情节拍、人物场景与带货分镜脚本
        </div>
      )}

      <select
        value={actions.scriptStyle}
        onChange={(e) => actions.setScriptStyle(e.target.value as ScriptStyle)}
        className="nodrag nopan w-full rounded-lg bg-background border border-border px-2 py-1 text-[11px] text-foreground focus:outline-none focus:border-primary"
      >
        <option value="story_drama">风格：剧情故事带货（推荐）</option>
        <option value="pain_point">风格：痛点反转种草</option>
        <option value="feature_review">风格：硬核功能实测</option>
        <option value="viral_recommend">风格：爆款节奏安利</option>
      </select>

      <div className="grid grid-cols-2 gap-1.5">
        <button
          type="button"
          disabled={!project || busyBp}
          onClick={() => actions.onGenerateBlueprint()}
          className="nodrag nopan py-1.5 px-2 rounded-lg bg-background border border-border text-[11px] font-medium hover:border-primary/50 hover:text-primary disabled:opacity-40 inline-flex items-center justify-center gap-1"
        >
          {busyBp ? <Loader2 size={11} className="animate-spin" /> : <Wand2 size={11} />}
          {bp ? "重构蓝图" : "策划蓝图"}
        </button>
        <button
          type="button"
          disabled={!project || busyScript}
          onClick={() => actions.onGenerateScript()}
          className="nodrag nopan py-1.5 px-2 rounded-lg bg-primary text-white text-[11px] font-semibold hover:opacity-90 disabled:opacity-40 inline-flex items-center justify-center gap-1"
        >
          {busyScript ? <Loader2 size={11} className="animate-spin" /> : <FileText size={11} />}
          {project?.shots?.length ? "重生分镜" : "生成分镜"}
        </button>
      </div>

      <Handle type="source" position={Position.Right} className="!w-3 !h-3 !bg-primary !border-2 !border-background" />
    </div>
  );
}

/* ==================== 4. Individual Shot Node (Parallel Branches) ==================== */
function ShotNode({ data }: NodeProps<Node<ShotNodeData>>) {
  const { project, actions, shot, isPlaceholder } = data;
  const [showRewrite, setShowRewrite] = useState(false);
  const [rewriteText, setRewriteText] = useState("");

  if (isPlaceholder || !shot) {
    return (
      <div className="w-[270px] rounded-2xl border border-dashed border-border bg-elevated/70 p-4 space-y-2 text-center">
        <Handle type="target" position={Position.Left} className="!w-3 !h-3 !bg-border !border-2 !border-background" />
        <div className="text-xs font-semibold text-text-secondary">分镜节点区</div>
        <div className="text-[11px] text-text-muted leading-relaxed">
          点击左侧「生成分镜」后，每个镜头都会以独立卡片节点展开在这里，支持逐镜抽卡生图与改写。
        </div>
        <Handle type="source" position={Position.Right} className="!w-3 !h-3 !bg-border !border-2 !border-background" />
      </div>
    );
  }

  const keyframeUrl = resolveEcommerceMediaUrl(shot.keyframe_image_path);
  const videoUrl = resolveEcommerceMediaUrl(shot.video_path);
  const busyKf = actions.busyMap[`kf-${shot.index}`] || shot.keyframe_status === "generating";
  const busyRw = actions.busyMap[`rw-${shot.index}`];

  return (
    <div className="w-[285px] rounded-2xl border border-border bg-elevated/95 shadow-lg backdrop-blur p-3 space-y-2">
      <Handle type="target" position={Position.Left} className="!w-3 !h-3 !bg-primary !border-2 !border-background" />

      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-500/15 text-amber-400 text-[11px] font-semibold truncate">
          镜 {shot.index + 1} · {shot.stage_label || shot.stage}
        </span>
        <div className="flex items-center gap-1.5 shrink-0">
          <span className="text-[10px] font-mono text-text-muted">{shot.duration_sec}s</span>
          <StatusBadge
            busy={busyKf || busyRw || shot.status === "generating"}
            done={Boolean(videoUrl || keyframeUrl)}
            error={shot.keyframe_status === "failed" || shot.status === "failed"}
            labelDone={videoUrl ? "视频就绪" : "首帧就绪"}
            labelPending="待生图"
          />
        </div>
      </div>

      <div className="text-xs font-bold truncate" title={shot.title}>
        {shot.title || `分镜 ${shot.index + 1}`}
      </div>

      {/* Media Preview: Video takes priority if rendered, otherwise Keyframe */}
      {videoUrl ? (
        <video
          src={videoUrl}
          controls
          playsInline
          className="nodrag nopan w-full h-36 rounded-xl object-cover bg-black border border-border"
        />
      ) : keyframeUrl ? (
        <div
          onClick={() => actions.onPreviewImage(keyframeUrl, `镜 ${shot.index + 1}: ${shot.title}`)}
          className="nodrag relative w-full h-36 rounded-xl overflow-hidden border border-border bg-background cursor-pointer group"
        >
          <img src={keyframeUrl} alt={shot.title} className="w-full h-full object-cover" />
          <div className="absolute inset-0 bg-black/35 opacity-0 group-hover:opacity-100 flex items-center justify-center transition">
            <span className="px-2 py-1 rounded bg-black/70 text-[11px] text-white inline-flex items-center gap-1">
              <Maximize2 size={11} /> 查看大图
            </span>
          </div>
        </div>
      ) : (
        <div className="w-full h-24 rounded-xl border border-dashed border-border bg-background/60 flex flex-col items-center justify-center text-[11px] text-text-muted px-3 text-center">
          <span>尚未生成首帧画面</span>
          <span className="text-[10px] opacity-75 mt-0.5">{shot.shot_size} · {shot.camera_movement}</span>
        </div>
      )}

      {/* Narration / Prompt preview */}
      <div className="text-[11px] text-text-secondary bg-background/70 border border-border/60 rounded-lg px-2 py-1.5 line-clamp-2 leading-relaxed" title={shot.narration}>
        {shot.narration || shot.action_description || "（无口播文案）"}
      </div>

      {(shot.keyframe_error || shot.error) && (
        <div className="text-[11px] text-rose-400 bg-rose-500/10 border border-rose-500/30 rounded-lg p-2 break-words leading-snug">
          {shot.keyframe_error || shot.error}
        </div>
      )}

      {/* Inline AI Rewrite Input */}
      {showRewrite && (
        <div className="nodrag nopan flex items-center gap-1">
          <input
            value={rewriteText}
            onChange={(e) => setRewriteText(e.target.value)}
            placeholder="输入修改要求（如：换成特写慢镜头）"
            className="flex-1 min-w-0 rounded-lg bg-background border border-primary/50 px-2 py-1 text-[11px] text-foreground focus:outline-none"
          />
          <button
            type="button"
            disabled={!rewriteText.trim() || busyRw}
            onClick={async () => {
              await actions.onRewriteShot(shot.index, rewriteText.trim());
              setRewriteText("");
              setShowRewrite(false);
            }}
            className="px-2 py-1 rounded-lg bg-primary text-white text-[11px] font-medium disabled:opacity-40"
          >
            {busyRw ? "..." : "改写"}
          </button>
        </div>
      )}

      <div className="grid grid-cols-2 gap-1.5">
        <button
          type="button"
          disabled={!project || busyKf}
          onClick={() => actions.onGenerateShotKeyframe(shot.index)}
          className="nodrag nopan py-1.5 px-2 rounded-lg bg-primary/15 text-primary border border-primary/30 text-[11px] font-medium hover:bg-primary/25 disabled:opacity-40 inline-flex items-center justify-center gap-1"
        >
          {busyKf ? <Loader2 size={11} className="animate-spin" /> : <RefreshCw size={11} />}
          {keyframeUrl ? "重抽首帧" : "生成首帧"}
        </button>
        <button
          type="button"
          disabled={!project || busyRw}
          onClick={() => setShowRewrite((v) => !v)}
          className="nodrag nopan py-1.5 px-2 rounded-lg bg-background border border-border text-[11px] text-text-secondary hover:text-foreground hover:border-primary/40 inline-flex items-center justify-center gap-1"
        >
          <Wand2 size={11} /> AI 改写
        </button>
      </div>

      <Handle type="source" position={Position.Right} className="!w-3 !h-3 !bg-primary !border-2 !border-background" />
    </div>
  );
}

/* ==================== 5. Final Render & Export Node ==================== */
function RenderNode({ data }: NodeProps<Node<BaseNodeData>>) {
  const { project, actions } = data;
  const isRendering = Boolean(
    project &&
      ["queued", "generating_audio", "generating_videos", "composing"].includes(project.render_status)
  );
  const finalUrl = resolveEcommerceMediaUrl(project?.final_video_path);
  const busyAllKf = actions.busyMap["all-kf"];

  return (
    <div className="w-[300px] rounded-2xl border border-emerald-500/40 bg-elevated/95 shadow-xl backdrop-blur p-3.5 space-y-2.5">
      <Handle type="target" position={Position.Left} className="!w-3 !h-3 !bg-emerald-400 !border-2 !border-background" />

      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-400 text-[11px] font-semibold">
          <Film size={11} /> 5. 成片合成 & 导出
        </span>
        <StatusBadge
          busy={isRendering || actions.busyMap["render"]}
          done={Boolean(finalUrl)}
          error={project?.render_status === "failed"}
          labelDone="已出片"
          labelPending="待合成"
        />
      </div>

      {finalUrl ? (
        <video
          src={finalUrl}
          controls
          playsInline
          className="nodrag nopan w-full h-44 rounded-xl bg-black border border-border object-contain"
        />
      ) : (
        <div className="h-24 rounded-xl border border-dashed border-border bg-background/50 flex flex-col items-center justify-center text-[11px] text-text-muted px-3 text-center">
          <span>汇集所有分镜 → I2V 图生视频 + 配音字幕 + FFmpeg 成片</span>
        </div>
      )}

      {isRendering && project && (
        <div className="space-y-1">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-amber-400 truncate">{project.render_message || "正在合成中..."}</span>
            <span className="font-mono text-text-secondary">{project.render_progress}%</span>
          </div>
          <div className="w-full h-1.5 rounded-full bg-background overflow-hidden">
            <div
              className="h-full bg-primary transition-all duration-300"
              style={{ width: `${Math.max(5, project.render_progress)}%` }}
            />
          </div>
        </div>
      )}

      {project?.render_error && (
        <div className="text-[11px] text-rose-400 bg-rose-500/10 border border-rose-500/30 rounded-lg p-2 break-words">
          {project.render_error}
        </div>
      )}

      <div className="space-y-1.5">
        <select
          value={actions.videoModel}
          onChange={(e) => actions.setVideoModel(e.target.value)}
          className="nodrag nopan w-full rounded-lg bg-background border border-border px-2 py-1 text-[11px] text-foreground focus:outline-none focus:border-primary"
        >
          {(actions.capabilities?.available_video_models || [{ id: "wan2.7-video", label: "Wan 2.7 Video" }]).map(
            (m) => (
              <option key={m.id} value={m.id}>
                视频：{m.label}
              </option>
            )
          )}
        </select>
        <select
          value={actions.ttsVoice}
          onChange={(e) => actions.setTtsVoice(e.target.value)}
          className="nodrag nopan w-full rounded-lg bg-background border border-border px-2 py-1 text-[11px] text-foreground focus:outline-none focus:border-primary"
        >
          {(actions.capabilities?.available_tts_voices || [{ id: "longanhuan", label: "龙安欢（带货女声）" }]).map(
            (v) => (
              <option key={v.id} value={v.id}>
                配音：{v.label}
              </option>
            )
          )}
        </select>
        <label className="nodrag nopan flex items-center justify-between text-[11px] text-text-secondary px-0.5 cursor-pointer">
          <span>同时导出剪映草稿</span>
          <input
            type="checkbox"
            checked={actions.exportJianying}
            onChange={(e) => actions.setExportJianying(e.target.checked)}
            className="accent-primary"
          />
        </label>
      </div>

      <div className="grid grid-cols-2 gap-1.5">
        <button
          type="button"
          disabled={!project || !project.shots?.length || busyAllKf}
          onClick={() => actions.onGenerateAllKeyframes()}
          className="nodrag nopan py-1.5 px-2 rounded-lg bg-background border border-border text-[11px] font-medium hover:border-primary/50 hover:text-primary disabled:opacity-40 inline-flex items-center justify-center gap-1"
        >
          {busyAllKf ? <Loader2 size={11} className="animate-spin" /> : <ImageIcon size={11} />}
          批量首帧
        </button>
        <button
          type="button"
          disabled={!project || !project.shots?.length || isRendering || actions.busyMap["render"]}
          onClick={() => actions.onStartRender()}
          className="nodrag nopan py-1.5 px-2 rounded-lg bg-emerald-500 text-white text-[11px] font-semibold hover:opacity-90 disabled:opacity-40 inline-flex items-center justify-center gap-1"
        >
          {isRendering ? <Loader2 size={11} className="animate-spin" /> : <Play size={11} />}
          合成成片
        </button>
      </div>

      {finalUrl && (
        <a
          href={finalUrl}
          download
          target="_blank"
          rel="noreferrer"
          className="nodrag nopan w-full py-1.5 rounded-lg bg-background border border-emerald-500/40 text-emerald-400 text-[11px] font-medium hover:bg-emerald-500/10 inline-flex items-center justify-center gap-1.5"
        >
          <Download size={12} /> 下载带货成片 MP4
        </a>
      )}
    </div>
  );
}

const NODE_TYPES = {
  productNode: ProductNode,
  threeViewNode: ThreeViewNode,
  blueprintNode: BlueprintNode,
  shotNode: ShotNode,
  renderNode: RenderNode,
};

/* ==================== Inner Flow Canvas ==================== */
function InnerCanvasWorkspace({
  project,
  capabilities,
  useMockMode,
  onProjectUpdated,
  onProjectCreated,
  onOpenClassicStep,
}: EcommerceCanvasWorkspaceProps) {
  const { fitView } = useReactFlow();
  const [busyMap, setBusyMap] = useState<Record<string, boolean>>({});
  const [imageModel, setImageModel] = useState(project?.image_model || "wan2.7-image");
  const [videoModel, setVideoModel] = useState(project?.video_model || "wan2.7-video");
  const [ttsVoice, setTtsVoice] = useState(project?.tts_voice || "longanhuan");
  const [scriptStyle, setScriptStyle] = useState<ScriptStyle>(project?.script_style || "story_drama");
  const [exportJianying, setExportJianying] = useState(true);
  const [previewImg, setPreviewImg] = useState<{ url: string; caption?: string } | null>(null);

  // Preserve manual node positions across project updates
  const userPositionsRef = useRef<Record<string, { x: number; y: number }>>({});
  const lastProjectIdRef = useRef<string | null>(null);

  useEffect(() => {
    if (project) {
      setImageModel(
        project.image_model && project.image_model !== "mock"
          ? project.image_model
          : capabilities?.recommended_image_model && capabilities.recommended_image_model !== "mock"
          ? capabilities.recommended_image_model
          : "image-01"
      );
      setVideoModel(
        project.video_model && project.video_model !== "mock"
          ? project.video_model
          : capabilities?.recommended_video_model && capabilities.recommended_video_model !== "mock"
          ? capabilities.recommended_video_model
          : "MiniMax-Hailuo-2.3"
      );
      setTtsVoice(
        project.tts_voice || capabilities?.recommended_tts_voice || "minimax:female-shaonv"
      );
      setScriptStyle(project.script_style || "story_drama");
    } else if (capabilities) {
      if (capabilities.recommended_image_model && capabilities.recommended_image_model !== "mock") {
        setImageModel(capabilities.recommended_image_model);
      }
      if (capabilities.recommended_video_model && capabilities.recommended_video_model !== "mock") {
        setVideoModel(capabilities.recommended_video_model);
      }
      if (capabilities.recommended_tts_voice) {
        setTtsVoice(capabilities.recommended_tts_voice);
      }
    }
    if (lastProjectIdRef.current !== (project?.id || null)) {
      userPositionsRef.current = {};
      lastProjectIdRef.current = project?.id || null;
      setTimeout(() => fitView({ padding: 0.16, duration: 350 }), 80);
    }
  }, [project, capabilities, fitView]);

  const runBusy = useCallback(async (key: string, fn: () => Promise<void>) => {
    setBusyMap((prev) => ({ ...prev, [key]: true }));
    try {
      await fn();
    } finally {
      setBusyMap((prev) => ({ ...prev, [key]: false }));
    }
  }, []);

  const actions: CanvasActions = useMemo(
    () => ({
      busyMap,
      capabilities,
      useMockMode,
      imageModel,
      setImageModel,
      videoModel,
      setVideoModel,
      ttsVoice,
      setTtsVoice,
      scriptStyle,
      setScriptStyle,
      exportJianying,
      setExportJianying,
      onOpenClassicStep,
      onPreviewImage: (url, caption) => setPreviewImg({ url, caption }),

      onCreateFromLink: async (linkText, title, price) => {
        await runBusy("create", async () => {
          const created = await ecommerceApi.createFromLink({
            link_or_text: linkText.trim() || title?.trim() || "新品商品",
            title: title?.trim() || undefined,
            price: price?.trim() || undefined,
            use_mock: useMockMode,
          });
          onProjectCreated(created);
          toast.success("已解析商品并展开画布");
        });
      },

      onUploadMainImage: async (file) => {
        if (!project) return;
        await runBusy("upload", async () => {
          const updated = await ecommerceApi.uploadImage(project.id, file, "main");
          onProjectUpdated(updated);
          toast.success("主图已上传");
        });
      },

      onReparse: async () => {
        if (!project) return;
        await runBusy("reparse", async () => {
          const updated = await ecommerceApi.reparseProject(project.id);
          onProjectUpdated(updated);
          toast.success("链接已重新解析");
        });
      },

      onExtractPoints: async () => {
        if (!project) return;
        await runBusy("extract", async () => {
          const updated = await ecommerceApi.extractSellingPoints(project.id, useMockMode);
          onProjectUpdated(updated);
          toast.success("卖点提炼完成");
        });
      },

      onGenerateThreeViews: async (instruction) => {
        if (!project) return;
        await runBusy("threeviews", async () => {
          const updated = await ecommerceApi.generateThreeViews(project.id, {
            image_model: imageModel,
            custom_instruction: instruction?.trim() || undefined,
            use_mock: useMockMode,
          });
          onProjectUpdated(updated);
          toast.success("三视图已生成");
        });
      },

      onGenerateBlueprint: async () => {
        if (!project) return;
        await runBusy("blueprint", async () => {
          const updated = await ecommerceApi.generateBlueprint(project.id, {
            use_mock: useMockMode,
          });
          onProjectUpdated(updated);
          toast.success("剧情蓝图已生成");
        });
      },

      onGenerateScript: async () => {
        if (!project) return;
        await runBusy("script", async () => {
          const updated = await ecommerceApi.generateScript(project.id, {
            script_style: scriptStyle,
            use_mock: useMockMode,
          });
          onProjectUpdated(updated);
          toast.success(`已生成 ${updated.shots.length} 个分镜节点`);
          setTimeout(() => fitView({ padding: 0.14, duration: 400 }), 120);
        });
      },

      onGenerateShotKeyframe: async (shotIndex) => {
        if (!project) return;
        await runBusy(`kf-${shotIndex}`, async () => {
          const updated = await ecommerceApi.generateShotKeyframes(project.id, {
            image_model: imageModel,
            shot_indices: [shotIndex],
            use_mock: useMockMode,
          });
          onProjectUpdated(updated);
          toast.success(`分镜 ${shotIndex + 1} 首帧已更新`);
        });
      },

      onGenerateAllKeyframes: async () => {
        if (!project || !project.shots.length) return;
        await runBusy("all-kf", async () => {
          const updated = await ecommerceApi.generateShotKeyframes(project.id, {
            image_model: imageModel,
            use_mock: useMockMode,
          });
          onProjectUpdated(updated);
          toast.success("全部首帧生成完成");
        });
      },

      onRewriteShot: async (shotIndex, instruction) => {
        if (!project) return;
        await runBusy(`rw-${shotIndex}`, async () => {
          const updated = await ecommerceApi.rewriteShot(project.id, shotIndex, instruction, useMockMode);
          onProjectUpdated(updated);
          toast.success(`分镜 ${shotIndex + 1} 已按指令改写`);
        });
      },

      onStartRender: async () => {
        if (!project) return;
        await runBusy("render", async () => {
          const updated = await ecommerceApi.startRender(project.id, {
            video_model: videoModel,
            tts_voice: ttsVoice,
            aspect_ratio: project.aspect_ratio || "9:16",
            export_jianying_draft: exportJianying,
            use_mock: useMockMode,
          });
          onProjectUpdated(updated);
          toast.success("已提交成片合成任务");
        });
      },
    }),
    [
      busyMap,
      capabilities,
      useMockMode,
      imageModel,
      videoModel,
      ttsVoice,
      scriptStyle,
      exportJianying,
      project,
      runBusy,
      onProjectCreated,
      onProjectUpdated,
      onOpenClassicStep,
      fitView,
    ]
  );

  // Build graph nodes & edges from live project state
  const { computedNodes, computedEdges } = useMemo(() => {
    const pos = (id: string, fallback: { x: number; y: number }) => userPositionsRef.current[id] || fallback;
    const shots = project?.shots || [];
    const shotCount = Math.max(1, shots.length);
    const shotStepY = 330;
    const totalShotsHeight = (shotCount - 1) * shotStepY;
    const centerY = Math.max(180, totalShotsHeight / 2);

    const n: Node[] = [
      {
        id: "product",
        type: "productNode",
        position: pos("product", { x: 40, y: centerY - 20 }),
        data: { project, actions },
      },
      {
        id: "threeview",
        type: "threeViewNode",
        position: pos("threeview", { x: 410, y: centerY - 190 }),
        data: { project, actions },
      },
      {
        id: "blueprint",
        type: "blueprintNode",
        position: pos("blueprint", { x: 410, y: centerY + 150 }),
        data: { project, actions },
      },
    ];

    const isRendering = Boolean(
      project &&
        ["queued", "generating_audio", "generating_videos", "composing"].includes(project.render_status)
    );

    const e: Edge[] = [
      {
        id: "e-prod-3v",
        source: "product",
        target: "threeview",
        animated: Boolean(busyMap["threeviews"]),
        style: { strokeWidth: 2 },
      },
      {
        id: "e-prod-bp",
        source: "product",
        target: "blueprint",
        animated: Boolean(busyMap["blueprint"] || busyMap["script"]),
        style: { strokeWidth: 2 },
      },
    ];

    if (shots.length === 0) {
      n.push({
        id: "shot-placeholder",
        type: "shotNode",
        position: pos("shot-placeholder", { x: 790, y: centerY }),
        data: { project, actions, isPlaceholder: true },
      });
      e.push(
        { id: "e-3v-ph", source: "threeview", target: "shot-placeholder", style: { strokeDasharray: "5 5" } },
        { id: "e-bp-ph", source: "blueprint", target: "shot-placeholder", style: { strokeDasharray: "5 5" } },
        { id: "e-ph-rd", source: "shot-placeholder", target: "render", style: { strokeDasharray: "5 5" } }
      );
    } else {
      shots.forEach((shot, i) => {
        const sid = `shot-${shot.index}`;
        const y = i * shotStepY + 20;
        n.push({
          id: sid,
          type: "shotNode",
          position: pos(sid, { x: 790, y }),
          data: { project, actions, shot },
        });
        const kfBusy = Boolean(busyMap[`kf-${shot.index}`] || busyMap["all-kf"] || shot.keyframe_status === "generating");
        e.push(
          {
            id: `e-3v-${sid}`,
            source: "threeview",
            target: sid,
            animated: kfBusy,
            style: { strokeWidth: 1.8, opacity: 0.75 },
          },
          {
            id: `e-bp-${sid}`,
            source: "blueprint",
            target: sid,
            animated: kfBusy,
            style: { strokeWidth: 1.8 },
          },
          {
            id: `e-${sid}-render`,
            source: sid,
            target: "render",
            animated: isRendering || shot.status === "generating",
            style: { strokeWidth: 2 },
          }
        );
      });
    }

    n.push({
      id: "render",
      type: "renderNode",
      position: pos("render", { x: 1170, y: centerY - 30 }),
      data: { project, actions },
    });

    return { computedNodes: n, computedEdges: e };
  }, [project, actions, busyMap]);

  const [nodes, setNodes, onNodesChange] = useNodesState(computedNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(computedEdges);

  useEffect(() => {
    setNodes(computedNodes);
    setEdges(computedEdges);
  }, [computedNodes, computedEdges, setNodes, setEdges]);

  const handleNodeDragStop = useCallback((_event: unknown, node: Node) => {
    userPositionsRef.current[node.id] = node.position;
  }, []);

  const handleAutoLayout = () => {
    userPositionsRef.current = {};
    setNodes(computedNodes);
    setTimeout(() => fitView({ padding: 0.15, duration: 350 }), 60);
  };

  return (
    <div className="relative flex-1 w-full h-full min-h-0">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onNodeDragStop={handleNodeDragStop}
        nodeTypes={NODE_TYPES}
        fitView
        fitViewOptions={{ padding: 0.16 }}
        minZoom={0.25}
        maxZoom={1.6}
        proOptions={{ hideAttribution: true }}
        className="bg-background"
      >
        <Background variant={BackgroundVariant.Dots} gap={22} size={1.2} color="rgba(148,163,184,0.28)" />
        <Controls className="!bg-elevated !border-border !rounded-xl overflow-hidden [&>button]:!bg-elevated [&>button]:!border-border [&>button]:!text-foreground" />
        <MiniMap
          pannable
          zoomable
          className="!bg-elevated/90 !border !border-border !rounded-xl"
          nodeColor={() => "rgba(99,102,241,0.55)"}
          maskColor="rgba(0,0,0,0.25)"
        />

        <Panel position="top-left" className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleAutoLayout}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-elevated/95 border border-border text-xs font-medium text-foreground hover:border-primary/50 shadow-sm backdrop-blur"
          >
            <LayoutGrid size={13} /> 自动整理画布
          </button>
          {project && project.shots.length > 0 && (
            <>
              <button
                type="button"
                disabled={busyMap["all-kf"]}
                onClick={() => actions.onGenerateAllKeyframes()}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-elevated/95 border border-primary/40 text-xs font-medium text-primary hover:bg-primary/10 disabled:opacity-40 shadow-sm backdrop-blur"
              >
                {busyMap["all-kf"] ? <Loader2 size={13} className="animate-spin" /> : <ImageIcon size={13} />}
                一键生成全部首帧
              </button>
              <button
                type="button"
                disabled={busyMap["render"]}
                onClick={() => actions.onStartRender()}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-500 text-white text-xs font-semibold hover:opacity-90 disabled:opacity-40 shadow-sm"
              >
                <Play size={13} /> 一键合成成片
              </button>
            </>
          )}
        </Panel>
      </ReactFlow>

      {/* Lightbox Image Preview */}
      {previewImg && (
        <div
          onClick={() => setPreviewImg(null)}
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-6"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="relative max-w-4xl max-h-[88vh] flex flex-col items-center gap-3"
          >
            <button
              type="button"
              onClick={() => setPreviewImg(null)}
              className="absolute -top-3 -right-3 w-8 h-8 rounded-full bg-elevated border border-border flex items-center justify-center text-foreground hover:bg-rose-500 hover:text-white transition"
            >
              <X size={15} />
            </button>
            <img
              src={previewImg.url}
              alt={previewImg.caption || "Preview"}
              className="max-h-[80vh] max-w-full rounded-2xl border border-border shadow-2xl object-contain bg-black"
            />
            {previewImg.caption && (
              <div className="text-xs text-white/90 bg-black/60 px-3 py-1 rounded-full">{previewImg.caption}</div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default function EcommerceCanvasWorkspace(props: EcommerceCanvasWorkspaceProps) {
  return (
    <ReactFlowProvider>
      <InnerCanvasWorkspace {...props} />
    </ReactFlowProvider>
  );
}
