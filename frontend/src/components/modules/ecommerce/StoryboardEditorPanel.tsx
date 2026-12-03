"use client";

import { useState, useEffect } from "react";
import {
  FileText,
  Sparkles,
  Save,
  Loader2,
  Plus,
  Trash2,
  ArrowUp,
  ArrowDown,
  AlertTriangle,
  Wand2,
  Image as ImageIcon,
  CheckCircle2,
  RefreshCw,
} from "lucide-react";
import clsx from "clsx";
import {
  ecommerceApi,
  resolveEcommerceMediaUrl,
  type EcommerceProject,
  type EcommerceShot,
  type ScriptStyle,
} from "@/lib/ecommerceApi";
import { toast } from "@/store/toastStore";

interface Props {
  project: EcommerceProject;
  imageModel: string;
  useMockMode: boolean;
  onProjectUpdated: (proj: EcommerceProject) => void;
  onLockAndProceed: () => void;
}

const SCRIPT_MODE_OPTIONS: { id: ScriptStyle; name: string; desc: string }[] = [
  { id: "story_drama", name: "按第 3 步剧情大纲展开", desc: "严格遵循您的自定义节拍、角色对白与场景" },
  { id: "custom", name: "自由编导模式", desc: "完全自由组合分镜，不套固定模板" },
  { id: "pain_point", name: "痛点共鸣种草", desc: "快速生成经典痛点转化结构" },
  { id: "feature_review", name: "硬核功能测评", desc: "快速生成卖点实测拆解结构" },
  { id: "viral_recommend", name: "爆款好物安利", desc: "快速生成生活种草口吻结构" },
];

