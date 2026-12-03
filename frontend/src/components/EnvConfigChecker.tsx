"use client";

import { useState, useEffect } from "react";
import EnvConfigDialog from "@/components/project/EnvConfigDialog";
import { api } from "@/lib/api";

export default function EnvConfigChecker() {
  const [isEnvDialogOpen, setIsEnvDialogOpen] = useState(false);
  const [envRequired, setEnvRequired] = useState(false);
  const [hasChecked, setHasChecked] = useState(false);

  useEffect(() => {
    // 只在客户端执行，且只检查一次
    if (typeof window === 'undefined' || hasChecked) return;
    
    checkEnvConfig();
    setHasChecked(true);
  }, [hasChecked]);

  const checkEnvConfig = async () => {
    try {
      // 带货视频工作台自带云端 Key 状态提示与免 Key 演示模式，不强制弹窗阻断页面
      if (typeof window !== "undefined" && window.location.hash.startsWith("#/ecommerce")) {
        return;
      }
      const config = await api.getEnvConfig();
      // 空值和空字符串都视为未配置；支持 DashScope 或 MiniMax 任一核心 Key
      const dashscopeKey = config.DASHSCOPE_API_KEY?.trim();
      const minimaxKey = (config as Record<string, string | undefined>).MINIMAX_API_KEY?.trim();
      const hasRequired = Boolean((dashscopeKey && dashscopeKey.length > 0) || (minimaxKey && minimaxKey.length > 0));
      
      if (!hasRequired) {
        // 允许关闭对话框，避免用户在未填写 Key 时无法切换到带货视频工作台或设置页
        setEnvRequired(false);
        setIsEnvDialogOpen(true);
      }
    } catch (error) {
      console.error("Failed to check env config:", error);
      setEnvRequired(false);
      setIsEnvDialogOpen(true);
    }
  };

  return (
    <EnvConfigDialog
      isOpen={isEnvDialogOpen}
      onClose={() => {
        setIsEnvDialogOpen(false);
        setEnvRequired(false);
      }}
      isRequired={envRequired}
    />
  );
}
