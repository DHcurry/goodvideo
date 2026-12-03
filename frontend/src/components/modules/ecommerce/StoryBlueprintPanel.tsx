"use client";

import { useState } from "react";
import {
  Sparkles,
  Plus,
  Trash2,
  ArrowUp,
  ArrowDown,
  Save,
  Loader2,
  Users,
  MapPin,
  Clapperboard,
  Wand2,
  RefreshCw,
} from "lucide-react";
import {
  ecommerceApi,
  resolveEcommerceMediaUrl,
  type CapabilitiesResponse,
  type EcommerceProject,
  type StoryBeat,
  type StoryBlueprint,
  type StoryCharacter,
  type StoryScene,
} from "@/lib/ecommerceApi";
import { toast } from "@/store/toastStore";

interface Props {
  project: EcommerceProject;
  capabilities: CapabilitiesResponse | null;
  imageModel: string;
  useMockMode: boolean;
  onProjectUpdated: (proj: EcommerceProject) => void;
  onNextStep: () => void;
}

const GENRE_PRESETS = [
  "生活反转喜剧带货",
  "情侣/闺蜜日常吐槽种草",
  "职场打工人救急小剧场",
  "宝妈/居家细节实测剧情",
  "悬疑反差开箱对比",
  "治愈系 Vlog 沉浸种草",
];

function createEmptyBlueprint(): StoryBlueprint {
  return {
    genre: "生活反转喜剧带货",
    tone: "真实生活感、轻松幽默、强共鸣",
    visual_style: "写实竖屏短视频电影感，自然光影，高质感商品细节",
    logline: "",
    product_integration: "",
    beats: [
      {
        id: "beat_1",
        title: "冲突开场",
        goal: "3秒制造真实生活痛点或尴尬事件",
        emotion: "崩溃 / 惊讶",
        product_role: "尚未亮相，先立冲突",
        duration_sec: 4,
      },
      {
        id: "beat_2",
        title: "反转植入",
        goal: "自然拿出商品解决难题，展示核心功能",
        emotion: "惊喜 / 爽感",
        product_role: "救场主角登场",
        duration_sec: 5,
      },
      {
        id: "beat_3",
        title: "自然种草收尾",
        goal: "借角色真实反应自然促单",
        emotion: "轻松 / 心动",
        product_role: "收尾种草",
        duration_sec: 4.5,
      },
    ],
    characters: [
      {
        id: "char_1",
        name: "林小满",
        role: "主角",
        persona: "真实接地气、爱分享实用好物",
        appearance: "26岁中国年轻女性，齐肩黑发，米白色针织衫，自然日常妆",
        voice_id: "longanhuan",
        model_id: "wan2.7-image",
        status: "pending",
      },
    ],
    scenes: [
      {
        id: "scene_1",
        name: "现代居家餐桌/生活空间",
        description: "明亮温馨的现代室内空间，原木桌面，自然窗光",
        lighting_mood: "温暖自然日光",
        model_id: "wan2.7-image",
        status: "pending",
      },
    ],
    script_locked: false,
  };
}

