import React, { useState, useMemo } from "react";

const CATEGORY_TABS = [
  { key: "framing", label: "景别", icon: "◳" },
  { key: "move_id", label: "主运镜", icon: "↗" },
  { key: "speed", label: "速度", icon: "⚡" },
  { key: "angle", label: "角度", icon: "∠" },
  { key: "emotion", label: "情绪", icon: "✦" },
  { key: "action", label: "动作", icon: "⚔" },
];

const CATEGORY_ICONS = {
  framing: "◳",
  move_id: "↗",
  speed: "⚡",
  angle: "∠",
  emotion: "✦",
  action: "⚔",
};

function getCategoryKey(category) {
  return {
    framing: "framings",
    move_id: "camera_moves",
    speed: "camera_speeds",
    angle: "camera_angles",
    emotion: "camera_emotions",
    action: "camera_actions",
  }[category];
}

function getMetaById(presets, category, id) {
  const key = getCategoryKey(category);
  if (!key) return null;
  const list = presets?.[key] || [];
  return list.find((item) => item.id === id) || null;
}

export default function CameraCapsulePicker({ presets, onPick, onClose }) {
  const [activeTab, setActiveTab] = useState("framing");
  const [query, setQuery] = useState("");

  const items = useMemo(() => {
    const key = getCategoryKey(activeTab);
    const list = presets?.[key] || [];
    if (!query.trim()) return list;
    const q = query.toLowerCase();
    return list.filter((it) =>
      [it.id, it.name, it.prompt, it.category_hint].filter(Boolean).join(" ").toLowerCase().includes(q)
    );
  }, [presets, activeTab, query]);

  return (
    <div className="capsule-picker" onClick={onClose}>
      <div className="capsule-picker-card" onClick={(e) => e.stopPropagation()}>
        <div className="capsule-picker-head">
          <span>📜 选择运镜 · SELECT SHOT</span>
          <button className="icon-button" onClick={onClose} aria-label="关闭">✕</button>
        </div>
        <div className="capsule-picker-body">
          <div className="capsule-picker-tabs">
            {CATEGORY_TABS.map((tab) => (
              <button
                key={tab.key}
                className={activeTab === tab.key ? "active" : ""}
                onClick={() => setActiveTab(tab.key)}
              >
                {tab.icon} {tab.label}
              </button>
            ))}
          </div>
          <input
            className="capsule-picker-search"
            type="text"
            placeholder="搜索镜头名 / 提示词 / 适配情节..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          {items.length === 0 ? (
            <div className="empty-state">没有匹配的运镜</div>
          ) : (
            <div className="capsule-picker-list">
              {items.map((item) => (
                <button
                  key={item.id}
                  className="capsule-picker-item"
                  onClick={() => onPick(activeTab, item.id)}
                >
                  <span className="name">
                    {CATEGORY_ICONS[activeTab]} {item.name}
                  </span>
                  {item.prompt && <span className="hint">{item.prompt}</span>}
                  {item.category_hint && (
                    <span className="hint" style={{ color: "var(--text-dim)" }}>
                      适合：{item.category_hint}
                    </span>
                  )}
                </button>
              ))}
            </div>
          )}
        </div>
        <div className="capsule-picker-foot">
          <button className="secondary" onClick={onClose}>
            取消
          </button>
        </div>
      </div>
    </div>
  );
}

export { getMetaById, CATEGORY_ICONS };
