import React, { useState, useRef, useEffect, useMemo } from "react";
import CameraCapsulePicker, { getMetaById, CATEGORY_ICONS } from "./CameraCapsulePicker.jsx";

function TextBlock({ value, onCommit, disabled }) {
  const ref = useRef(null);
  const isEditing = useRef(false);

  useEffect(() => {
    if (isEditing.current || !ref.current) return;
    const next = value || "";
    if (ref.current.textContent !== next) {
      ref.current.textContent = next;
    }
  }, [value]);

  return (
    <span
      ref={ref}
      contentEditable={!disabled}
      suppressContentEditableWarning
      className="prompt-text-block"
      onFocus={() => {
        isEditing.current = true;
      }}
      onInput={(e) => {
        onCommit(e.currentTarget.textContent || "");
      }}
      onBlur={(e) => {
        isEditing.current = false;
        onCommit(e.currentTarget.textContent || "");
      }}
    />
  );
}

function Capsule({ block, presets, onChange, onRemove }) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const meta = getMetaById(presets, block.category, block.id);
  const icon = CATEGORY_ICONS[block.category] || "◇";
  const dropdownRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    function handleClick(e) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, [open]);

  const sameCategory = useMemo(() => {
    const map = {
      framing: "framings",
      move_id: "camera_moves",
      speed: "camera_speeds",
      angle: "camera_angles",
      emotion: "camera_emotions",
      action: "camera_actions",
    };
    const key = map[block.category];
    return presets?.[key] || [];
  }, [presets, block.category]);

  const filtered = sameCategory.filter((it) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return [it.id, it.name, it.prompt, it.category_hint]
      .filter(Boolean)
      .join(" ")
      .toLowerCase()
      .includes(q);
  });

  return (
    <span className="prompt-capsule" data-category={block.category} data-icon={icon}>
      <span onClick={() => setOpen((o) => !o)} style={{ cursor: "pointer" }}>
        {meta?.name || block.id}
      </span>
      <button
        className="prompt-capsule-remove"
        onClick={(e) => {
          e.stopPropagation();
          onRemove();
        }}
        aria-label="删除胶囊"
        type="button"
      >
        ×
      </button>
      {open && (
        <span
          ref={dropdownRef}
          className="capsule-dropdown"
          onClick={(e) => e.stopPropagation()}
        >
          <input
            className="search"
            type="text"
            placeholder="搜索同分类运镜..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            autoFocus
          />
          {filtered.length === 0 ? (
            <div className="opt">没有匹配项</div>
          ) : (
            filtered.map((it) => (
              <button
                key={it.id}
                className="opt"
                onClick={() => {
                  onChange(block.category, it.id);
                  setOpen(false);
                  setSearch("");
                }}
              >
                <span className="name">{it.name}</span>
                {it.category_hint && <span className="hint">{it.category_hint}</span>}
              </button>
            ))
          )}
        </span>
      )}
    </span>
  );
}

function normalizeBlocks(blocks) {
  if (!Array.isArray(blocks) || blocks.length === 0) {
    return [{ type: "text", text: "" }];
  }
  return blocks;
}

function mergeAdjacentText(blocks) {
  const merged = [];
  for (const b of blocks) {
    if (!b) continue;
    if (b.type === "text") {
      if (merged.length > 0 && merged[merged.length - 1].type === "text") {
        merged[merged.length - 1] = {
          type: "text",
          text: merged[merged.length - 1].text + (b.text || ""),
        };
      } else {
        merged.push({ type: "text", text: b.text || "" });
      }
    } else {
      merged.push({ ...b });
    }
  }
  if (merged.length === 0) {
    merged.push({ type: "text", text: "" });
  }
  return merged;
}

export default function PromptBlockEditor({ value, onChange, presets, disabled, blocksRef }) {
  const [showPicker, setShowPicker] = useState(false);
  const blocks = useMemo(() => normalizeBlocks(value), [value]);

  function commit(newBlocks) {
    const merged = mergeAdjacentText(newBlocks);
    if (blocksRef) {
      blocksRef.current = merged;
    }
    onChange(merged);
  }

  useEffect(() => {
    if (blocksRef) {
      blocksRef.current = blocks;
    }
  }, [blocks, blocksRef]);

  function addCapsule(category, id) {
    const newBlocks = [
      ...blocks,
      { type: "text", text: "" },
      { type: "capsule", category, id },
      { type: "text", text: "" },
    ];
    commit(newBlocks);
  }

  function updateText(index, newText) {
    const newBlocks = blocks.map((b, i) =>
      i === index && b.type === "text" ? { ...b, text: newText } : b
    );
    commit(newBlocks);
  }

  function removeBlock(index) {
    const newBlocks = blocks.filter((_, i) => i !== index);
    commit(newBlocks);
  }

  function changeCapsule(index, category, id) {
    const newBlocks = blocks.map((b, i) =>
      i === index && b.type === "capsule" ? { ...b, category, id } : b
    );
    commit(newBlocks);
  }

  return (
    <div className="prompt-block-editor">
      <div className="prompt-block-toolbar">
        <span className="label">📜 提示词块 · 共 {blocks.length} 块</span>
        <button
          className="prompt-block-add"
          type="button"
          disabled={disabled}
          onClick={() => setShowPicker(true)}
        >
          + 插入运镜
        </button>
      </div>
      <div className="prompt-block-flow">
        {blocks.map((b, i) =>
          b.type === "text" ? (
            <TextBlock
              key={`text-${i}`}
              value={b.text}
              onCommit={(t) => updateText(i, t)}
              disabled={disabled}
            />
          ) : (
            <Capsule
              key={`capsule-${i}-${b.category}-${b.id}`}
              block={b}
              presets={presets}
              onChange={(cat, id) => changeCapsule(i, cat, id)}
              onRemove={() => removeBlock(i)}
            />
          )
        )}
      </div>
      {showPicker && (
        <CameraCapsulePicker
          presets={presets}
          onPick={(cat, id) => {
            addCapsule(cat, id);
            setShowPicker(false);
          }}
          onClose={() => setShowPicker(false)}
        />
      )}
    </div>
  );
}

export { normalizeBlocks, mergeAdjacentText };