export default function StoryboardEditorPanel({
  project,
  imageModel,
  useMockMode,
  onProjectUpdated,
  onLockAndProceed,
}: Props) {
  const [shots, setShots] = useState<EcommerceShot[]>(project.shots || []);
  const [scriptStyle, setScriptStyle] = useState<ScriptStyle>(
    project.story_blueprint?.beats?.length ? "story_drama" : project.script_style || "story_drama"
  );
  const [targetDuration, setTargetDuration] = useState(25);
  const [extraReq, setExtraReq] = useState("");
  const [rewriteInputs, setRewriteInputs] = useState<Record<number, string>>({});
  const [rewritingIndex, setRewritingIndex] = useState<number | null>(null);
  const [generatingKfIndex, setGeneratingKfIndex] = useState<number | "all" | null>(null);
  const [isGeneratingScript, setIsGeneratingScript] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    setShots(project.shots || []);
  }, [project.id, project.shots]);

  const characters = project.story_blueprint?.characters || [];
  const scenes = project.story_blueprint?.scenes || [];

  const handleGenerateScript = async () => {
    setIsGeneratingScript(true);
    try {
      const updated = await ecommerceApi.generateScript(project.id, {
        script_style: scriptStyle,
        target_duration_sec: targetDuration,
        extra_requirements: extraReq.trim() || undefined,
        use_mock: useMockMode,
      });
      onProjectUpdated(updated);
      setShots(updated.shots || []);
      toast.success(`已按策划生成 ${updated.shots.length} 镜分镜脚本`);
    } catch (err) {
      console.error(err);
      toast.error("分镜脚本生成失败");
    } finally {
      setIsGeneratingScript(false);
    }
  };

  const handleSaveShots = async (lockScript?: boolean): Promise<EcommerceProject | null> => {
    setIsSaving(true);
    try {
      const updated = await ecommerceApi.updateShots(project.id, shots, lockScript);
      onProjectUpdated(updated);
      setShots(updated.shots || []);
      toast.success(lockScript ? "脚本已定稿锁定！" : "分镜脚本修改已保存并完成违禁词复检");
      return updated;
    } catch (err) {
      console.error(err);
      toast.error("保存分镜脚本失败");
      return null;
    } finally {
      setIsSaving(false);
    }
  };

  const handleRewriteShot = async (shotIndex: number) => {
    const instruction = (rewriteInputs[shotIndex] || "").trim();
    if (!instruction) {
      toast.error("请先输入本镜的 AI 改写指令（例如：增加反转笑点、加特写镜头）");
      return;
    }
    setRewritingIndex(shotIndex);
    try {
      await ecommerceApi.updateShots(project.id, shots);
      const updated = await ecommerceApi.rewriteShot(project.id, shotIndex, instruction, useMockMode);
      onProjectUpdated(updated);
      setShots(updated.shots || []);
      setRewriteInputs((prev) => ({ ...prev, [shotIndex]: "" }));
      toast.success(`AI 已完成第 ${shotIndex} 镜改写`);
    } catch (err) {
      console.error(err);
      toast.error("单镜 AI 改写失败");
    } finally {
      setRewritingIndex(null);
    }
  };

  const handleGenerateKeyframes = async (shotIndex?: number) => {
    setGeneratingKfIndex(shotIndex ?? "all");
    try {
      await ecommerceApi.updateShots(project.id, shots);
      const updated = await ecommerceApi.generateShotKeyframes(project.id, {
        image_model: useMockMode ? "mock" : imageModel,
        shot_indices: shotIndex ? [shotIndex] : undefined,
        use_mock: useMockMode,
      });
      onProjectUpdated(updated);
      setShots(updated.shots || []);
      toast.success(shotIndex ? `第 ${shotIndex} 镜 9:16 首帧图已生成` : "全部分镜 9:16 剧情首帧图已生成");
    } catch (err) {
      console.error(err);
      toast.error("分镜首帧图生成失败");
    } finally {
      setGeneratingKfIndex(null);
    }
  };

  const updateShot = <K extends keyof EcommerceShot>(idx: number, field: K, value: EcommerceShot[K]) => {
    setShots((prev) => prev.map((s, i) => (i === idx ? { ...s, [field]: value } : s)));
  };

  const addCustomShot = () => {
    const nextIndex = shots.length + 1;
    const defaultRefs = [
      ...(project.three_views.filter((v) => v.image_path).slice(0, 1).map((v) => v.image_path)),
      ...(project.main_images.slice(0, 1)),
    ].slice(0, 2);
    const newShot: EcommerceShot = {
      index: nextIndex,
      stage: `custom_${nextIndex}`,
      stage_label: `自定义镜头 ${nextIndex}`,
      title: `新增分镜 ${nextIndex}`,
      scene_id: scenes[0]?.id || null,
      character_ids: characters[0] ? [characters[0].id] : [],
      speaker_id: characters[0]?.id || null,
      dialogue_type: characters[0] ? "dialogue" : "voiceover",
      narration: "",
      action_description: "",
      emotion: "自然生动",
      shot_size: "中景",
      camera_movement: "平稳推进",
      keyframe_prompt: `竖屏9:16写实剧情画面，展示${project.title}，严格保持参考商品三视图外观一致`,
      visual_prompt: `竖屏9:16动态镜头，自然人物动作与商品交互，镜头平稳推进`,
      overlay_headline: "",
      overlay_subtext: "",
      ref_image_paths: defaultRefs,
      keyframe_status: "pending",
      duration_sec: 4.5,
      compliance_warnings: [],
      status: "pending",
    };
    setShots((prev) => [...prev, newShot]);
  };

  const moveShot = (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= shots.length) return;
    const copy = [...shots];
    [copy[idx], copy[target]] = [copy[target], copy[idx]];
    setShots(copy.map((s, i) => ({ ...s, index: i + 1 })));
  };

  const deleteShot = (idx: number) => {
    setShots((prev) => prev.filter((_, i) => i !== idx).map((s, i) => ({ ...s, index: i + 1 })));
  };

  const completedKeyframesCount = shots.filter((s) => s.keyframe_image_path).length;

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      {/* Top Toolbar */}
      <div className="rounded-2xl border border-border bg-elevated/40 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold flex items-center gap-2">
              <FileText size={18} className="text-primary" />
              分镜脚本精细编辑 & 云端生图首帧审核
              {project.story_blueprint?.script_locked && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-400 text-xs font-medium">
                  <CheckCircle2 size={12} /> 已定稿
                </span>
              )}
            </h2>
            <p className="text-xs text-text-muted mt-0.5">
              支持自由增删分镜、每镜单独召唤 AI 改写；先通过云端生图产出每镜 9:16 首帧确认画面，再进入视频生成
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={addCustomShot}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-border bg-background text-xs font-medium hover:border-primary"
            >
              <Plus size={14} /> 新增分镜
            </button>
            {shots.length > 0 && (
              <>
                <button
                  type="button"
                  disabled={isSaving}
                  onClick={() => handleSaveShots(false)}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-border bg-background text-xs font-medium hover:border-primary"
                >
                  <Save size={14} /> 保存脚本
                </button>
                <button
                  type="button"
                  disabled={generatingKfIndex !== null}
                  onClick={() => handleGenerateKeyframes()}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-primary/50 bg-primary/15 text-primary text-xs font-semibold hover:bg-primary/25 disabled:opacity-50"
                >
                  {generatingKfIndex === "all" ? (
                    <Loader2 size={14} className="animate-spin" />
                  ) : (
                    <ImageIcon size={14} />
                  )}
                  一键生图生成全部首帧 ({completedKeyframesCount}/{shots.length})
                </button>
              </>
            )}
            <button
              type="button"
              disabled={isGeneratingScript}
              onClick={handleGenerateScript}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-primary text-white text-xs font-semibold hover:opacity-90 disabled:opacity-50"
            >
              {isGeneratingScript ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
              {shots.length > 0 ? "AI 重新生成全套分镜" : "AI 按大纲生成分镜脚本"}
            </button>
          </div>
        </div>

        {/* Script mode & director requirements */}
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
          {SCRIPT_MODE_OPTIONS.map((opt) => (
            <button
              key={opt.id}
              type="button"
              onClick={() => setScriptStyle(opt.id)}
              className={clsx(
                "text-left p-2.5 rounded-xl border transition-all",
                scriptStyle === opt.id
                  ? "border-primary bg-primary/10"
                  : "border-border bg-background hover:border-primary/40"
              )}
            >
              <div className="text-xs font-semibold">{opt.name}</div>
              <div className="text-[11px] text-text-muted mt-0.5 line-clamp-2">{opt.desc}</div>
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div>
            <select
              value={targetDuration}
              onChange={(e) => setTargetDuration(Number(e.target.value))}
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs"
            >
              <option value={20}>参考总时长：约 20 秒</option>
              <option value={25}>参考总时长：约 25 秒</option>
              <option value={35}>参考总时长：约 35 秒</option>
              <option value={45}>参考总时长：约 45 秒（短剧带货）</option>
            </select>
          </div>
          <div className="md:col-span-3">
            <input
              type="text"
              value={extraReq}
              onChange={(e) => setExtraReq(e.target.value)}
              placeholder="补充编导指令（如：多一些人物近景表情反差、第 3 镜重点展示防水防油测试特写...）"
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs"
            />
          </div>
        </div>
      </div>

      {/* Shot List */}
      {shots.length === 0 ? (
        <div className="h-56 rounded-2xl border border-dashed border-border flex flex-col items-center justify-center text-sm text-text-muted gap-3">
          <FileText size={30} className="opacity-40" />
          <span>点击「AI 按大纲生成分镜脚本」，或点「新增分镜」从零自由编排</span>
        </div>
      ) : (
        <div className="space-y-4">
          {shots.map((shot, idx) => (
            <div
              key={`${shot.index}-${idx}`}
              className="rounded-2xl border border-border bg-elevated/40 p-4 space-y-3"
            >
              {/* Shot Header */}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="px-2.5 py-1 rounded-lg bg-primary/15 text-primary text-xs font-bold">
                    镜头 #{shot.index}
                  </span>
                  <input
                    type="text"
                    value={shot.stage_label}
                    onChange={(e) => updateShot(idx, "stage_label", e.target.value)}
                    className="w-32 rounded-lg border border-border bg-background px-2 py-1 text-xs font-medium"
                    placeholder="节拍标签"
                  />
                  <input
                    type="text"
                    value={shot.title}
                    onChange={(e) => updateShot(idx, "title", e.target.value)}
                    className="w-44 rounded-lg border border-border bg-background px-2.5 py-1 text-xs font-semibold"
                    placeholder="镜头标题"
                  />
                  <select
                    value={shot.dialogue_type}
                    onChange={(e) =>
                      updateShot(idx, "dialogue_type", e.target.value as "dialogue" | "voiceover" | "silent")
                    }
                    className="rounded-lg border border-border bg-background px-2 py-1 text-xs"
                  >
                    <option value="dialogue">角色对白</option>
                    <option value="voiceover">旁白口播</option>
                    <option value="silent">纯动作无台词</option>
                  </select>
                  {characters.length > 0 && (
                    <select
                      value={shot.speaker_id || ""}
                      onChange={(e) => updateShot(idx, "speaker_id", e.target.value || null)}
                      className="rounded-lg border border-border bg-background px-2 py-1 text-xs"
                    >
                      <option value="">默认旁白音色</option>
                      {characters.map((c) => (
                        <option key={c.id} value={c.id}>
                          说话人：{c.name}
                        </option>
                      ))}
                    </select>
                  )}
                  <input
                    type="text"
                    value={shot.shot_size}
                    onChange={(e) => updateShot(idx, "shot_size", e.target.value)}
                    className="w-20 rounded-lg border border-border bg-background px-2 py-1 text-xs"
                    placeholder="景别"
                  />
                  <input
                    type="number"
                    min={2}
                    max={10}
                    step={0.5}
                    value={shot.duration_sec}
                    onChange={(e) => updateShot(idx, "duration_sec", Number(e.target.value) || 4)}
                    className="w-16 rounded-lg border border-border bg-background px-2 py-1 text-xs"
                  />
                  <span className="text-xs text-text-muted">秒</span>
                </div>

                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => moveShot(idx, -1)}
                    className="p-1.5 rounded hover:bg-hover-bg text-text-muted"
                    title="上移镜头"
                  >
                    <ArrowUp size={14} />
                  </button>
                  <button
                    type="button"
                    onClick={() => moveShot(idx, 1)}
                    className="p-1.5 rounded hover:bg-hover-bg text-text-muted"
                    title="下移镜头"
                  >
                    <ArrowDown size={14} />
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteShot(idx)}
                    className="p-1.5 rounded hover:bg-rose-500/15 text-text-muted hover:text-rose-400"
                    title="删除镜头"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              </div>

              {shot.compliance_warnings.length > 0 && (
                <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300 space-y-0.5">
                  {shot.compliance_warnings.map((w, wi) => (
                    <div key={wi} className="flex items-center gap-1.5">
                      <AlertTriangle size={13} /> {w}
                    </div>
                  ))}
                </div>
              )}

              {/* Shot Main Grid */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                {/* Left: Dialogue, Action, Overlays */}
                <div className="lg:col-span-4 space-y-2">
                  <div>
                    <label className="block text-[11px] font-medium text-text-secondary mb-1">
                      台词 / 口播文案（配音 + 字幕）
                    </label>
                    <textarea
                      rows={3}
                      value={shot.narration}
                      onChange={(e) => updateShot(idx, "narration", e.target.value)}
                      className="w-full rounded-lg border border-border bg-background px-2.5 py-2 text-xs leading-relaxed"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-medium text-text-secondary mb-1">
                      人物表演动作 & 情绪
                    </label>
                    <input
                      type="text"
                      value={shot.action_description}
                      onChange={(e) => updateShot(idx, "action_description", e.target.value)}
                      placeholder="描述人物动作、表情与商品互动..."
                      className="w-full rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      value={shot.overlay_headline}
                      onChange={(e) => updateShot(idx, "overlay_headline", e.target.value)}
                      placeholder="顶部花字（可选）"
                      className="rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      value={shot.overlay_subtext}
                      onChange={(e) => updateShot(idx, "overlay_subtext", e.target.value)}
                      placeholder="副标卖点（可选）"
                      className="rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs"
                    />
                  </div>
                </div>

                {/* Middle: Keyframe Image Prompt + Video Motion Prompt + AI Single-Shot Rewrite */}
                <div className="lg:col-span-5 space-y-2">
                  <div>
                    <label className="block text-[11px] font-medium text-text-secondary mb-1">
                      云端生图首帧 Prompt（人物 + 场景 + 商品三视图）
                    </label>
                    <textarea
                      rows={2}
                      value={shot.keyframe_prompt}
                      onChange={(e) => updateShot(idx, "keyframe_prompt", e.target.value)}
                      className="w-full rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs leading-relaxed"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-medium text-text-secondary mb-1">
                      云端生视频动态 Prompt（动作表演 + 运镜语言）
                    </label>
                    <textarea
                      rows={2}
                      value={shot.visual_prompt}
                      onChange={(e) => updateShot(idx, "visual_prompt", e.target.value)}
                      className="w-full rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs leading-relaxed"
                    />
                  </div>
                  <div className="flex gap-2 pt-0.5">
                    <input
                      type="text"
                      value={rewriteInputs[shot.index] || ""}
                      onChange={(e) =>
                        setRewriteInputs((prev) => ({ ...prev, [shot.index]: e.target.value }))
                      }
                      placeholder="单镜 AI 改写指令（如：改成闺蜜惊讶特写、加强反差笑点）..."
                      className="flex-1 rounded-lg border border-primary/30 bg-background px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      disabled={rewritingIndex === shot.index}
                      onClick={() => handleRewriteShot(shot.index)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-primary/15 border border-primary/40 text-primary text-xs font-medium hover:bg-primary/25 disabled:opacity-50"
                    >
                      {rewritingIndex === shot.index ? (
                        <Loader2 size={12} className="animate-spin" />
                      ) : (
                        <Wand2 size={12} />
                      )}
                      AI 改写本镜
                    </button>
                  </div>
                </div>

                {/* Right: 9:16 Keyframe Preview + Generate Button + Ref Thumbs */}
                <div className="lg:col-span-3 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-medium text-text-secondary">
                      9:16 剧情首帧定格图
                    </span>
                    <button
                      type="button"
                      disabled={generatingKfIndex !== null}
                      onClick={() => handleGenerateKeyframes(shot.index)}
                      className="inline-flex items-center gap-1 text-[11px] text-primary hover:underline disabled:opacity-50"
                    >
                      <RefreshCw
                        size={11}
                        className={clsx(generatingKfIndex === shot.index && "animate-spin")}
                      />
                      {shot.keyframe_image_path ? "重绘首帧" : "云端生图"}
                    </button>
                  </div>

                  <div className="h-44 rounded-xl border border-border bg-background overflow-hidden flex items-center justify-center">
                    {shot.keyframe_image_path ? (
                      <img
                        src={`${resolveEcommerceMediaUrl(shot.keyframe_image_path)}?t=${encodeURIComponent(
                          project.updated_at
                        )}`}
                        alt={`镜头 ${shot.index} 首帧`}
                        className="w-full h-full object-contain"
                      />
                    ) : (
                      <div className="text-center px-3 text-[11px] text-text-muted space-y-1">
                        <ImageIcon size={20} className="mx-auto opacity-40" />
                        <p>点击「云端生图」预览本镜剧情首帧</p>
                      </div>
                    )}
                  </div>

                  {shot.ref_image_paths.length > 0 && (
                    <div className="flex items-center gap-1.5 overflow-x-auto">
                      <span className="text-[10px] text-text-muted flex-shrink-0">引用素材:</span>
                      {shot.ref_image_paths.slice(0, 3).map((rp, ri) => (
                        <img
                          key={ri}
                          src={resolveEcommerceMediaUrl(rp)}
                          alt="ref"
                          className="w-8 h-8 rounded border border-border object-cover flex-shrink-0"
                        />
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          ))}

          {/* Lock & Proceed Footer */}
          <div className="flex flex-wrap items-center justify-end gap-3 pt-2">
            <button
              type="button"
              disabled={isSaving}
              onClick={() => handleSaveShots(false)}
              className="px-4 py-2.5 rounded-xl border border-border bg-background text-xs font-medium hover:border-primary"
            >
              仅保存草稿
            </button>
            <button
              type="button"
              disabled={isSaving}
              onClick={async () => {
                const saved = await handleSaveShots(true);
                if (saved) onLockAndProceed();
              }}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-primary text-white text-sm font-semibold hover:opacity-90 disabled:opacity-50"
            >
              <CheckCircle2 size={16} />
              确认定稿脚本，进入第 5 步生成视频 →
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
