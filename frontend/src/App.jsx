import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BookOpen,
  Boxes,
  CheckCircle2,
  Clapperboard,
  Check,
  Eye,
  FilePenLine,
  Film,
  Library,
  Maximize2,
  Mic2,
  MoreHorizontal,
  X,
  Loader2,
  Link2,
  PanelLeftClose,
  PanelLeftOpen,
  Play,
  Plus,
  RefreshCcw,
  Replace,
  Save,
  Trash2,
  Upload,
  Wand2,
} from "lucide-react";
import "./styles.css";
import "./tapnow-overrides.css";
import PromptBlockEditor, { normalizeBlocks } from "./components/PromptBlockEditor.jsx";

const API = "http://127.0.0.1:8001";
const ASPECT_RATIO_OPTIONS = [
  { value: "9:16", label: "9:16 竖屏（短视频）" },
  { value: "16:9", label: "16:9 横屏（常见视频）" },
  { value: "3:4", label: "3:4 竖屏" },
  { value: "4:3", label: "4:3 横屏" },
];
const stages = [
  { id: "script", label: "新建剧本", icon: FilePenLine },
  { id: "storyboard", label: "故事版", icon: Clapperboard },
  { id: "assets", label: "资产", icon: Boxes },
  { id: "clips", label: "分镜", icon: Film },
  { id: "compose", label: "合成", icon: CheckCircle2 },
];
const STAGE_LABELS = {
  draft: "草稿",
  script: "剧本",
  storyboard: "故事版",
  assets: "资产",
  clips: "分镜",
  compose: "合成",
  done: "完成",
};

function encodeMediaPath(urlPath) {
  if (!urlPath) return "";
  const normalized = urlPath.startsWith("/") ? urlPath : `/${urlPath}`;
  return normalized
    .split("/")
    .map((segment) => (segment ? encodeURIComponent(segment) : ""))
    .join("/");
}

function projectPosterSrc(item) {
  if (!item?.poster_url) return "";
  const path = item.poster_url.startsWith("/media/")
    ? item.poster_url
    : `/media/${String(item.poster_url).replace(/^\/+/, "")}`;
  const cache = item.updated_at ? `?v=${encodeURIComponent(item.updated_at)}` : "";
  return `${API}${encodeMediaPath(path)}${cache}`;
}

async function api(path, options = {}) {
  let res;
  const isFormData = options.body instanceof FormData;
  try {
    res = await fetch(`${API}${path}`, {
      ...options,
      headers: isFormData ? options.headers || {} : { "Content-Type": "application/json", ...(options.headers || {}) },
    });
  } catch {
    throw new Error("无法连接后端服务，请确认 http://127.0.0.1:8001 已启动。");
  }
  if (!res.ok) {
    const detail = await res.text();
    let message = detail || `HTTP ${res.status}`;
    try {
      const parsed = JSON.parse(detail);
      message = parsed.detail || message;
    } catch {
      // 保留原始文本
    }
    throw new Error(message);
  }
  return res.json();
}

function media(path, cacheKey = "") {
  if (!path) return "";
  const base = path.startsWith("/media/") ? `${API}${path}` : `${API}/media/${path}`;
  if (!cacheKey) return base;
  const token = encodeURIComponent(String(cacheKey));
  return `${base}${base.includes("?") ? "&" : "?"}v=${token}`;
}

function validateVoiceUploadFile(file) {
  const ext = (file.name.split(".").pop() || "").toLowerCase();
  if (!["mp3", "wav"].includes(ext)) {
    throw new Error("只支持 mp3、wav 格式。请换文件后重试。");
  }
}

function taskRunning(project) {
  return Object.values(project?.tasks || {}).some((task) => task.status === "running");
}

function isTaskRunning(project, name) {
  return project?.tasks?.[name]?.status === "running";
}

function LoadingBlock({ title, message }) {
  return (
    <div className="loading-block">
      <Loader2 className="spin" size={28} />
      <strong>{title}</strong>
      <span>{message}</span>
    </div>
  );
}

function LoadingOverlay({ title, message }) {
  return (
    <div className="loading-overlay">
      <Loader2 className="spin" size={26} />
      <strong>{title}</strong>
      <span>{message}</span>
    </div>
  );
}

