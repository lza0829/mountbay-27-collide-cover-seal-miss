import React, { useEffect, useState } from "react";
import { get, post } from "../api.js";

const 处置说明 = {
  拒绝: "唯一键前置拒：旧挂保持已挂，第二笔未落账，同票写拒绝审计。",
  覆盖: "覆盖同票：旧挂改已卸、新挂已挂、覆盖审计三件同行提交，缺一件整笔回滚。",
};

function 处置标(处置) {
  if (!处置) return <span className="静">—</span>;
  return <span className={处置 === "覆盖" ? "ok" : "bad"}>{处置}</span>;
}

export default function 冲突页() {
  const [页, set页] = useState(null);
  const [核, set核] = useState(null);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [目标, set目标] = useState({ 名空间键: "", 目标路径: "" });
  const [回执, set回执] = useState(null);

  async function 载入(参) {
    setErr("");
    const q = new URLSearchParams();
    if (参?.名空间键) q.set("名空间键", 参.名空间键);
    if (参?.目标路径) q.set("目标路径", 参.目标路径);
    const p = await get("/冲突页" + (q.toString() ? "?" + q : ""));
    set页(p);
    set目标({ 名空间键: p.名空间键, 目标路径: p.目标路径 });
    if (p.名空间键 && p.目标路径) {
      set核(
        await get(
          `/冲突核证?名空间键=${encodeURIComponent(p.名空间键)}&目标路径=${encodeURIComponent(p.目标路径)}`
        )
      );
    } else {
      set核(null);
    }
  }

  useEffect(() => {
    载入().catch((e) => setErr(String(e)));
  }, []);

  async function 装臂(臂) {
    setErr("");
    setMsg("");
    try {
      const 预 = await post(`/冲突预置/${臂}`);
      setMsg(`已装 ${臂} 预置：旧号 ${预.旧挂号} @ ${预.目标路径}`);
      await 载入({ 名空间键: 预.名空间键, 目标路径: 预.目标路径 });
    } catch (e) {
      setErr(String(e));
    }
  }

  async function 再申请(处置) {
    setErr("");
    setMsg("");
    set回执(null);
    if (!目标.名空间键) return;
    try {
      const r = await post("/演示/冲突申请", {
        名空间键: 目标.名空间键,
        目标路径: 目标.目标路径,
        源路径: "/srv/page-" + 处置,
        处置,
      });
      set回执(r);
      setMsg(`申请成功：处置=${r.处置 || "无冲突"} · 审计号 ${r.审计号 || "—"}`);
    } catch (e) {
      try {
        set回执(JSON.parse(String(e).replace(/^Error:\s*/, "")));
      } catch (_) {
        set回执(null);
      }
      setMsg("申请被拒（失败闭）");
    }
    await 载入(目标);
  }

  const 回 = 回执?.回执 || 回执;

  return (
    <div>
      <div className="牌">
        <h2>冲突页</h2>
        <p>
          同一目标键（名空间 + 目标路径）任意时刻至多一笔有效已挂；拒绝或覆盖都必须留下可核冲突审计，禁止双已挂并行无账。
        </p>
        <div className="行">
          <button className="主钮" onClick={() => 装臂("reject")}>装 reject/ 预置</button>
          <button onClick={() => 装臂("cover")}>装 cover/ 预置</button>
          <button onClick={() => 载入(目标)}>刷新目标</button>
        </div>
        <div className="行">
          <button onClick={() => 再申请("拒绝")} disabled={!目标.名空间键}>
            再申请同目标 · 处置=拒绝
          </button>
          <button onClick={() => 再申请("覆盖")} disabled={!目标.名空间键}>
            再申请同目标 · 处置=覆盖
          </button>
        </div>
        {msg && <p className="静">{msg}</p>}
        {err && <p className="bad">{err}</p>}
      </div>

      <div className="牌">
        <h3>目标键</h3>
        <div className="行">
          <span className="path">{目标.名空间键 || "—"}</span>
          <span className="path">{目标.目标路径 || "—"}</span>
          <span className="静">已挂行数 {页?.已挂行数 ?? "—"}</span>
        </div>
        {页?.目标列表?.length > 0 && (
          <table className="表">
            <thead><tr><th>名空间</th><th>目标</th><th>冲突次数</th><th>最近</th><th>翻</th></tr></thead>
            <tbody>
              {页.目标列表.map((t) => (
                <tr key={t.名空间键 + t.目标路径}>
                  <td className="path">{t.名空间键}</td>
                  <td className="path">{t.目标路径}</td>
                  <td>{t.n}</td>
                  <td className="静">{t.t}</td>
                  <td>
                    <button onClick={() => 载入({ 名空间键: t.名空间键, 目标路径: t.目标路径 })}>
                      按目标键翻历史
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {回 && (
        <div className="牌">
          <h3>申请回执</h3>
          <div className="格网">
            <div className="格"><span className="静">处置</span><b>{回.处置 || "无冲突"}</b></div>
            <div className="格"><span className="静">审计号</span><b className="path">{回.审计号 || "—"}</b></div>
            <div className="格"><span className="静">旧挂号</span><b className="path">{回.旧挂号 || "—"}</b></div>
            <div className="格"><span className="静">新挂号</span><b className="path">{回.新挂号 || "—"}</b></div>
          </div>
          {回.说明 && <p className="静">{回.说明}</p>}
          {回.回执?.审计号 && (
            <p className="静">核证闸拒绝审计号：<span className="path">{回.回执.审计号}</span></p>
          )}
        </div>
      )}

      <div className="牌">
        <h3>挂载账与核证（同屏）</h3>
        <p className="静">
          处置枚举：{页?.处置枚举?.join(" / ") || "—"}；valid=false 时申请口不得静默成功。
        </p>
        {核 && (
          <p className={核.valid ? "ok" : "bad"}>
            {核.valid ? "核证通过" : "核证未过"} · 审计 {核.审计数} 条
            {核.issues?.length > 0 && " · " + 核.issues.join("；")}
          </p>
        )}
        <table className="表">
          <thead><tr><th>挂载号</th><th>源</th><th>状态</th><th>前号</th><th>后号</th><th>申请时</th></tr></thead>
          <tbody>
            {(页?.挂载 || []).map((m) => (
              <tr key={m.挂载号}>
                <td className="path">{m.挂载号}</td>
                <td className="path">{m.源路径}</td>
                <td className={m.状态 === "已挂" ? "ok" : "静"}>{m.状态}</td>
                <td className="path">{m.前挂号 || "—"}</td>
                <td className="path">{m.后挂号 || "—"}</td>
                <td className="静">{m.申请时}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="牌">
        <h3>冲突审计</h3>
        <table className="表">
          <thead><tr><th>审计号</th><th>旧挂号</th><th>新挂号</th><th>处置</th><th>valid</th><th>申请时</th><th>说明</th></tr></thead>
          <tbody>
            {(页?.审计 || []).map((a) => (
              <tr key={a.审计号}>
                <td className="path">{a.审计号}</td>
                <td className="path">{a.旧挂号 || "—"}</td>
                <td className="path">{a.新挂号 || "—"}</td>
                <td>{处置标(a.处置)}</td>
                <td className={a.valid ? "ok" : "bad"}>{a.valid ? "true" : "false"}</td>
                <td className="静">{a.申请时}</td>
                <td className="静">{处置说明[a.处置] || a.说明}</td>
              </tr>
            ))}
            {(页?.审计 || []).length === 0 && (
              <tr><td colSpan={7} className="静">该目标键暂无冲突审计。</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