export default function StoryBlueprintPanel({
  project,
  capabilities,
  imageModel,
  useMockMode,
  onProjectUpdated,
  onNextStep,
}: Props) {
  const [bp, setBp] = useState<StoryBlueprint>(
    () => project.story_blueprint || createEmptyBlueprint()
  );
  const [userIdea, setUserIdea] = useState("");
  const [beatCount, setBeatCount] = useState(bp.beats.length || 5);
  const [refineInstruction, setRefineInstruction] = useState("");
  const [isGeneratingBp, setIsGeneratingBp] = useState(false);
  const [isRefiningBp, setIsRefiningBp] = useState(false);
  const [isGeneratingAssets, setIsGeneratingAssets] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  const voices = capabilities?.available_tts_voices || [
    { id: "longanhuan", label: "龙安欢 · 活力女声 (CosyVoice)", provider: "dashscope" },
    { id: "Cherry", label: "Cherry · 阳光女声 (Qwen3-TTS)", provider: "dashscope" },
    { id: "Ethan", label: "Ethan · 阳光男声 (Qwen3-TTS)", provider: "dashscope" },
    { id: "zh-CN-XiaoxiaoNeural", label: "晓晓 · 免费女声 (Edge-TTS)", provider: "edge" },
    { id: "zh-CN-YunxiNeural", label: "云希 · 免费男声 (Edge-TTS)", provider: "edge" },
  ];

  const handleSaveBlueprint = async (): Promise<EcommerceProject | null> => {
    setIsSaving(true);
    try {
      const updated = await ecommerceApi.updateProject(project.id, {
        story_blueprint: bp,
        use_mock: useMockMode,
      });
      onProjectUpdated(updated);
      if (updated.story_blueprint) setBp(updated.story_blueprint);
      toast.success("剧情大纲、角色与场景策划已保存");
      return updated;
    } catch (err) {
      console.error(err);
      toast.error("保存剧情策划失败");
      return null;
    } finally {
      setIsSaving(false);
    }
  };

  const handleAiGenerateBlueprint = async (isRefine: boolean) => {
    if (isRefine && !refineInstruction.trim()) {
      toast.error("请先输入希望 AI 如何修改/润色当前大纲的指令");
      return;
    }
    if (isRefine) setIsRefiningBp(true);
    else setIsGeneratingBp(true);
    try {
      // Persist current manual edits before refining
      if (isRefine) {
        await ecommerceApi.updateProject(project.id, { story_blueprint: bp });
      }
      const updated = await ecommerceApi.generateBlueprint(project.id, {
        genre: bp.genre,
        tone: bp.tone,
        visual_style: bp.visual_style,
        user_idea: userIdea.trim() || undefined,
        beat_count: beatCount,
        refine_instruction: isRefine ? refineInstruction.trim() : undefined,
        use_mock: useMockMode,
      });
      onProjectUpdated(updated);
      if (updated.story_blueprint) {
        setBp(updated.story_blueprint);
        setBeatCount(updated.story_blueprint.beats.length || 5);
      }
      if (isRefine) setRefineInstruction("");
      toast.success(isRefine ? "AI 已按您的指令润色大纲" : "AI 已生成定制化剧情大纲、角色与场景");
    } catch (err) {
      console.error(err);
      toast.error("AI 剧情策划生成失败");
    } finally {
      setIsGeneratingBp(false);
      setIsRefiningBp(false);
    }
  };

  const handleGenerateAssets = async (charId?: string, sceneId?: string) => {
    setIsGeneratingAssets(true);
    try {
      await ecommerceApi.updateProject(project.id, { story_blueprint: bp });
      const updated = await ecommerceApi.generateStoryAssets(project.id, {
        image_model: useMockMode ? "mock" : imageModel,
        character_ids: charId ? [charId] : sceneId ? [] : undefined,
        scene_ids: sceneId ? [sceneId] : charId ? [] : undefined,
        use_mock: useMockMode,
      });
      onProjectUpdated(updated);
      if (updated.story_blueprint) setBp(updated.story_blueprint);
      toast.success("角色定妆图与场景参考图已生成");
    } catch (err) {
      console.error(err);
      toast.error("生成角色/场景参考图失败");
    } finally {
      setIsGeneratingAssets(false);
    }
  };

  const addBeat = () => {
    const nextIdx = bp.beats.length + 1;
    const newBeat: StoryBeat = {
      id: `beat_${Date.now().toString(36)}`,
      title: `自定义节拍 ${nextIdx}`,
      goal: "描述本段剧情要发生的情节或反转",
      emotion: "自然生动",
      product_role: "自然互动展示",
      duration_sec: 4.5,
    };
    setBp({ ...bp, beats: [...bp.beats, newBeat] });
  };

  const updateBeat = (idx: number, patch: Partial<StoryBeat>) => {
    setBp({
      ...bp,
      beats: bp.beats.map((b, i) => (i === idx ? { ...b, ...patch } : b)),
    });
  };

  const moveBeat = (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= bp.beats.length) return;
    const copy = [...bp.beats];
    [copy[idx], copy[target]] = [copy[target], copy[idx]];
    setBp({ ...bp, beats: copy });
  };

  const removeBeat = (idx: number) => {
    setBp({ ...bp, beats: bp.beats.filter((_, i) => i !== idx) });
  };

  const addCharacter = () => {
    const ch: StoryCharacter = {
      id: `char_${Date.now().toString(36)}`,
      name: `角色 ${bp.characters.length + 1}`,
      role: "配角",
      persona: "真实自然、有生活气息",
      appearance: "25-30岁中国年轻人，休闲日常穿搭",
      voice_id: voices[bp.characters.length % voices.length]?.id || "longanhuan",
      model_id: imageModel,
      status: "pending",
    };
    setBp({ ...bp, characters: [...bp.characters, ch] });
  };

  const updateCharacter = (idx: number, patch: Partial<StoryCharacter>) => {
    setBp({
      ...bp,
      characters: bp.characters.map((c, i) => (i === idx ? { ...c, ...patch } : c)),
    });
  };

  const removeCharacter = (idx: number) => {
    setBp({ ...bp, characters: bp.characters.filter((_, i) => i !== idx) });
  };

  const addScene = () => {
    const sc: StoryScene = {
      id: `scene_${Date.now().toString(36)}`,
      name: `场景 ${bp.scenes.length + 1}`,
      description: "明亮整洁的生活/工作空间，突出主体质感",
      lighting_mood: "柔和自然光",
      model_id: imageModel,
      status: "pending",
    };
    setBp({ ...bp, scenes: [...bp.scenes, sc] });
  };

  const updateScene = (idx: number, patch: Partial<StoryScene>) => {
    setBp({
      ...bp,
      scenes: bp.scenes.map((s, i) => (i === idx ? { ...s, ...patch } : s)),
    });
  };

  const removeScene = (idx: number) => {
    setBp({ ...bp, scenes: bp.scenes.filter((_, i) => i !== idx) });
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      {/* 1. AI Story Brainstorm & Blueprint Core */}
      <section className="rounded-2xl border border-border bg-elevated/40 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold flex items-center gap-2">
              <Clapperboard size={18} className="text-primary" />
              剧情定位与大纲设计（完全自由定制 · AI 随时介入）
            </h2>
            <p className="text-xs text-text-muted mt-0.5">
              不限定单一套路：自由设定题材、风格、节拍数与创意点子，让 AI 帮你出大纲、润色或全部手写定制
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={isSaving}
              onClick={handleSaveBlueprint}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-border bg-background text-xs font-medium hover:border-primary"
            >
              <Save size={14} /> 保存策划
            </button>
            <button
              type="button"
              disabled={isGeneratingBp}
              onClick={() => handleAiGenerateBlueprint(false)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-primary text-white text-xs font-semibold hover:opacity-90 disabled:opacity-50"
            >
              {isGeneratingBp ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
              AI 生成剧情大纲 & 角色场景
            </button>
          </div>
        </div>

        {/* Genre preset chips */}
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs text-text-muted mr-1">灵感题材：</span>
          {GENRE_PRESETS.map((g) => (
            <button
              key={g}
              type="button"
              onClick={() => setBp({ ...bp, genre: g })}
              className={`px-2.5 py-1 rounded-full text-xs border transition-colors ${
                bp.genre === g
                  ? "border-primary bg-primary/15 text-primary font-medium"
                  : "border-border bg-background text-text-secondary hover:border-primary/40"
              }`}
            >
              {g}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <div className="md:col-span-4">
            <label className="block text-xs text-text-secondary mb-1">剧情题材（可自由填写）</label>
            <input
              type="text"
              value={bp.genre}
              onChange={(e) => setBp({ ...bp, genre: e.target.value })}
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs"
            />
          </div>
          <div className="md:col-span-4">
            <label className="block text-xs text-text-secondary mb-1">叙事调性 / 节奏</label>
            <input
              type="text"
              value={bp.tone}
              onChange={(e) => setBp({ ...bp, tone: e.target.value })}
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs"
            />
          </div>
          <div className="md:col-span-2">
            <label className="block text-xs text-text-secondary mb-1">期望节拍数</label>
            <select
              value={beatCount}
              onChange={(e) => setBeatCount(Number(e.target.value))}
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs"
            >
              {[3, 4, 5, 6, 7, 8].map((n) => (
                <option key={n} value={n}>
                  {n} 个节拍
                </option>
              ))}
            </select>
          </div>
          <div className="md:col-span-2">
            <label className="block text-xs text-text-secondary mb-1">视觉美学风格</label>
            <input
              type="text"
              value={bp.visual_style}
              onChange={(e) => setBp({ ...bp, visual_style: e.target.value })}
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs text-text-secondary mb-1">
              您的自定义创意想法（喂给 AI 编剧，如：情侣吃火锅泼到桌垫反转）
            </label>
            <input
              type="text"
              value={userIdea}
              onChange={(e) => setUserIdea(e.target.value)}
              placeholder="留空则由 AI 根据商品卖点自主构思高转化情节..."
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs"
            />
          </div>
          <div>
            <label className="block text-xs text-text-secondary mb-1">
              AI 增量修改/润色指令（对下方现有大纲提修改意见）
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                value={refineInstruction}
                onChange={(e) => setRefineInstruction(e.target.value)}
                placeholder="如：把反转设计得更夸张搞笑、减少硬广感..."
                className="flex-1 rounded-lg border border-border bg-background px-3 py-2 text-xs"
              />
              <button
                type="button"
                disabled={isRefiningBp}
                onClick={() => handleAiGenerateBlueprint(true)}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-lg border border-primary/50 bg-primary/10 text-primary text-xs font-medium hover:bg-primary/20 disabled:opacity-50"
              >
                {isRefiningBp ? <Loader2 size={13} className="animate-spin" /> : <Wand2 size={13} />}
                AI 润色
              </button>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
          <div>
            <label className="block text-xs text-text-secondary mb-1">故事梗概（Logline）</label>
            <textarea
              rows={2}
              value={bp.logline}
              onChange={(e) => setBp({ ...bp, logline: e.target.value })}
              placeholder="一句话概括剧情起承转合..."
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs leading-relaxed"
            />
          </div>
          <div>
            <label className="block text-xs text-text-secondary mb-1">商品自然植入策略</label>
            <textarea
              rows={2}
              value={bp.product_integration}
              onChange={(e) => setBp({ ...bp, product_integration: e.target.value })}
              placeholder="说明商品如何在情节中自然出现、化解冲突并展示卖点..."
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs leading-relaxed"
            />
          </div>
        </div>
      </section>

      {/* 2. Customizable Story Beats */}
      <section className="rounded-2xl border border-border bg-elevated/40 p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold">剧情节拍编排（Beats · 可自由增删与调整顺序）</h3>
            <p className="text-xs text-text-muted">下一步的分镜脚本将严格按照您定义的节拍逐一展开</p>
          </div>
          <button
            type="button"
            onClick={addBeat}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-border bg-background text-xs font-medium hover:border-primary"
          >
            <Plus size={13} /> 新增节拍
          </button>
        </div>

        <div className="space-y-2.5">
          {bp.beats.map((beat, idx) => (
            <div
              key={beat.id}
              className="rounded-xl border border-border bg-background/80 p-3 grid grid-cols-1 lg:grid-cols-12 gap-2.5 items-start"
            >
              <div className="lg:col-span-3 space-y-1.5 min-w-0">
                <div className="flex items-center gap-1.5 min-w-0">
                  <span className="px-2 py-0.5 rounded bg-primary/15 text-primary text-[11px] font-bold flex-shrink-0">
                    #{idx + 1}
                  </span>
                  <input
                    type="text"
                    value={beat.title}
                    onChange={(e) => updateBeat(idx, { title: e.target.value })}
                    className="flex-1 min-w-0 rounded border border-border bg-surface px-2 py-1 text-xs font-semibold"
                    placeholder="节拍名"
                  />
                </div>
                <div className="flex items-center gap-1.5 min-w-0">
                  <input
                    type="text"
                    value={beat.emotion}
                    onChange={(e) => updateBeat(idx, { emotion: e.target.value })}
                    className="flex-1 min-w-0 rounded border border-border bg-surface px-2 py-1 text-[11px]"
                    placeholder="情绪基调"
                  />
                  <input
                    type="number"
                    min={2}
                    max={10}
                    step={0.5}
                    value={beat.duration_sec}
                    onChange={(e) => updateBeat(idx, { duration_sec: Number(e.target.value) || 4 })}
                    className="w-14 flex-shrink-0 rounded border border-border bg-surface px-1.5 py-1 text-[11px]"
                    title="时长(秒)"
                  />
                  <span className="text-[11px] text-text-muted flex-shrink-0">秒</span>
                </div>
              </div>

              <div className="lg:col-span-5">
                <textarea
                  rows={2}
                  value={beat.goal}
                  onChange={(e) => updateBeat(idx, { goal: e.target.value })}
                  className="w-full rounded border border-border bg-surface px-2.5 py-1.5 text-xs"
                  placeholder="本节拍剧情目标与事件..."
                />
              </div>

              <div className="lg:col-span-3">
                <input
                  type="text"
                  value={beat.product_role}
                  onChange={(e) => updateBeat(idx, { product_role: e.target.value })}
                  className="w-full rounded border border-border bg-surface px-2.5 py-1.5 text-xs"
                  placeholder="商品在此节拍的介入方式"
                />
              </div>

              <div className="lg:col-span-1 flex items-center justify-end gap-1">
                <button
                  type="button"
                  onClick={() => moveBeat(idx, -1)}
                  className="p-1 rounded hover:bg-hover-bg text-text-muted"
                  title="上移"
                >
                  <ArrowUp size={13} />
                </button>
                <button
                  type="button"
                  onClick={() => moveBeat(idx, 1)}
                  className="p-1 rounded hover:bg-hover-bg text-text-muted"
                  title="下移"
                >
                  <ArrowDown size={13} />
                </button>
                <button
                  type="button"
                  onClick={() => removeBeat(idx)}
                  className="p-1 rounded hover:bg-rose-500/15 text-text-muted hover:text-rose-400"
                  title="删除"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 3. Characters & Scenes + Cloud Image Generation */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* Characters */}
        <section className="rounded-2xl border border-border bg-elevated/40 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-bold flex items-center gap-1.5">
              <Users size={16} className="text-primary" />
              剧情角色卡（锁脸定妆图 + 独立配音音色）
            </h3>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={addCharacter}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-border bg-background text-xs hover:border-primary"
              >
                <Plus size={13} /> 加角色
              </button>
              <button
                type="button"
                disabled={isGeneratingAssets || bp.characters.length === 0}
                onClick={() => handleGenerateAssets()}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-primary text-white text-xs font-medium hover:opacity-90 disabled:opacity-50"
              >
                {isGeneratingAssets ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
                生图生成角色 & 场景图
              </button>
            </div>
          </div>

          <div className="space-y-3">
            {bp.characters.map((ch, idx) => (
              <div
                key={ch.id}
                className="rounded-xl border border-border bg-background/80 p-3 flex gap-3 items-start"
              >
                <div className="w-24 flex-shrink-0 space-y-1.5">
                  <div className="w-24 h-24 rounded-lg border border-border bg-surface overflow-hidden flex items-center justify-center">
                    {ch.ref_image_path ? (
                      <img
                        src={`${resolveEcommerceMediaUrl(ch.ref_image_path)}?t=${encodeURIComponent(project.updated_at)}`}
                        alt={ch.name}
                        className="w-full h-full object-cover"
                      />
                    ) : (
                      <Users size={22} className="text-text-muted opacity-40" />
                    )}
                  </div>
                  <button
                    type="button"
                    disabled={isGeneratingAssets}
                    onClick={() => handleGenerateAssets(ch.id, undefined)}
                    className="w-full inline-flex items-center justify-center gap-1 py-1 rounded border border-border text-[11px] hover:border-primary"
                  >
                    <RefreshCw size={11} /> {ch.ref_image_path ? "重绘" : "生图"}
                  </button>
                </div>

                <div className="flex-1 space-y-2 text-xs min-w-0">
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={ch.name}
                      onChange={(e) => updateCharacter(idx, { name: e.target.value })}
                      className="w-28 rounded border border-border bg-surface px-2 py-1 font-semibold"
                      placeholder="姓名"
                    />
                    <input
                      type="text"
                      value={ch.role}
                      onChange={(e) => updateCharacter(idx, { role: e.target.value })}
                      className="w-24 rounded border border-border bg-surface px-2 py-1"
                      placeholder="角色定位"
                    />
                    <select
                      value={ch.voice_id}
                      onChange={(e) => updateCharacter(idx, { voice_id: e.target.value })}
                      className="flex-1 rounded border border-border bg-surface px-2 py-1 text-[11px] truncate"
                    >
                      {voices.map((v) => (
                        <option key={v.id} value={v.id}>
                          {v.label}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() => removeCharacter(idx)}
                      className="p-1 text-text-muted hover:text-rose-400"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                  <input
                    type="text"
                    value={ch.persona}
                    onChange={(e) => updateCharacter(idx, { persona: e.target.value })}
                    className="w-full rounded border border-border bg-surface px-2.5 py-1"
                    placeholder="人设与性格特点..."
                  />
                  <textarea
                    rows={2}
                    value={ch.appearance}
                    onChange={(e) => updateCharacter(idx, { appearance: e.target.value })}
                    className="w-full rounded border border-border bg-surface px-2.5 py-1"
                    placeholder="外貌、发型、穿搭描述（生图锁脸依据）..."
                  />
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Scenes */}
        <section className="rounded-2xl border border-border bg-elevated/40 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold flex items-center gap-1.5">
              <MapPin size={16} className="text-primary" />
              剧情场景卡（场景定调参考图）
            </h3>
            <button
              type="button"
              onClick={addScene}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-border bg-background text-xs hover:border-primary"
            >
              <Plus size={13} /> 加场景
            </button>
          </div>

          <div className="space-y-3">
            {bp.scenes.map((sc, idx) => (
              <div
                key={sc.id}
                className="rounded-xl border border-border bg-background/80 p-3 flex gap-3 items-start"
              >
                <div className="w-24 flex-shrink-0 space-y-1.5">
                  <div className="w-24 h-32 rounded-lg border border-border bg-surface overflow-hidden flex items-center justify-center">
                    {sc.ref_image_path ? (
                      <img
                        src={`${resolveEcommerceMediaUrl(sc.ref_image_path)}?t=${encodeURIComponent(project.updated_at)}`}
                        alt={sc.name}
                        className="w-full h-full object-cover"
                      />
                    ) : (
                      <MapPin size={22} className="text-text-muted opacity-40" />
                    )}
                  </div>
                  <button
                    type="button"
                    disabled={isGeneratingAssets}
                    onClick={() => handleGenerateAssets(undefined, sc.id)}
                    className="w-full inline-flex items-center justify-center gap-1 py-1 rounded border border-border text-[11px] hover:border-primary"
                  >
                    <RefreshCw size={11} /> {sc.ref_image_path ? "重绘" : "生图"}
                  </button>
                </div>

                <div className="flex-1 space-y-2 text-xs">
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={sc.name}
                      onChange={(e) => updateScene(idx, { name: e.target.value })}
                      className="flex-1 rounded border border-border bg-surface px-2.5 py-1 font-semibold"
                      placeholder="场景名称"
                    />
                    <button
                      type="button"
                      onClick={() => removeScene(idx)}
                      className="p-1 text-text-muted hover:text-rose-400"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                  <input
                    type="text"
                    value={sc.lighting_mood}
                    onChange={(e) => updateScene(idx, { lighting_mood: e.target.value })}
                    className="w-full rounded border border-border bg-surface px-2.5 py-1"
                    placeholder="光影与氛围（如：温暖日光、高级极简棚拍）"
                  />
                  <textarea
                    rows={3}
                    value={sc.description}
                    onChange={(e) => updateScene(idx, { description: e.target.value })}
                    className="w-full rounded border border-border bg-surface px-2.5 py-1"
                    placeholder="空间陈设、桌面道具与环境细节..."
                  />
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Footer Next CTA */}
      <div className="flex items-center justify-end gap-3 pt-1">
        <button
          type="button"
          disabled={isSaving}
          onClick={async () => {
            const saved = await handleSaveBlueprint();
            if (saved) onNextStep();
          }}
          className="px-5 py-2.5 rounded-xl bg-primary text-white text-sm font-semibold hover:opacity-90 disabled:opacity-50"
        >
          保存剧情策划，进入第 4 步编写分镜 & 首帧生图 →
        </button>
      </div>
    </div>
  );
}