function App() {
  const [projects, setProjects] = useState([]);
  const [currentId, setCurrentId] = useState("");
  const [project, setProject] = useState(null);
  const [active, setActive] = useState("script");
  const [title, setTitle] = useState("");
  const [script, setScript] = useState("");
  const [aspectRatio, setAspectRatio] = useState("16:9");
  const [targetDurationSec, setTargetDurationSec] = useState("");
  const [targetShotCount, setTargetShotCount] = useState("");
  const [scriptInputMode, setScriptInputMode] = useState("script");
  const [videoUrl, setVideoUrl] = useState("");
  const [storyboard, setStoryboard] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [apiRequests, setApiRequests] = useState([]);
  const [assetLibrary, setAssetLibrary] = useState({ images: [], videos: [], voices: [] });
  const [cinematicPresets, setCinematicPresets] = useState({ director_languages: [], camera_moves: [], story_bridges: [], technical_transitions: [] });
  const [libraryLoading, setLibraryLoading] = useState(false);
  const [knowledgeDocs, setKnowledgeDocs] = useState([]);
  const [knowledgeIndex, setKnowledgeIndex] = useState({ chunk_count: 0, built_at: "" });
  const [knowledgeLoading, setKnowledgeLoading] = useState(false);
  const [knowledgeUploading, setKnowledgeUploading] = useState(false);
  const [selectedKnowledgeDoc, setSelectedKnowledgeDoc] = useState(null);
  const [knowledgeViewerLoading, setKnowledgeViewerLoading] = useState(false);
  const [projectMenuId, setProjectMenuId] = useState("");
  const [deleteProjectTarget, setDeleteProjectTarget] = useState(null);
  const [voiceModalOpen, setVoiceModalOpen] = useState(false);
  const previousStoryboardStatus = useRef("");
  const previousVideoTaskStatus = useRef("");

  const running = taskRunning(project);

  async function loadProjects() {
    const data = await api("/api/projects");
    setProjects(data.projects || []);
    if (!currentId && data.projects?.[0]) setCurrentId(data.projects[0].id);
  }

  async function deleteProject(item) {
    setBusy(true);
    setError("");
    try {
      await api(`/api/projects/${item.id}`, { method: "DELETE" });
      const data = await api("/api/projects");
      const nextProjects = data.projects || [];
      setProjects(nextProjects);
      if (item.id === currentId) {
        const nextId = nextProjects[0]?.id || "";
        setCurrentId(nextId);
        setProject(null);
        setStoryboard("");
        setApiRequests([]);
        if (!nextId) setActive("script");
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function loadProject(id = currentId) {
    if (!id) return;
    const data = await api(`/api/projects/${id}`);
    setProject(data);
    setStoryboard((prev) => (prev && id === currentId ? prev : ""));
  }

  async function loadApiRequests(id = currentId) {
    if (!id) return;
    const data = await api(`/api/projects/${id}/api-requests`);
    setApiRequests(data.requests || []);
  }

  async function loadStoryboard() {
    if (!currentId) return;
    const data = await api(`/api/projects/${currentId}/storyboard`);
    setStoryboard(data.content || "");
  }

  async function loadAssetLibrary() {
    setLibraryLoading(true);
    try {
      const data = await api("/api/asset-library");
      setAssetLibrary({ images: data.images || [], videos: data.videos || [], voices: data.voices || [] });
    } finally {
      setLibraryLoading(false);
    }
  }

  async function loadKnowledgeBase() {
    setKnowledgeLoading(true);
    try {
      const data = await api("/api/director-knowledge");
      setKnowledgeDocs(data.documents || []);
      setKnowledgeIndex(data.index || { chunk_count: 0, built_at: "" });
    } finally {
      setKnowledgeLoading(false);
    }
  }

  async function openKnowledgeDocument(docId) {
    setKnowledgeViewerLoading(true);
    setError("");
    try {
      const data = await api(`/api/director-knowledge/${encodeURIComponent(docId)}`);
      setSelectedKnowledgeDoc(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setKnowledgeViewerLoading(false);
    }
  }

  async function uploadKnowledgeDocument(file) {
    if (!file) return;
    const ext = (file.name.split(".").pop() || "").toLowerCase();
    if (!["md", "txt"].includes(ext)) {
      setError("只支持 .md 和 .txt 文件");
      return;
    }
    setKnowledgeUploading(true);
    setError("");
    try {
      const body = new FormData();
      body.append("file", file);
      const data = await api("/api/director-knowledge/upload", { method: "POST", body });
      await loadKnowledgeBase();
      setSelectedKnowledgeDoc(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setKnowledgeUploading(false);
    }
  }

  async function loadCinematicPresets() {
    const data = await api("/api/cinematic-presets");
    setCinematicPresets({
      director_languages: data.director_languages || [],
      framings: data.framings || [],
      camera_moves: data.camera_moves || [],
      camera_speeds: data.camera_speeds || [],
      camera_angles: data.camera_angles || [],
      camera_emotions: data.camera_emotions || [],
      camera_actions: data.camera_actions || [],
      story_bridges: data.story_bridges || [],
      technical_transitions: data.technical_transitions || [],
    });
  }

  useEffect(() => {
    loadProjects().catch((err) => setError(err.message));
    loadCinematicPresets().catch(() => {});
  }, []);

  useEffect(() => {
    if (!currentId) return;
    loadProject(currentId).catch((err) => setError(err.message));
    loadApiRequests(currentId).catch(() => {});
  }, [currentId]);

  useEffect(() => {
    if (active === "storyboard") loadStoryboard().catch((err) => setError(err.message));
  }, [active, currentId]);

  useEffect(() => {
    if (active === "library") loadAssetLibrary().catch((err) => setError(err.message));
  }, [active]);

  useEffect(() => {
    if (active === "knowledge") {
      loadKnowledgeBase().catch((err) => setError(err.message));
      setSelectedKnowledgeDoc(null);
    }
  }, [active]);

  useEffect(() => {
    if (!projectMenuId) return undefined;
    const closeMenu = (event) => {
      if (event.target.closest?.(".project-menu-wrap")) return;
      setProjectMenuId("");
    };
    document.addEventListener("mousedown", closeMenu);
    return () => document.removeEventListener("mousedown", closeMenu);
  }, [projectMenuId]);

  useEffect(() => {
    if (voiceModalOpen) loadAssetLibrary().catch((err) => setError(err.message));
  }, [voiceModalOpen]);

  useEffect(() => {
    if (!currentId) return;
    const timer = setInterval(() => {
      loadProject(currentId).catch(() => {});
      loadApiRequests(currentId).catch(() => {});
    }, running ? 2500 : 6000);
    return () => clearInterval(timer);
  }, [currentId, running]);

  useEffect(() => {
    const status = project?.tasks?.storyboard_generate?.status || "";
    if (previousStoryboardStatus.current === "running" && status === "succeeded") {
      loadStoryboard().catch((err) => setError(err.message));
      setVoiceModalOpen(true);
    }
    previousStoryboardStatus.current = status;
  }, [project?.tasks?.storyboard_generate?.status]);

  useEffect(() => {
    const status = project?.tasks?.video_to_storyboard?.status || "";
    if (previousVideoTaskStatus.current === "running" && status === "succeeded") {
      loadStoryboard().catch((err) => setError(err.message));
      setActive("storyboard");
    }
    previousVideoTaskStatus.current = status;
  }, [project?.tasks?.video_to_storyboard?.status]);

  async function run(action) {
    setBusy(true);
    setError("");
    try {
      await action();
      await loadProjects();
      await loadProject();
      await loadApiRequests();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const groupedAssets = useMemo(() => {
    const groups = { role: [], location: [], product: [] };
    Object.values(project?.assets || {})
      .filter((asset) => !asset.archived)
      .forEach((asset) => groups[asset.kind]?.push(asset));
    return groups;
  }, [project]);

  const showTaskPanel = active !== "library" && active !== "knowledge";

  return (
    <div className={`app-shell ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <img src="/anymovie-logo.png" alt="AnyMovie" className="brand-logo" />
          </div>
          <div className="brand-copy">
            <h1>AnyMovie</h1>
            <p>释放你的所有想象</p>
          </div>
        </div>
        <button className="ghost-button sidebar-toggle" onClick={() => setSidebarCollapsed((value) => !value)} title={sidebarCollapsed ? "展开项目列表" : "折叠项目列表"}>
          {sidebarCollapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          <span>{sidebarCollapsed ? "展开" : "折叠"}</span>
        </button>
        <button className="ghost-button" onClick={() => loadProjects()}>
          <RefreshCcw size={16} /> <span>刷新项目</span>
        </button>
        <button className={`ghost-button library-nav ${active === "library" ? "active" : ""}`} onClick={() => setActive("library")} title="资产库">
          <Library size={16} /> <span>资产库</span>
        </button>
        <button className={`ghost-button library-nav ${active === "knowledge" ? "active" : ""}`} onClick={() => setActive("knowledge")} title="导演知识库">
          <BookOpen size={16} /> <span>知识库</span>
        </button>
        <div className="project-list">
          {projects.map((item, index) => {
            const posterSrc = projectPosterSrc(item);
            return (
            <div
              key={`${item.id}-${index}`}
              className={`project-item ${item.id === currentId ? "active" : ""}`}
            >
              <button
                className="project-main"
                onClick={() => {
                  setCurrentId(item.id);
                  setActive("storyboard");
                  setProjectMenuId("");
                }}
              >
                {posterSrc ? (
                  <img className="project-poster" src={posterSrc} alt="" aria-hidden="true" />
                ) : (
                  <div className="project-poster project-poster-fallback" aria-hidden="true" />
                )}
                <div className="project-card-overlay">
                  <span>{item.title}</span>
                  <small>{STAGE_LABELS[item.stage] || item.stage}</small>
                </div>
              </button>
              <div className="project-menu-wrap">
                <button
                  className="project-menu-button"
                  onClick={(event) => {
                    event.stopPropagation();
                    setProjectMenuId((value) => (value === item.id ? "" : item.id));
                  }}
                  title="项目操作"
                >
                  <MoreHorizontal size={14} />
                </button>
                {projectMenuId === item.id && (
                  <div className="project-menu">
                    <button
                      onClick={(event) => {
                        event.stopPropagation();
                        setProjectMenuId("");
                        setDeleteProjectTarget(item);
                      }}
                    >
                      <Trash2 size={13} /> 删除项目
                    </button>
                  </div>
                )}
              </div>
            </div>
            );
          })}
        </div>
      </aside>

      <main className="workspace">
        <header className="topbar">
          <div>
            <h2>{active === "knowledge" ? "导演知识库" : project?.title || "新建项目"}</h2>
            <p>
              {active === "knowledge"
                ? "上传导演/剪辑书籍，供生成故事版时自动检索运镜经验"
                : project?.paths?.root || "填写剧本信息后创建本地项目文件夹"}
            </p>
          </div>
          <div className="topbar-status">
            <span className="status-rune">QUEST</span>
            <div className="status-pill">
              {running ? <Loader2 className="spin" size={16} /> : <CheckCircle2 size={16} />}
              {running ? "任务运行中" : "营火待命"}
            </div>
          </div>
        </header>

        <nav className="stage-tabs">
          {active !== "library" && active !== "knowledge" && stages.map((stage) => {
            const Icon = stage.icon;
            return (
              <button key={stage.id} className={active === stage.id ? "active" : ""} onClick={() => setActive(stage.id)}>
                <Icon size={16} />
                {stage.label}
              </button>
            );
          })}
        </nav>

        {error && <div className="error">{error}</div>}

        <section className="content-grid">
          <div className="main-panel">
            {active === "library" && (
              <AssetLibraryPanel library={assetLibrary} loading={libraryLoading} onRefresh={() => loadAssetLibrary()} />
            )}
            {active === "knowledge" && (
              <KnowledgeBasePanel
                documents={knowledgeDocs}
                indexMeta={knowledgeIndex}
                loading={knowledgeLoading}
                uploading={knowledgeUploading}
                selectedDoc={selectedKnowledgeDoc}
                viewerLoading={knowledgeViewerLoading}
                onRefresh={() => loadKnowledgeBase()}
                onUpload={(file) => uploadKnowledgeDocument(file)}
                onOpen={(docId) => openKnowledgeDocument(docId)}
                onCloseViewer={() => setSelectedKnowledgeDoc(null)}
              />
            )}
            {active === "script" && (
              <ScriptPanel
                title={title}
                setTitle={setTitle}
                script={script}
                setScript={setScript}
                inputMode={scriptInputMode}
                setInputMode={setScriptInputMode}
                videoUrl={videoUrl}
                setVideoUrl={setVideoUrl}
                aspectRatio={aspectRatio}
                setAspectRatio={setAspectRatio}
                targetDurationSec={targetDurationSec}
                setTargetDurationSec={setTargetDurationSec}
                targetShotCount={targetShotCount}
                setTargetShotCount={setTargetShotCount}
                busy={busy}
                onCreate={() =>
                  run(async () => {
                    const payload = {
                      title,
                      aspect_ratio: aspectRatio,
                    };
                    if (scriptInputMode === "video") {
                      payload.source_video_url = videoUrl.trim();
                    } else {
                      payload.script = script;
                    }
                    if (targetDurationSec !== "") {
                      payload.target_duration_sec = Number(targetDurationSec);
                    }
                    if (targetShotCount !== "") {
                      payload.target_shot_count = Number(targetShotCount);
                    }
                    const data = await api("/api/projects", {
                      method: "POST",
                      body: JSON.stringify(payload),
                    });
                    setCurrentId(data.id);
                    setProject(data);
                    setActive("storyboard");
                  })
                }
              />
            )}
            {active === "storyboard" && project && (
              <StoryboardPanel
                project={project}
                presets={cinematicPresets}
                storyboard={storyboard}
                setStoryboard={setStoryboard}
                busy={busy}
                onUploadSourceVideo={(file) =>
                  run(async () => {
                    const body = new FormData();
                    body.append("file", file);
                    await api(`/api/projects/${project.id}/source-video/upload`, { method: "POST", body });
                  })
                }
                onRetryVideoAnalysis={() => run(() => api(`/api/projects/${project.id}/video-to-storyboard/run`, { method: "POST" }))}
                onSaveCinematicOptions={(payload) =>
                  run(() =>
                    api(`/api/projects/${project.id}/cinematic-options`, {
                      method: "PUT",
                      body: JSON.stringify(payload),
                    })
                  )
                }
                onGenerate={() => run(() => api(`/api/projects/${project.id}/storyboard/generate`, { method: "POST" }))}
                onSave={() =>
                  run(async () => {
                    await api(`/api/projects/${project.id}/storyboard`, {
                      method: "PUT",
                      body: JSON.stringify({ content: storyboard }),
                    });
                    setVoiceModalOpen(true);
                  })
                }
              />
            )}
            {active === "assets" && project && (
              <AssetsPanel
                groups={groupedAssets}
                project={project}
                busy={busy}
                onGenerate={() => run(() => api(`/api/projects/${project.id}/assets/generate`, { method: "POST" }))}
                onRegenerate={(asset, prompt) =>
                  run(() =>
                    api(`/api/projects/${project.id}/assets/${asset.asset_id}/regenerate`, {
                      method: "POST",
                      body: JSON.stringify({ prompt }),
                    })
                  )
                }
                onActivate={(asset, version) =>
                  run(() => api(`/api/projects/${project.id}/assets/${asset.asset_id}/versions/${version}/activate`, { method: "POST" }))
                }
                libraryImages={assetLibrary.images}
                libraryVoices={assetLibrary.voices}
                libraryLoading={libraryLoading}
                onLoadLibrary={() => loadAssetLibrary()}
                onUploadReplace={(asset, file) =>
                  run(() => {
                    const form = new FormData();
                    form.append("file", file);
                    return api(`/api/projects/${project.id}/assets/${asset.asset_id}/upload-replacement`, {
                      method: "POST",
                      body: form,
                    });
                  })
                }
                onLibraryReplace={(asset, item) =>
                  run(() =>
                    api(`/api/projects/${project.id}/assets/${asset.asset_id}/replace-from-library`, {
                      method: "POST",
                      body: JSON.stringify({ source_path: item.path }),
                    })
                  )
                }
                onUploadVoice={(roleId, file) =>
                  run(() => {
                    validateVoiceUploadFile(file);
                    const form = new FormData();
                    form.append("file", file);
                    return api(`/api/projects/${project.id}/voices/upload?role_id=${encodeURIComponent(roleId)}`, {
                      method: "POST",
                      body: form,
                    });
                  })
                }
                onBindVoice={(roleId, voiceId) =>
                  run(() =>
                    api(`/api/projects/${project.id}/roles/${roleId}/voice`, {
                      method: "PUT",
                      body: JSON.stringify({ voice_id: voiceId }),
                    })
                  )
                }
                onLibraryVoice={(roleId, item) =>
                  run(() =>
                    api(`/api/projects/${project.id}/voices/replace-from-library`, {
                      method: "POST",
                      body: JSON.stringify({ role_id: roleId, source_path: item.path }),
                    })
                  )
                }
                onConfirmVoiceBindings={() =>
                  run(async () => {
                    await api(`/api/projects/${project.id}/storyboard/apply-voices`, {
                      method: "POST",
                      body: JSON.stringify({ bindings: project.role_voice_bindings || {} }),
                    });
                    await loadStoryboard();
                  })
                }
              />
            )}
            {active === "clips" && project && (
              <ClipsPanel
                project={project}
                presets={cinematicPresets}
                busy={busy}
                onGenerate={() => run(() => api(`/api/projects/${project.id}/clips/generate`, { method: "POST" }))}
                onInsert={(payload) =>
                  run(async () => {
                    await api(`/api/projects/${project.id}/shots/insert`, {
                      method: "POST",
                      body: JSON.stringify(payload),
                    });
                    await loadStoryboard();
                  })
                }
                onDelete={(shotId) =>
                  run(async () => {
                    await api(`/api/projects/${project.id}/shots/${shotId}`, { method: "DELETE" });
                    await loadStoryboard();
                  })
                }
                onDurationChange={(shotId, durationSec) =>
                  run(() =>
                    api(`/api/projects/${project.id}/shots/${shotId}`, {
                      method: "PUT",
                      body: JSON.stringify({ duration_sec: durationSec }),
                    })
                  )
                }
                onSaveShotCinematic={(shotId, payload) =>
                  run(() =>
                    api(`/api/projects/${project.id}/shots/${shotId}/cinematic`, {
                      method: "PUT",
                      body: JSON.stringify(payload),
                    })
                  )
                }
                onSaveTransition={(fromShotId, toShotId, payload) =>
                  run(() =>
                    api(`/api/projects/${project.id}/transitions/${fromShotId}/${toShotId}`, {
                      method: "PUT",
                      body: JSON.stringify(payload),
                    })
                  )
                }
                onRegenerate={(shotId, prompt, promptBlocks) =>
                  run(() =>
                    api(`/api/projects/${project.id}/clips/${shotId}/regenerate`, {
                      method: "POST",
                      body: JSON.stringify({ prompt: prompt || "", prompt_blocks: promptBlocks || null }),
                    })
                  )
                }
                onPoll={(shotId) => run(() => api(`/api/projects/${project.id}/clips/${shotId}/poll`, { method: "POST" }))}
                onActivate={(shotId, version) =>
                  run(() => api(`/api/projects/${project.id}/clips/${shotId}/versions/${version}/activate`, { method: "POST" }))
                }
              />
            )}
            {active === "compose" && project && (
              <ComposePanel project={project} busy={busy} onCompose={() => run(() => api(`/api/projects/${project.id}/compose`, { method: "POST" }))} />
            )}
          </div>
        </section>
        {showTaskPanel && (
          <TaskPanel project={project} apiRequests={apiRequests} onRefresh={() => loadApiRequests()} />
        )}
      </main>
      {deleteProjectTarget && (
        <ProjectDeleteConfirmModal
          project={deleteProjectTarget}
          busy={busy}
          onClose={() => setDeleteProjectTarget(null)}
          onConfirm={() => {
            const target = deleteProjectTarget;
            setDeleteProjectTarget(null);
            deleteProject(target);
          }}
        />
      )}
      {voiceModalOpen && project && (
        <VoiceBindingModal
          project={project}
          libraryVoices={assetLibrary.voices}
          libraryLoading={libraryLoading}
          busy={busy}
          onLoadLibrary={() => loadAssetLibrary()}
          onClose={() => setVoiceModalOpen(false)}
          onUploadVoice={(roleId, file) =>
            run(() => {
              validateVoiceUploadFile(file);
              const form = new FormData();
              form.append("file", file);
              return api(`/api/projects/${project.id}/voices/upload?role_id=${encodeURIComponent(roleId)}`, {
                method: "POST",
                body: form,
              });
            })
          }
          onBindVoice={(roleId, voiceId) =>
            run(() =>
              api(`/api/projects/${project.id}/roles/${roleId}/voice`, {
                method: "PUT",
                body: JSON.stringify({ voice_id: voiceId }),
              })
            )
          }
          onLibraryVoice={(roleId, item) =>
            run(() =>
              api(`/api/projects/${project.id}/voices/replace-from-library`, {
                method: "POST",
                body: JSON.stringify({ role_id: roleId, source_path: item.path }),
              })
            )
          }
          onConfirm={() =>
            run(async () => {
              await api(`/api/projects/${project.id}/storyboard/apply-voices`, {
                method: "POST",
                body: JSON.stringify({ bindings: project.role_voice_bindings || {} }),
              });
              await loadStoryboard();
              setVoiceModalOpen(false);
            })
          }
        />
      )}
    </div>
  );
}

function ScriptPanel({
  title,
  setTitle,
  script,
  setScript,
  inputMode,
  setInputMode,
  videoUrl,
  setVideoUrl,
  aspectRatio,
  setAspectRatio,
  targetDurationSec,
  setTargetDurationSec,
  targetShotCount,
  setTargetShotCount,
  onCreate,
  busy,
}) {
  async function loadFile(file) {
    if (!file) return;
    const text = await file.text();
    setScript(text);
    if (!title) setTitle(file.name.replace(/\.(txt|md)$/i, ""));
  }

  const canCreate = inputMode === "video" ? videoUrl.trim().length > 0 : script.trim().length > 0;

  return (
    <div className="panel">
      <div className="panel-head">
        <div>
          <h3>新建剧本</h3>
          <p>粘贴剧本，或粘贴抖音 / 小红书 / B站链接，AI 将拆解视频并生成故事版。</p>
        </div>
        <button className="primary" disabled={busy || !canCreate} onClick={onCreate}>
          <Plus size={16} /> {inputMode === "video" ? "创建并分析" : "创建项目"}
        </button>
      </div>
      <div className="script-mode-tabs">
        <button type="button" className={inputMode === "script" ? "active" : ""} onClick={() => setInputMode("script")}>
          <FilePenLine size={15} /> 粘贴剧本
        </button>
        <button type="button" className={inputMode === "video" ? "active" : ""} onClick={() => setInputMode("video")}>
          <Link2 size={15} /> 视频链接
        </button>
      </div>
      <input className="title-input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="项目标题，例如：时间移民 第1集" />
      <div className="script-meta-grid">
        <label className="script-meta-field">
          <span>画面比例</span>
          <select value={aspectRatio} onChange={(e) => setAspectRatio(e.target.value)}>
            {ASPECT_RATIO_OPTIONS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label className="script-meta-field">
          <span>项目时长（秒）</span>
          <input
            type="number"
            min="1"
            value={targetDurationSec}
            onChange={(e) => setTargetDurationSec(e.target.value)}
            placeholder="留空由 AI 自行判断"
          />
        </label>
        <label className="script-meta-field">
          <span>分镜数量</span>
          <input
            type="number"
            min="1"
            value={targetShotCount}
            onChange={(e) => setTargetShotCount(e.target.value)}
            placeholder="留空由 AI 自行判断"
          />
        </label>
      </div>
      <p className="script-meta-hint">
        {inputMode === "video"
          ? "仅分析你有权使用的视频。B站较稳定；抖音/小红书若下载失败，可在故事版页改传本地 mp4。"
          : "比例会影响最终视频和参考图的宽高；时长与分镜数为可选约束。"}
      </p>
      {inputMode === "script" ? (
        <>
          <label className="file-loader">
            <Upload size={16} />
            选择 txt / md 剧本文件
            <input type="file" accept=".txt,.md,text/plain,text/markdown" onChange={(e) => loadFile(e.target.files?.[0])} />
          </label>
          <textarea className="script-box" value={script} onChange={(e) => setScript(e.target.value)} placeholder="把剧本粘贴到这里..." />
        </>
      ) : (
        <textarea
          className="script-box video-url-box"
          value={videoUrl}
          onChange={(e) => setVideoUrl(e.target.value)}
          placeholder="粘贴视频链接，例如：&#10;https://www.bilibili.com/video/BVxxxx&#10;https://www.douyin.com/video/xxxx&#10;https://www.xiaohongshu.com/explore/xxxx"
        />
      )}
    </div>
  );
}

function ProjectDeleteConfirmModal({ project, busy, onClose, onConfirm }) {
  return (
    <div className="image-modal" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="image-modal-card project-delete-modal" onClick={(event) => event.stopPropagation()}>
        <div className="image-modal-head">
          <strong>删除项目 · {project.title}</strong>
          <button className="icon-button" onClick={onClose} title="关闭">
            <X size={18} />
          </button>
        </div>
        <p>删除后项目会从左侧列表移除，并移动到 deleted-projects 归档目录。</p>
        <div className="button-row">
          <button className="secondary" disabled={busy} onClick={onClose}>
            取消
          </button>
          <button className="primary danger" disabled={busy} onClick={onConfirm}>
            <Trash2 size={16} /> 确认删除
          </button>
        </div>
      </div>
    </div>
  );
}

function escapeHtml(value) {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function inlineMarkdown(value) {
  return escapeHtml(value)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
}

function renderMarkdown(markdown) {
  const lines = markdown.split(/\r?\n/);
  const html = [];
  let listOpen = false;
  let tableOpen = false;

  function closeBlocks() {
    if (listOpen) {
      html.push("</ul>");
      listOpen = false;
    }
    if (tableOpen) {
      html.push("</tbody></table>");
      tableOpen = false;
    }
  }

  function parseTableCells(line) {
    return line
      .trim()
      .replace(/^\|/, "")
      .replace(/\|$/, "")
      .split("|")
      .map((cell) => cell.trim());
  }

  for (let lineIndex = 0; lineIndex < lines.length; lineIndex += 1) {
    const line = lines[lineIndex];
    if (/^\s*$/.test(line)) {
      closeBlocks();
      continue;
    }
    const nextLine = lines[lineIndex + 1] || "";
    const isTableHeader = /^\s*\|.+\|\s*$/.test(line) && /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(nextLine);
    const isTableRow = tableOpen && /^\s*\|.+\|\s*$/.test(line) && !/^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line);
    if (isTableHeader) {
      closeBlocks();
      const cells = parseTableCells(line);
      html.push("<table><thead><tr>");
      cells.forEach((cell) => html.push(`<th>${inlineMarkdown(cell)}</th>`));
      html.push("</tr></thead><tbody>");
      tableOpen = true;
      continue;
    }
    if (/^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line)) {
      continue;
    }
    if (isTableRow) {
      const cells = parseTableCells(line);
      html.push("<tr>");
      cells.forEach((cell) => html.push(`<td>${inlineMarkdown(cell)}</td>`));
      html.push("</tr>");
      continue;
    }
    const heading = line.match(/^(#{1,4})\s+(.+)$/);
    if (heading) {
      closeBlocks();
      const level = heading[1].length;
      html.push(`<h${level}>${inlineMarkdown(heading[2])}</h${level}>`);
      continue;
    }
    const bullet = line.match(/^\s*-\s+(.+)$/);
    if (bullet) {
      if (!listOpen) {
        html.push("<ul>");
        listOpen = true;
      }
      html.push(`<li>${inlineMarkdown(bullet[1])}</li>`);
      continue;
    }
    closeBlocks();
    html.push(`<p>${inlineMarkdown(line)}</p>`);
  }
  closeBlocks();
  return html.join("");
}

function presetSelectOptions(items, currentValue) {
  const list = items || [];
  if (currentValue && !list.some((item) => item.name === currentValue)) {
    return [{ id: currentValue, name: `${currentValue}（当前）` }, ...list];
  }
  return list;
}

function StoryboardPanel({
  project,
  presets,
  storyboard,
  setStoryboard,
  onGenerate,
  onSave,
  onSaveCinematicOptions,
  onUploadSourceVideo,
  onRetryVideoAnalysis,
  busy,
}) {
  const [mode, setMode] = useState("edit");
  const options = project?.cinematic_options || {};
  const [cinematicForm, setCinematicForm] = useState({
    director_language_id: options.director_language_id || "warm_story",
  });
  const generating = isTaskRunning(project, "storyboard_generate");
  const videoAnalyzing = isTaskRunning(project, "video_to_storyboard");
  const videoTask = project?.tasks?.video_to_storyboard;
  const videoFailed = videoTask?.status === "failed";
  const isVideoProject = project?.source_type === "video_link" || project?.source_type === "video_file";
  const panelLocked = busy || generating || videoAnalyzing;
  useEffect(() => {
    setCinematicForm({
      director_language_id: options.director_language_id || "warm_story",
    });
  }, [options.director_language_id]);
  return (
    <div className="panel">
      {videoAnalyzing && (
        <LoadingBlock
          title="爆款视频分析中"
          message={videoTask?.message || "解析链接 → 下载视频 → AI 分析 → 生成故事版"}
        />
      )}
      {videoFailed && isVideoProject && (
        <div className="video-fallback-box">
          <strong>视频分析失败</strong>
          <p>{videoTask?.message || "链接下载或 AI 分析未完成"}</p>
          <div className="button-row">
            <label className="secondary file-action-button">
              <Upload size={15} /> 改传本地 mp4
              <input
                type="file"
                accept="video/mp4,video/webm,video/quicktime,.mp4,.mov,.webm,.mkv"
                hidden
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) onUploadSourceVideo(file);
                  e.target.value = "";
                }}
              />
            </label>
            <button className="secondary" disabled={busy} onClick={onRetryVideoAnalysis}>
              <RefreshCcw size={15} /> 重新分析
            </button>
          </div>
        </div>
      )}
      <div className="panel-head">
        <div>
          <h3>故事版编辑</h3>
          <p>可直接修改 Markdown。保存后会重新解析分镜与 R/L/P 资产。</p>
        </div>
        <div className="button-row">
          <div className="segmented">
            <button className={mode === "edit" ? "active" : ""} onClick={() => setMode("edit")}>
              <FilePenLine size={16} /> 编辑
            </button>
            <button className={mode === "preview" ? "active" : ""} onClick={() => setMode("preview")}>
              <Eye size={16} /> 预览
            </button>
          </div>
          <button className="secondary" disabled={panelLocked} onClick={onGenerate}>
            {generating ? <Loader2 className="spin" size={16} /> : <Wand2 size={16} />} 生成故事版
          </button>
          <button className="primary" disabled={panelLocked || !storyboard.trim()} onClick={onSave}>
            <Save size={16} /> 保存确认
          </button>
        </div>
      </div>
      <div className="cinematic-options cinematic-options-director-only">
        <label>
          导演语言卡
          <select
            value={cinematicForm.director_language_id}
            disabled={panelLocked}
            onChange={(e) => setCinematicForm((value) => ({ ...value, director_language_id: e.target.value }))}
          >
            {presets.director_languages.map((item) => (
              <option key={item.id} value={item.id}>{item.name}</option>
            ))}
          </select>
        </label>
        <p className="cinematic-options-hint">整体镜头风格。各分镜的运镜、转场请在「分镜」页每个镜头卡片里单独设置。</p>
        <button className="secondary compact" disabled={panelLocked} onClick={() => onSaveCinematicOptions(cinematicForm)}>
          <Save size={14} /> 保存导演语言
        </button>
      </div>
      {generating ? (
        <LoadingBlock title="正在生成故事版" message="大模型正在按模板生成分镜、角色、场景和道具，请稍等。" />
      ) : videoAnalyzing ? (
        <div className="empty-state">视频分析完成后，故事版将自动显示在这里。</div>
      ) : mode === "edit" ? (
        <textarea className="storyboard-editor" value={storyboard} onChange={(e) => setStoryboard(e.target.value)} placeholder="点击生成故事版，或粘贴已有 Markdown 故事版..." />
      ) : (
        <div className="markdown-preview" dangerouslySetInnerHTML={{ __html: renderMarkdown(storyboard || "暂无故事版内容。") }} />
      )}
    </div>
  );
}

function roleDisplayName(project, roleId) {
  if (roleId === "R1") return "R1 · 旁白";
  const asset = project?.assets?.[roleId];
  return `${roleId} · ${asset?.name || "角色"}`;
}

function currentVoice(project, voiceId) {
  const voice = project?.voices?.[voiceId];
  if (!voice) return null;
  return voice.versions?.find((item) => item.version === voice.current_version) || voice.versions?.at(-1) || null;
}

function formatBytes(size) {
  if (!size && size !== 0) return "";
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

function formatTime(value) {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

function KnowledgeBasePanel({
  documents,
  indexMeta,
  loading,
  uploading,
  selectedDoc,
  viewerLoading,
  onRefresh,
  onUpload,
  onOpen,
  onCloseViewer,
}) {
  const uploadRef = useRef(null);
  const showViewer = Boolean(selectedDoc || viewerLoading);

  return (
    <div className="panel knowledge-panel">
      <div className="panel-head knowledge-panel-head">
        <div>
          <h3>导演知识库</h3>
          <p>
            上传 .md / .txt 书籍或笔记，系统会自动入库索引。
            {indexMeta?.chunk_count ? ` 当前索引 ${indexMeta.chunk_count} 条` : " 尚未建立索引"}
            {indexMeta?.built_at ? ` · 更新于 ${formatTime(indexMeta.built_at)}` : ""}
          </p>
        </div>
        <div className="knowledge-actions">
          <button className="secondary" disabled={loading || uploading} onClick={onRefresh}>
            {loading ? <Loader2 className="spin" size={16} /> : <RefreshCcw size={16} />} 刷新
          </button>
          <button className="primary" disabled={loading || uploading} onClick={() => uploadRef.current?.click()}>
            {uploading ? <Loader2 className="spin" size={16} /> : <Upload size={16} />} 上传文档
          </button>
          <input
            ref={uploadRef}
            type="file"
            accept=".md,.txt,text/markdown,text/plain"
            hidden
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = "";
              if (file) onUpload(file);
            }}
          />
        </div>
      </div>

      {loading ? (
        <LoadingBlock title="正在加载知识库" message="读取已上传文档列表…" />
      ) : (
        <div className="knowledge-doc-list">
          {documents.length ? (
            documents.map((doc) => (
              <button
                key={doc.id}
                type="button"
                className={`knowledge-doc-item ${selectedDoc?.id === doc.id ? "active" : ""}`}
                onClick={() => onOpen(doc.id)}
              >
                <div className="knowledge-doc-main">
                  <BookOpen size={18} />
                  <div>
                    <strong>{doc.name}</strong>
                    <small>
                      {doc.folder ? `${doc.folder} · ` : ""}
                      {formatBytes(doc.size_bytes)} · 更新 {formatTime(doc.updated_at)}
                    </small>
                  </div>
                </div>
                <Eye size={16} />
              </button>
            ))
          ) : (
            <div className="empty-state">
              还没有上传文档。点击右上角「上传文档」，把导演/剪辑类书籍（Markdown 或 TXT）放进来。
            </div>
          )}
        </div>
      )}

      {showViewer && (
        <KnowledgeDocumentModal doc={selectedDoc} loading={viewerLoading} onClose={onCloseViewer} />
      )}
    </div>
  );
}

function KnowledgeDocumentModal({ doc, loading, onClose }) {
  return (
    <div className="image-modal" role="dialog" aria-modal="true" aria-labelledby="knowledge-doc-title" onClick={onClose}>
      <div className="image-modal-card knowledge-doc-modal" onClick={(event) => event.stopPropagation()}>
        <div className="image-modal-head knowledge-doc-modal-head">
          <div className="knowledge-doc-modal-meta">
            <strong id="knowledge-doc-title">{doc?.name || "加载中…"}</strong>
            {doc && (
              <small>
                {doc.folder ? `${doc.folder} · ` : ""}
                {formatBytes(doc.size_bytes)} · 更新 {formatTime(doc.updated_at)}
              </small>
            )}
          </div>
          <button className="icon-button" type="button" onClick={onClose} title="关闭">
            <X size={18} />
          </button>
        </div>
        {loading ? (
          <LoadingBlock title="正在打开文档" message="读取文档内容…" />
        ) : (
          <pre className="knowledge-viewer-content">{doc?.content || ""}</pre>
        )}
      </div>
    </div>
  );
}

function AssetLibraryPanel({ library, loading, onRefresh }) {
  const labels = { role: "角色", location: "场景", product: "道具" };
  const [activeType, setActiveType] = useState("images");
  const imageCount = library.images?.length || 0;
  const videoCount = library.videos?.length || 0;
  const voiceCount = library.voices?.length || 0;

  return (
    <div className="panel">
      <div className="panel-head">
        <div>
          <h3>资产库</h3>
          <p>汇总所有项目里已生成的角色、场景、道具图片、音色和分镜视频。</p>
        </div>
        <button className="secondary" disabled={loading} onClick={onRefresh}>
          {loading ? <Loader2 className="spin" size={16} /> : <RefreshCcw size={16} />} 刷新资产库
        </button>
      </div>
      {loading ? (
        <LoadingBlock title="正在加载资产库" message="系统正在扫描所有项目资产。" />
      ) : (
        <>
          <div className="library-switchbar">
            <div className="segmented">
              <button type="button" className={activeType === "images" ? "active" : ""} onClick={() => setActiveType("images")}>
                图片资产 <small>{imageCount}</small>
              </button>
              <button type="button" className={activeType === "videos" ? "active" : ""} onClick={() => setActiveType("videos")}>
                视频资产 <small>{videoCount}</small>
              </button>
              <button type="button" className={activeType === "voices" ? "active" : ""} onClick={() => setActiveType("voices")}>
                音色资产 <small>{voiceCount}</small>
              </button>
            </div>
          </div>

          {activeType === "images" && (
            <div className="asset-section">
              <h4>图片资产</h4>
              {imageCount ? (
                <div className="library-grid">
                  {library.images.map((item) => (
                    <article className="library-card" key={`${item.project_id}-${item.asset_id}-${item.version}-${item.path}`}>
                      <div className="library-thumb">
                        <img src={media(item.path)} alt={item.name || item.asset_id} />
                      </div>
                      <strong>{item.asset_id} · {item.name || "未命名"}</strong>
                      <small>{labels[item.kind] || item.kind} · v{item.version} · {item.project_title}</small>
                      <p>{item.prompt}</p>
                    </article>
                  ))}
                </div>
              ) : (
                <div className="empty-state">还没有可用图片资产。生成角色、场景或道具后会出现在这里。</div>
              )}
            </div>
          )}

          {activeType === "videos" && (
            <div className="asset-section">
              <h4>视频资产</h4>
              {videoCount ? (
                <div className="library-grid video-library-grid">
                  {library.videos.map((item) => (
                    <article className="library-card" key={`${item.project_id}-${item.shot_id}-${item.version}-${item.path}`}>
                      <div className="library-thumb video-thumb">
                        <video controls src={media(item.path)} />
                      </div>
                      <strong>{item.shot_id} · v{item.version}</strong>
                      <small>{item.project_title} · {item.created_at}</small>
                      <p>{item.prompt}</p>
                    </article>
                  ))}
                </div>
              ) : (
                <div className="empty-state">还没有可用视频资产。生成分镜视频后会出现在这里。</div>
              )}
            </div>
          )}

          {activeType === "voices" && (
            <div className="asset-section">
              <h4>音色资产</h4>
              {voiceCount ? (
                <div className="library-grid voice-library-grid">
                  {library.voices.map((item) => (
                    <article className="library-card voice-library-card" key={`${item.project_id}-${item.voice_id}-${item.version}-${item.path}`}>
                      <div className="voice-thumb">
                        <Mic2 size={26} />
                        <audio controls src={media(item.path, item.version || item.created_at)} />
                      </div>
                      <strong>{item.voice_id} · {item.name || "音色"}</strong>
                      <small>{item.project_title} · v{item.version} · {(item.probe?.duration || 0).toFixed(1)}s</small>
                      <p>{item.bound_roles?.length ? `绑定角色：${item.bound_roles.join("、")}` : "未绑定角色"}</p>
                    </article>
                  ))}
                </div>
              ) : (
                <div className="empty-state">还没有可用音色资产。上传角色音色后会出现在这里。</div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}

function AssetsPanel({
  groups,
  project,
  onGenerate,
  onRegenerate,
  onActivate,
  onUploadReplace,
  onLibraryReplace,
  onLoadLibrary,
  libraryImages,
  libraryVoices,
  libraryLoading,
  onUploadVoice,
  onBindVoice,
  onLibraryVoice,
  onConfirmVoiceBindings,
  busy,
}) {
  const labels = { role: "角色", location: "场景", product: "道具" };
  const [previewAsset, setPreviewAsset] = useState(null);
  const generatingAll = isTaskRunning(project, "assets_generate");
  const activeAssetCount = Object.values(project.assets || {}).filter((asset) => !asset.archived).length;
  return (
    <div className="panel">
      <div className="panel-head">
        <div>
          <h3>资产生成</h3>
          <p>每个资产保留历史版本。图片下方的 prompt 可以修改后重新生成。</p>
        </div>
        <button className="primary" disabled={busy || generatingAll || !activeAssetCount} onClick={onGenerate}>
          {generatingAll ? <Loader2 className="spin" size={16} /> : <Play size={16} />} 生成全部资产
        </button>
      </div>
      {generatingAll ? (
        <LoadingBlock title="正在生成全部资产" message="系统正在按角色、场景、道具顺序生成图片，请稍等。" />
      ) : (
        <>
          <VoiceBindingEditor
            project={project}
            libraryVoices={libraryVoices}
            libraryLoading={libraryLoading}
            busy={busy}
            onLoadLibrary={onLoadLibrary}
            onUploadVoice={onUploadVoice}
            onBindVoice={onBindVoice}
            onLibraryVoice={onLibraryVoice}
            onConfirm={onConfirmVoiceBindings}
          />
          {Object.entries(groups).map(([kind, assets]) => (
            <div key={kind} className="asset-section">
              <h4>{labels[kind]}</h4>
              {assets.length ? (
                <div className="asset-grid">
                  {assets.map((asset) => (
                    <AssetCard
                      key={asset.asset_id}
                      asset={asset}
                      busy={busy}
                      generating={isTaskRunning(project, `asset_${asset.asset_id}`) || asset.status === "running"}
                      onRegenerate={onRegenerate}
                      onActivate={onActivate}
                      onPreview={setPreviewAsset}
                      onUploadReplace={onUploadReplace}
                      onLibraryReplace={onLibraryReplace}
                      onLoadLibrary={onLoadLibrary}
                      libraryImages={libraryImages}
                      libraryLoading={libraryLoading}
                    />
                  ))}
                </div>
              ) : (
                <div className="empty-state">
                  故事版里暂未解析到{labels[kind]}素材。请在“参考素材清单”里添加 {kind === "location" ? "L1/L2" : kind === "product" ? "P1/P2" : "R2/R3"} 编号和提示词，然后保存故事版。
                </div>
              )}
            </div>
          ))}
        </>
      )}
      {previewAsset && <ImageModal asset={previewAsset} onClose={() => setPreviewAsset(null)} />}
    </div>
  );
}

function VoiceBindingEditor({ project, libraryVoices, libraryLoading, busy, onLoadLibrary, onUploadVoice, onBindVoice, onLibraryVoice, onConfirm }) {
  const roles = project.speaking_roles?.length
    ? project.speaking_roles
    : ["R1", ...Object.values(project.assets || {}).filter((asset) => asset.kind === "role").map((asset) => asset.asset_id)];
  const uniqueRoles = Array.from(new Set(roles));
  const voices = Object.values(project.voices || {});
  const hasBindings = Boolean(Object.keys(project.role_voice_bindings || {}).length);
  return (
    <div className="asset-section voice-binding-section">
      <div className="voice-section-head">
        <h4>音色绑定</h4>
        <div className="voice-section-actions">
          <button className="secondary compact" disabled={busy || libraryLoading} onClick={onLoadLibrary}>
            {libraryLoading ? <Loader2 className="spin" size={15} /> : <RefreshCcw size={15} />} 刷新音色库
          </button>
          {onConfirm && (
            <button className="primary compact" disabled={busy || !hasBindings} onClick={onConfirm}>
              <Check size={15} /> 确认写入故事版
            </button>
          )}
        </div>
      </div>
      {uniqueRoles.length ? (
        <div className="voice-binding-list">
          {uniqueRoles.map((roleId) => (
            <VoiceRoleRow
              key={roleId}
              roleId={roleId}
              project={project}
              voices={voices}
              libraryVoices={libraryVoices || []}
              busy={busy}
              onUploadVoice={onUploadVoice}
              onBindVoice={onBindVoice}
              onLibraryVoice={onLibraryVoice}
            />
          ))}
        </div>
      ) : (
        <div className="empty-state">故事版里还没有识别到说话角色。保存故事版后会在这里显示 R1/R2 等角色音色绑定。</div>
      )}
    </div>
  );
}

function VoiceRoleRow({ roleId, project, voices, libraryVoices, busy, onUploadVoice, onBindVoice, onLibraryVoice }) {
  const fileRef = useRef(null);
  const [choice, setChoice] = useState("");
  const voiceId = project.role_voice_bindings?.[roleId] || "";
  const boundVoice = voiceId ? project.voices?.[voiceId] : null;
  const boundVersion = voiceId ? currentVoice(project, voiceId) : null;
  const canApply = choice && !busy;

  function applyChoice() {
    if (!choice) return;
    if (choice.startsWith("local:")) {
      onBindVoice(roleId, choice.replace("local:", ""));
      return;
    }
    if (choice.startsWith("library:")) {
      const index = Number(choice.replace("library:", ""));
      const item = libraryVoices[index];
      if (item) onLibraryVoice(roleId, item);
    }
  }

  return (
    <div className="voice-role-row">
      <div className="voice-role-info">
        <strong>{roleDisplayName(project, roleId)}</strong>
        <small>{voiceId ? `当前音色：${voiceId} · ${boundVoice?.name || "音色"}` : "未绑定音色"}</small>
        {boundVersion?.path && (
          <audio controls src={media(boundVersion.path, boundVersion.version || boundVersion.created_at)} />
        )}
      </div>
      <div className="voice-role-actions">
        <button className="secondary compact" disabled={busy} onClick={() => fileRef.current?.click()}>
          <Upload size={15} /> 上传音色
        </button>
        <input
          ref={fileRef}
          className="hidden-file-input"
          type="file"
          accept="audio/mpeg,audio/mp3,audio/wav,.mp3,.wav"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) onUploadVoice(roleId, file);
            event.target.value = "";
          }}
        />
        <select value={choice} disabled={busy} onChange={(event) => setChoice(event.target.value)}>
          <option value="">选择已有音色</option>
          {voices.map((voice) => (
            <option key={`local-${voice.voice_id}`} value={`local:${voice.voice_id}`}>
              本项目 {voice.voice_id} · {voice.name || "音色"}
            </option>
          ))}
          {libraryVoices.map((voice, index) => (
            <option key={`${voice.project_id}-${voice.voice_id}-${voice.version}-${voice.path}`} value={`library:${index}`}>
              音色库 {voice.voice_id} · {voice.project_title}
            </option>
          ))}
        </select>
        <button className="primary compact" disabled={!canApply} onClick={applyChoice}>
          <Check size={15} /> 应用
        </button>
      </div>
    </div>
  );
}

function VoiceBindingModal({ project, libraryVoices, libraryLoading, busy, onLoadLibrary, onUploadVoice, onBindVoice, onLibraryVoice, onConfirm, onClose }) {
  const hasBindings = Boolean(Object.keys(project.role_voice_bindings || {}).length);
  return (
    <div className="image-modal" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="image-modal-card voice-binding-modal" onClick={(event) => event.stopPropagation()}>
        <div className="image-modal-head">
          <strong>给说话角色指定音色</strong>
          <button className="icon-button" onClick={onClose} title="关闭">
            <X size={18} />
          </button>
        </div>
        <p className="modal-note">
          上传或选择音色后，点击“确认写入故事版”，系统会把“用&lt;Voice&gt;Vx&lt;/Voice&gt;的音色说：”写入对应分镜画面文案。
          上传要求：仅 mp3 / wav，时长 2–15 秒，单个文件不超过 15MB。
        </p>
        <VoiceBindingEditor
          project={project}
          libraryVoices={libraryVoices}
          libraryLoading={libraryLoading}
          busy={busy}
          onLoadLibrary={onLoadLibrary}
          onUploadVoice={onUploadVoice}
          onBindVoice={onBindVoice}
          onLibraryVoice={onLibraryVoice}
        />
        <div className="button-row picker-actions">
          <button className="secondary" onClick={onClose}>稍后再说</button>
          <button className="primary" disabled={busy || !hasBindings} onClick={onConfirm}>
            <Check size={16} /> 确认写入故事版
          </button>
        </div>
      </div>
    </div>
  );
}

function AssetCard({
  asset,
  busy,
  generating,
  onRegenerate,
  onActivate,
  onPreview,
  onUploadReplace,
  onLibraryReplace,
  onLoadLibrary,
  libraryImages,
  libraryLoading,
}) {
  const [prompt, setPrompt] = useState(asset.prompt || "");
  const [selectedVersion, setSelectedVersion] = useState(asset.current_version || "");
  const [replaceOpen, setReplaceOpen] = useState(false);
  const [libraryOpen, setLibraryOpen] = useState(false);
  const fileInputRef = useRef(null);
  useEffect(() => setPrompt(asset.prompt || ""), [asset.prompt]);
  useEffect(() => setSelectedVersion(asset.current_version || ""), [asset.current_version]);
  const current = asset.versions?.find((item) => item.version === asset.current_version) || asset.versions?.at(-1);
  const selected = asset.versions?.find((item) => item.version === Number(selectedVersion));
  const replacingDisabled = busy || generating;
  return (
    <article className="asset-card">
      <button className="asset-image" disabled={!current || generating} onClick={() => current && onPreview({ ...asset, current })} title={current ? "点击放大图片" : "待生成"}>
        {current ? (
          <>
            <img src={media(current.path)} alt={asset.name} />
            <span className="zoom-hint"><Maximize2 size={16} /> 放大</span>
          </>
        ) : (
          <span>待生成</span>
        )}
        {generating && <LoadingOverlay title="正在生成" message="图片生成中" />}
      </button>
      <div className="asset-meta">
        <div className="asset-meta-main">
          <strong>{asset.asset_id} · {asset.name}</strong>
          <small>{asset.status || "pending"} · v{asset.current_version || 0}</small>
        </div>
        <div className="replace-wrap">
          <button className="icon-button" disabled={replacingDisabled} onClick={() => setReplaceOpen((value) => !value)} title="替换素材">
            <Replace size={16} />
          </button>
          {replaceOpen && (
            <div className="replace-menu">
              <button
                disabled={replacingDisabled}
                onClick={() => {
                  setReplaceOpen(false);
                  fileInputRef.current?.click();
                }}
              >
                <Upload size={15} /> 上传图片
              </button>
              <button
                disabled={replacingDisabled}
                onClick={() => {
                  setReplaceOpen(false);
                  setLibraryOpen(true);
                  onLoadLibrary();
                }}
              >
                <Library size={15} /> 从资产库选择
              </button>
            </div>
          )}
          <input
            ref={fileInputRef}
            className="hidden-file-input"
            type="file"
            accept="image/png,image/jpeg,image/webp"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) onUploadReplace(asset, file);
              event.target.value = "";
            }}
          />
        </div>
      </div>
      {!!asset.versions?.length && (
        <div className="version-row">
          <label>
            历史版本
            <select value={selectedVersion} onChange={(e) => setSelectedVersion(e.target.value)}>
              {asset.versions.map((item) => (
                <option key={item.version} value={item.version}>
                  v{item.version} · {item.created_at || ""}
                </option>
              ))}
            </select>
          </label>
          <button className="secondary compact" disabled={busy || generating || !selected || selected.version === asset.current_version} onClick={() => onActivate(asset, selected.version)}>
            恢复
          </button>
        </div>
      )}
      <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} />
      <button className="secondary" disabled={busy || generating || !prompt.trim()} onClick={() => onRegenerate(asset, prompt)}>
        {generating ? <Loader2 className="spin" size={16} /> : <RefreshCcw size={16} />} 重新生成
      </button>
      {libraryOpen && (
        <LibraryPickerModal
          asset={asset}
          images={libraryImages}
          loading={libraryLoading}
          onClose={() => setLibraryOpen(false)}
          onConfirm={(item) => {
            setLibraryOpen(false);
            onLibraryReplace(asset, item);
          }}
        />
      )}
    </article>
  );
}

function LibraryPickerModal({ asset, images, loading, onClose, onConfirm }) {
  const [selectedIndex, setSelectedIndex] = useState(-1);
  const selected = selectedIndex >= 0 ? images?.[selectedIndex] : null;
  return (
    <div className="image-modal" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="image-modal-card library-picker-modal" onClick={(event) => event.stopPropagation()}>
        <div className="image-modal-head">
          <strong>选择图片替换 {asset.asset_id} · {asset.name}</strong>
          <button className="icon-button" onClick={onClose} title="关闭">
            <X size={18} />
          </button>
        </div>
        {loading ? (
          <LoadingBlock title="正在加载资产库" message="请稍等。" />
        ) : images?.length ? (
          <div className="picker-grid">
            {images.map((item, index) => (
              <button
                key={`${item.project_id}-${item.asset_id}-${item.version}-${item.path}-${index}`}
                className={`picker-item ${selectedIndex === index ? "active" : ""}`}
                onClick={() => setSelectedIndex(index)}
              >
                <img src={media(item.path)} alt={item.name || item.asset_id} />
                <span>{item.asset_id} · {item.name || "未命名"}</span>
                <small>{item.project_title} · v{item.version}</small>
              </button>
            ))}
          </div>
        ) : (
          <div className="empty-state">资产库里还没有可选图片。</div>
        )}
        <div className="button-row picker-actions">
          <button className="secondary" onClick={onClose}>
            取消
          </button>
          <button className="primary" disabled={!selected} onClick={() => onConfirm(selected)}>
            <Check size={16} /> 确认选择
          </button>
        </div>
      </div>
    </div>
  );
}

function ImageModal({ asset, onClose }) {
  return (
    <div className="image-modal" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="image-modal-card" onClick={(event) => event.stopPropagation()}>
        <div className="image-modal-head">
          <strong>{asset.asset_id} · {asset.name}</strong>
          <button className="icon-button" onClick={onClose} title="关闭">
            <X size={18} />
          </button>
        </div>
        <img src={media(asset.current.path)} alt={asset.name} />
        <p>{asset.current.prompt || asset.prompt}</p>
      </div>
    </div>
  );
}

function transitionKey(fromShotId, toShotId) {
  return `${fromShotId}->${toShotId}`;
}

function tailFrameForClip(clip) {
  if (!clip) return null;
  const current = clip.versions?.find((item) => item.version === clip.current_version) || clip.versions?.at(-1);
  const tailFrame = current?.tail_frame || clip.tail_frame || "";
  const tailFrameUrl = current?.tail_frame_url || clip.tail_frame_url || "";
  if (!tailFrame && !tailFrameUrl) return null;
  return {
    path: tailFrame,
    url: tailFrameUrl || media(tailFrame),
  };
}

function ClipsPanel({ project, presets, onGenerate, onInsert, onDelete, onRegenerate, onDurationChange, onSaveShotCinematic, onSaveTransition, onPoll, onActivate, busy }) {
  const generatingAll = isTaskRunning(project, "clips_generate");
  const [insertAfter, setInsertAfter] = useState(undefined);
  const insertOpen = insertAfter !== undefined;
  const [deleteTarget, setDeleteTarget] = useState(null);
  const canDelete = (project.shots?.length || 0) > 1;

  return (
    <div className="panel">
      <div className="panel-head">
        <div>
          <h3>分镜视频</h3>
          <p>按故事版顺序生成。每个分镜保留历史版本，可修改提交 prompt 后重生成。点击分镜之间的 + 可手动插入新镜。</p>
        </div>
        <button className="primary" disabled={busy || generatingAll || !project.shots?.length} onClick={onGenerate}>
          {generatingAll ? <Loader2 className="spin" size={16} /> : <Play size={16} />} 生成全部分镜
        </button>
      </div>
      {generatingAll ? (
        <LoadingBlock title="正在生成全部分镜" message="系统正在按故事版顺序生成所有视频片段，请稍等。" />
      ) : (
        <div className="clip-list">
          <ShotInsertDivider disabled={busy || generatingAll} onClick={() => setInsertAfter(null)} />
          {project.shots?.map((shot, index) => (
            <React.Fragment key={shot.shot_id}>
              <ClipCard
                shot={shot}
                presets={presets}
                clip={project.clips?.[shot.shot_id]}
                task={project.tasks?.[`clip_${shot.shot_id}`]}
                busy={busy}
                generating={isTaskRunning(project, `clip_${shot.shot_id}`)}
                canDelete={canDelete}
                onDelete={() => setDeleteTarget(shot)}
                onDurationChange={onDurationChange}
                onSaveShotCinematic={onSaveShotCinematic}
                onRegenerate={onRegenerate}
                onPoll={onPoll}
                onActivate={onActivate}
              />
              {project.shots?.[index + 1] && (
                <TransitionCard
                  fromShot={shot}
                  toShot={project.shots[index + 1]}
                  fromClip={project.clips?.[shot.shot_id]}
                  transition={project.transitions?.[transitionKey(shot.shot_id, project.shots[index + 1].shot_id)]}
                  presets={presets}
                  busy={busy || generatingAll}
                  onSave={onSaveTransition}
                />
              )}
              <ShotInsertDivider disabled={busy || generatingAll} onClick={() => setInsertAfter(shot.shot_id)} />
            </React.Fragment>
          ))}
        </div>
      )}
      {insertOpen && (
        <ShotInsertModal
          afterShotId={insertAfter}
          busy={busy}
          onClose={() => setInsertAfter(undefined)}
          onConfirm={(payload) => {
            setInsertAfter(undefined);
            onInsert(payload);
          }}
        />
      )}
      {deleteTarget && (
        <ShotDeleteConfirmModal
          shot={deleteTarget}
          busy={busy}
          onClose={() => setDeleteTarget(null)}
          onConfirm={() => {
            const shotId = deleteTarget.shot_id;
            setDeleteTarget(null);
            onDelete(shotId);
          }}
        />
      )}
    </div>
  );
}

function ShotInsertDivider({ disabled, onClick }) {
  return (
    <div className="shot-insert-divider">
      <button
        type="button"
        className="shot-insert-btn"
        disabled={disabled}
        onClick={onClick}
        title="在此处插入新分镜"
        aria-label="在此处插入新分镜"
      >
        <Plus size={14} />
      </button>
    </div>
  );
}

function ShotInsertModal({ afterShotId, busy, onClose, onConfirm }) {
  const [durationSec, setDurationSec] = useState(10);
  const [narration, setNarration] = useState("");
  const [prompt, setPrompt] = useState("");

  const positionLabel = afterShotId ? `${afterShotId} 之后` : "S1 前";

  return (
    <div className="image-modal" role="dialog" aria-modal="true" aria-labelledby="shot-insert-title" onClick={onClose}>
      <div className="shot-insert-modal" onClick={(event) => event.stopPropagation()}>
        <header className="shot-insert-head">
          <div className="shot-insert-title-wrap">
            <h3 id="shot-insert-title" className="shot-insert-title">
              插入新分镜
            </h3>
            <span className="shot-insert-position">{positionLabel}</span>
          </div>
          <button type="button" className="icon-button shot-insert-close" onClick={onClose} title="关闭" aria-label="关闭">
            <X size={18} />
          </button>
        </header>

        <p className="shot-insert-hint">后续镜号会自动顺延重编号。旁白和画面可先留空，稍后再改。</p>

        <div className="shot-insert-body">
          <div className="shot-insert-field shot-insert-field-inline">
            <label className="shot-insert-label" htmlFor="shot-insert-duration">
              时长
            </label>
            <select
              id="shot-insert-duration"
              className="shot-insert-duration"
              value={durationSec}
              disabled={busy}
              onChange={(e) => setDurationSec(Number(e.target.value))}
            >
              {Array.from({ length: 11 }, (_, index) => index + 5).map((seconds) => (
                <option key={seconds} value={seconds}>
                  {seconds}s
                </option>
              ))}
            </select>
          </div>

          <div className="shot-insert-field">
            <label className="shot-insert-label" htmlFor="shot-insert-narration">
              旁白
            </label>
            <textarea
              id="shot-insert-narration"
              className="shot-insert-textarea shot-insert-textarea-md"
              value={narration}
              disabled={busy}
              onChange={(e) => setNarration(e.target.value)}
              placeholder="（待填写旁白）"
            />
          </div>

          <div className="shot-insert-field">
            <label className="shot-insert-label" htmlFor="shot-insert-prompt">
              画面描述
            </label>
            <textarea
              id="shot-insert-prompt"
              className="shot-insert-textarea shot-insert-textarea-lg"
              value={prompt}
              disabled={busy}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="建议包含 <role>R1</role>说：'旁白台词'，以及 <location>L1</location> 等参考标签"
            />
          </div>
        </div>

        <footer className="shot-insert-actions">
          <button type="button" className="secondary shot-insert-cancel" disabled={busy} onClick={onClose}>
            取消
          </button>
          <button
            type="button"
            className="primary shot-insert-confirm"
            disabled={busy}
            onClick={() =>
              onConfirm({
                after_shot_id: afterShotId,
                duration_sec: durationSec,
                narration,
                prompt,
              })
            }
          >
            确认插入
          </button>
        </footer>
      </div>
    </div>
  );
}

function ShotDeleteConfirmModal({ shot, busy, onClose, onConfirm }) {
  return (
    <div className="image-modal" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="image-modal-card shot-delete-modal" onClick={(event) => event.stopPropagation()}>
        <div className="image-modal-head">
          <strong>删除分镜 {shot.shot_id}</strong>
          <button className="icon-button" onClick={onClose} title="关闭">
            <X size={18} />
          </button>
        </div>
        <p className="shot-insert-hint">
          确定要删除这个分镜吗？删除后无法恢复，该镜的视频文件也会被移除。后续镜号会自动前移重编号。
        </p>
        <div className="button-row">
          <button className="secondary" disabled={busy} onClick={onClose}>
            取消
          </button>
          <button className="primary danger" disabled={busy} onClick={onConfirm}>
            确认删除
          </button>
        </div>
      </div>
    </div>
  );
}

function TransitionCard({ fromShot, toShot, fromClip, transition, presets, busy, onSave }) {
  const [open, setOpen] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [bridgeId, setBridgeId] = useState(transition?.bridge_id || "none");
  const [technicalTransitionId, setTechnicalTransitionId] = useState(transition?.technical_transition_id || "cut");
  const bridge = presets.story_bridges.find((item) => item.id === bridgeId) || {};
  const tailFrame = tailFrameForClip(fromClip);
  const usesTailFrame = technicalTransitionId === "tail_frame";
  const [continuityOut, setContinuityOut] = useState(transition?.continuity_out || bridge.out || "");
  const [continuityIn, setContinuityIn] = useState(transition?.continuity_in || bridge.in || "");

  useEffect(() => {
    const nextBridge = presets.story_bridges.find((item) => item.id === (transition?.bridge_id || "none")) || {};
    setBridgeId(transition?.bridge_id || "none");
    setTechnicalTransitionId(transition?.technical_transition_id || "cut");
    setContinuityOut(transition?.continuity_out || nextBridge.out || "");
    setContinuityIn(transition?.continuity_in || nextBridge.in || "");
  }, [transition?.bridge_id, transition?.technical_transition_id, transition?.continuity_out, transition?.continuity_in, presets.story_bridges]);

  function chooseBridge(id) {
    const nextBridge = presets.story_bridges.find((item) => item.id === id) || {};
    setBridgeId(id);
    setContinuityOut(nextBridge.out || "");
    setContinuityIn(nextBridge.in || "");
  }

  return (
    <article className="transition-card">
      <button className="transition-toggle" type="button" onClick={() => setOpen((value) => !value)}>
        <strong>{fromShot.shot_id} → {toShot.shot_id}</strong>
        <span>{bridge.name || "剧情镜头桥"}</span>
        <small>{open ? "收起" : "展开"}</small>
      </button>
      {open && (
        <>
          <div className="transition-grid">
            <label>
              镜头桥
              <select value={bridgeId} disabled={busy} onChange={(e) => chooseBridge(e.target.value)}>
                {presets.story_bridges.map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </select>
            </label>
            <label>
              技术转场
              <select value={technicalTransitionId} disabled={busy} onChange={(e) => setTechnicalTransitionId(e.target.value)}>
                {presets.technical_transitions.map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </select>
            </label>
          </div>
          <label>
            {fromShot.shot_id} 结尾
            <textarea value={continuityOut} disabled={busy} onChange={(e) => setContinuityOut(e.target.value)} placeholder="例如：镜头缓慢下移到地面。" />
          </label>
          <label>
            {toShot.shot_id} 开头
            <textarea value={continuityIn} disabled={busy} onChange={(e) => setContinuityIn(e.target.value)} placeholder="例如：镜头从地面缓慢上移。" />
          </label>
          {usesTailFrame && (
            <div className="tail-frame-panel">
              <div>
                <strong>首尾帧续接参考图</strong>
                <p>生成 {toShot.shot_id} 时会参考 {fromShot.shot_id} 的当前尾帧。</p>
              </div>
              {tailFrame ? (
                <button type="button" className="tail-frame-thumb" onClick={() => setPreviewOpen(true)}>
                  <img src={tailFrame.url} alt={`${fromShot.shot_id} 尾帧`} />
                  <span>{fromShot.shot_id} 尾帧</span>
                </button>
              ) : (
                <div className="tail-frame-empty">{fromShot.shot_id} 还没有尾帧，请先生成或重新生成上一镜。</div>
              )}
            </div>
          )}
          <button
            className="secondary compact"
            disabled={busy}
            onClick={() =>
              onSave(fromShot.shot_id, toShot.shot_id, {
                bridge_id: bridgeId,
                continuity_out: continuityOut,
                continuity_in: continuityIn,
                technical_transition_id: technicalTransitionId,
              })
            }
          >
            <Save size={14} /> 保存衔接
          </button>
          {previewOpen && tailFrame && (
            <TailFramePreviewModal
              title={`${fromShot.shot_id} 尾帧`}
              imageUrl={tailFrame.url}
              onClose={() => setPreviewOpen(false)}
            />
          )}
        </>
      )}
    </article>
  );
}

function TailFramePreviewModal({ title, imageUrl, onClose }) {
  return (
    <div className="image-modal" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="image-modal-card tail-frame-modal" onClick={(event) => event.stopPropagation()}>
        <div className="image-modal-head">
          <strong>{title}</strong>
          <button className="icon-button" onClick={onClose} title="关闭">
            <X size={18} />
          </button>
        </div>
        <img src={imageUrl} alt={title} />
      </div>
    </div>
  );
}

function ClipCard({ shot, presets, clip, task, busy, generating, canDelete, onDelete, onDurationChange, onSaveShotCinematic, onRegenerate, onPoll, onActivate }) {
  const cardPrompt = clip?.prompt || shot.prompt || "";
  const cardBlocks = clip?.prompt_blocks;
  const [prompt, setPrompt] = useState(cardPrompt);
  const [promptBlocks, setPromptBlocks] = useState(() => normalizeBlocks(cardBlocks && cardBlocks.length ? cardBlocks : [{ type: "text", text: cardPrompt }]));
  const [selectedVersion, setSelectedVersion] = useState(clip?.current_version || "");
  const contract = shot.camera_contract || {};
  const [cinematicOpen, setCinematicOpen] = useState(false);
  const [cameraContract, setCameraContract] = useState({
    framing: contract.framing || "中景",
    move_id: contract.move_id || "slow_push",
    speed: contract.speed || "缓慢",
    angle: contract.angle || "平视",
    emotion: contract.emotion || "服务剧情情绪变化",
  });
  const [technicalTransitionId, setTechnicalTransitionId] = useState(shot.technical_transition_id || "cut");
  const [continuityIn, setContinuityIn] = useState(shot.continuity_in || "");
  const [continuityOut, setContinuityOut] = useState(shot.continuity_out || "");
  const [longShot, setLongShot] = useState(Boolean(shot.long_shot));
  const promptBlocksRef = useRef(promptBlocks);
  const cinematicDirtyRef = useRef(false);
  const promptSyncKey = `${shot.shot_id}:${clip?.current_version ?? "none"}:${cardPrompt}`;
  const lastPromptSyncKey = useRef("");

  function markCinematicDirty() {
    cinematicDirtyRef.current = true;
  }

  function syncCinematicFromShot(nextShot) {
    const next = nextShot.camera_contract || {};
    setCameraContract({
      framing: next.framing || "中景",
      move_id: next.move_id || "slow_push",
      speed: next.speed || "缓慢",
      angle: next.angle || "平视",
      emotion: next.emotion || "服务剧情情绪变化",
    });
    setTechnicalTransitionId(nextShot.technical_transition_id || "cut");
    setContinuityIn(nextShot.continuity_in || "");
    setContinuityOut(nextShot.continuity_out || "");
    setLongShot(Boolean(nextShot.long_shot));
  }

  useEffect(() => {
    cinematicDirtyRef.current = false;
  }, [shot.shot_id]);

  useEffect(() => {
    if (lastPromptSyncKey.current === promptSyncKey) return;
    lastPromptSyncKey.current = promptSyncKey;
    setPrompt(cardPrompt);
    if (Array.isArray(cardBlocks) && cardBlocks.length) {
      setPromptBlocks(normalizeBlocks(cardBlocks));
    } else {
      setPromptBlocks([{ type: "text", text: cardPrompt }]);
    }
  }, [promptSyncKey, cardPrompt, cardBlocks]);
  useEffect(() => setSelectedVersion(clip?.current_version || ""), [clip?.current_version]);
  useEffect(() => {
    if (cinematicDirtyRef.current) return;
    syncCinematicFromShot(shot);
  }, [shot]);
  const current = clip?.versions?.find((item) => item.version === clip.current_version) || clip?.versions?.at(-1);
  const selected = clip?.versions?.find((item) => item.version === Number(selectedVersion));
  const taskId = clip?.remote_task_id || task?.remote_task_id || current?.task_id;
  const segments = clip?.segments?.length ? clip.segments : current?.segments || [];
  const hasStoryBridge = Boolean((shot.continuity_in || "").trim() || (shot.continuity_out || "").trim());
  const needsRegenerate = clip?.status === "needs_regenerate";
  return (
    <article className="clip-card">
      {canDelete && (
        <button
          type="button"
          className="clip-delete-btn"
          disabled={busy || generating}
          onClick={onDelete}
          title={`删除 ${shot.shot_id}`}
          aria-label={`删除 ${shot.shot_id}`}
        >
          <Trash2 size={16} />
        </button>
      )}
      <div className="clip-video">
        {current ? <video controls src={media(current.path)} /> : <span>待生成视频</span>}
        {generating && <LoadingOverlay title="正在生成" message="视频片段生成中" />}
      </div>
      <div className="clip-info">
        <strong>{shot.shot_id}</strong>
        <div className="shot-meta">
          <label>
            时长
            <select value={shot.duration_sec} disabled={busy || generating} onChange={(e) => onDurationChange(shot.shot_id, Number(e.target.value))}>
              {Array.from({ length: 56 }, (_, index) => index + 5).map((seconds) => (
                <option key={seconds} value={seconds}>
                  {seconds}s
                </option>
              ))}
            </select>
          </label>
          <small>{clip?.status || "pending"} · v{clip?.current_version || 0}</small>
        </div>
        <div className="cinematic-summary">
          <span>{presets.camera_moves.find((item) => item.id === cameraContract.move_id)?.name || "主运镜"}</span>
          <span>{cameraContract.emotion}</span>
          {hasStoryBridge && <span className="bridge-applied">已应用剧情桥</span>}
          {(shot.director_notes || (Array.isArray(cardBlocks) && cardBlocks.length)) && (
            <span className="director-applied">AI 已配置运镜</span>
          )}
          {needsRegenerate && <span className="needs-regenerate">需重新生成</span>}
          {!!shot.voice_ids?.length && <span><Mic2 size={13} /> {shot.voice_ids.join(" / ")}</span>}
          {shot.long_shot && <span>长镜头 {segments.length ? `${segments.length} 段` : "待拆段"}</span>}
        </div>
        {!!segments.length && (
          <div className="segment-list">
            {segments.map((segment) => (
              <span key={segment.segment_id}>{segment.segment_id} · {segment.duration_sec}s</span>
            ))}
          </div>
        )}
        <button className="secondary compact" disabled={busy || generating} onClick={() => setCinematicOpen((value) => !value)}>
          {cinematicOpen ? "收起镜头设置" : "镜头设置"}
        </button>
        {cinematicOpen && (
          <div className="shot-cinematic-editor">
            <label>
              景别
              <select
                value={cameraContract.framing}
                disabled={busy || generating}
                onChange={(e) => {
                  markCinematicDirty();
                  setCameraContract((value) => ({ ...value, framing: e.target.value }));
                }}
              >
                {(presetSelectOptions(presets.framings, cameraContract.framing)).map((item) => (
                  <option key={item.id} value={item.name}>{item.name}</option>
                ))}
              </select>
            </label>
            <label>
              主运镜
              <select
                value={cameraContract.move_id}
                disabled={busy || generating}
                onChange={(e) => {
                  markCinematicDirty();
                  setCameraContract((value) => ({ ...value, move_id: e.target.value }));
                }}
              >
                {presets.camera_moves.map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </select>
            </label>
            <label>
              速度
              <select
                value={cameraContract.speed}
                disabled={busy || generating}
                onChange={(e) => {
                  markCinematicDirty();
                  setCameraContract((value) => ({ ...value, speed: e.target.value }));
                }}
              >
                {(presetSelectOptions(presets.camera_speeds, cameraContract.speed)).map((item) => (
                  <option key={item.id} value={item.name}>{item.name}</option>
                ))}
              </select>
            </label>
            <label>
              角度
              <select
                value={cameraContract.angle}
                disabled={busy || generating}
                onChange={(e) => {
                  markCinematicDirty();
                  setCameraContract((value) => ({ ...value, angle: e.target.value }));
                }}
              >
                {(presetSelectOptions(presets.camera_angles, cameraContract.angle)).map((item) => (
                  <option key={item.id} value={item.name}>{item.name}</option>
                ))}
              </select>
            </label>
            <label className="wide-field">
              情绪目的
              <select
                value={cameraContract.emotion}
                disabled={busy || generating}
                onChange={(e) => {
                  markCinematicDirty();
                  setCameraContract((value) => ({ ...value, emotion: e.target.value }));
                }}
              >
                {(presetSelectOptions(presets.camera_emotions, cameraContract.emotion)).map((item) => (
                  <option key={item.id} value={item.name}>{item.name}</option>
                ))}
              </select>
            </label>
            <label className="wide-field">
              本镜开头承接
              <textarea
                value={continuityIn}
                disabled={busy || generating}
                onChange={(e) => {
                  markCinematicDirty();
                  setContinuityIn(e.target.value);
                }}
              />
            </label>
            <label className="wide-field">
              本镜结尾引出
              <textarea
                value={continuityOut}
                disabled={busy || generating}
                onChange={(e) => {
                  markCinematicDirty();
                  setContinuityOut(e.target.value);
                }}
              />
            </label>
            <label>
              技术转场
              <select
                value={technicalTransitionId}
                disabled={busy || generating}
                onChange={(e) => {
                  markCinematicDirty();
                  setTechnicalTransitionId(e.target.value);
                }}
              >
                {presets.technical_transitions.map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </select>
            </label>
            <label className="check-row">
              <input
                type="checkbox"
                checked={longShot}
                disabled={busy || generating}
                onChange={(e) => {
                  markCinematicDirty();
                  setLongShot(e.target.checked);
                }}
              />
              长镜头内部拆段续接
            </label>
            <button
              className="secondary compact"
              disabled={busy || generating}
              onClick={async () => {
                const payload = {
                  camera_contract: cameraContract,
                  continuity_in: continuityIn,
                  continuity_out: continuityOut,
                  technical_transition_id: technicalTransitionId,
                  long_shot: longShot,
                  duration_sec: shot.duration_sec,
                };
                try {
                  await onSaveShotCinematic(shot.shot_id, payload);
                  cinematicDirtyRef.current = false;
                } catch {
                  // 保存失败时保留本地编辑，等待用户重试
                }
              }}
            >
              <Save size={14} /> 保存镜头设置
            </button>
          </div>
        )}
        {(task || clip?.message || taskId) && (
          <div className={`clip-task-status ${task?.status || clip?.status || ""}`}>
            <span>{task?.status || clip?.status || "pending"}</span>
            {taskId && <code>{taskId}</code>}
            <p>{clip?.message || task?.message || ""}</p>
          </div>
        )}
        {!!clip?.versions?.length && (
          <div className="version-row">
            <label>
              历史版本
              <select value={selectedVersion} onChange={(e) => setSelectedVersion(e.target.value)}>
                {clip.versions.map((item) => (
                  <option key={item.version} value={item.version}>
                    v{item.version} · {item.created_at || ""}
                  </option>
                ))}
              </select>
            </label>
            <button className="secondary compact" disabled={busy || generating || !selected || selected.version === clip.current_version} onClick={() => onActivate(shot.shot_id, selected.version)}>
              恢复
            </button>
          </div>
        )}
        <PromptBlockEditor
          value={promptBlocks}
          onChange={setPromptBlocks}
          blocksRef={promptBlocksRef}
          presets={presets}
          disabled={busy || generating}
        />
        <div className="button-row">
          <button
            className="secondary"
            disabled={busy || generating}
            onClick={async () => {
              if (document.activeElement?.blur) {
                document.activeElement.blur();
              }
              if (cinematicDirtyRef.current) {
                const payload = {
                  camera_contract: cameraContract,
                  continuity_in: continuityIn,
                  continuity_out: continuityOut,
                  technical_transition_id: technicalTransitionId,
                  long_shot: longShot,
                  duration_sec: shot.duration_sec,
                };
                try {
                  await onSaveShotCinematic(shot.shot_id, payload);
                  cinematicDirtyRef.current = false;
                } catch {
                  return;
                }
              }
              onRegenerate(shot.shot_id, prompt, promptBlocksRef.current || promptBlocks);
            }}
          >
            {generating ? <Loader2 className="spin" size={16} /> : <RefreshCcw size={16} />} 重新生成
          </button>
          <button className="secondary" disabled={busy || generating || !taskId} onClick={() => onPoll(shot.shot_id)}>
            <RefreshCcw size={16} /> 继续轮询
          </button>
        </div>
      </div>
    </article>
  );
}

function ComposePanel({ project, onCompose, busy }) {
  const ready = project.shots?.length && project.shots.every((shot) => project.clips?.[shot.shot_id]?.status === "ready");
  return (
    <div className="panel compose-panel">
      <div className="panel-head">
        <div>
          <h3>合并成片</h3>
          <p>按 S1 到最后一镜顺序合并所有当前版本 mp4，并保留片段音轨。</p>
        </div>
        <button className="primary" disabled={busy || !ready} onClick={onCompose}>
          <Film size={16} /> 合并所有分镜
        </button>
      </div>
      {!ready && <div className="notice">需要所有分镜视频都 ready 后才能合并。</div>}
      {project.final_video && (
        <div className="final-preview">
          <video controls src={media(project.final_video.path)} />
          <p>{project.final_video.path}</p>
        </div>
      )}
    </div>
  );
}

function TaskPanel({ project, apiRequests, onRefresh }) {
  return (
    <aside className="task-panel">
      <div className="task-panel-head">
        <h3>任务状态</h3>
        <button className="secondary compact" onClick={onRefresh}>
          <RefreshCcw size={14} /> 刷新请求日志
        </button>
      </div>
      <div className="task-list">
        {Object.entries(project?.tasks || {}).map(([name, task]) => (
          <div key={name} className={`task ${task.status}`}>
            <strong>{name}</strong>
            <span>{task.status}</span>
            <small>{task.message}</small>
            {task.loop_run_id && <code title="Loop 运行 ID">loop:{task.loop_run_id}</code>}
            {task.iteration != null && task.iteration > 0 && <small>迭代 {task.iteration} 轮</small>}
            {task.verify_issues?.length > 0 && (
              <ul className="verify-issues">
                {task.verify_issues.map((issue) => (
                  <li key={issue}>{issue}</li>
                ))}
              </ul>
            )}
            {task.remote_task_id && <code>{task.remote_task_id}</code>}
          </div>
        ))}
      </div>
      <h3>最近 API 请求</h3>
      <div className="request-list">
        {(apiRequests || []).slice(0, 12).map((item, index) => (
          <div key={`${item.time}-${index}`} className={`request-item ${item.status || ""}`}>
            <small>{item.time} · {item.stage} · {item.asset_id || item.shot_id || item.title || ""}</small>
            <strong>{item.status || "unknown"}</strong>
            {item.task_id && <code>{item.task_id}</code>}
            <p>{item.error || item.prompt || item.response_preview || ""}</p>
          </div>
        ))}
        {!apiRequests?.length && <div className="empty-state">暂无 API 请求日志。</div>}
      </div>
      <h3>日志</h3>
      <div className="log-list">
        {(project?.logs || []).slice().reverse().map((log, index) => (
          <div key={`${log.time}-${index}`}>
            <small>{log.time}</small>
            <p>{log.message}</p>
          </div>
        ))}
      </div>
    </aside>
  );
}

createRoot(document.getElementById("root")).render(<App />);
