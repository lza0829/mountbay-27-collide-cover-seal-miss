
"""挂载命名冲突 · 自动化断言（夹具 09-target-path-collide）。

覆盖：
1. 前置拒臂：先挂目标 → 再申请同目标，409 失败闭；已挂行数=1，旧号仍有效，拒绝审计可查。
2. 覆盖臂：成功后仅新号已挂，旧号已卸且可回翻；覆盖审计可查。
3. 并发双申请：不得留下两行已挂。
4. 覆盖臂半截杀进程：整笔回滚到申请前，旧挂仍已挂、新号/审计不残留。
5. 负例「无审计覆盖」：核证必须 valid=false，申请口失败闭。

用法：
    python -I _冲突断言.py            # 进程内 TestClient
    python -I _冲突断言.py --进程杀      # 真实进程，验证 os._exit 半截回滚
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:  
    sys.path.insert(0, str(ROOT))
预置根 = ROOT.parent / "fixtures"
失败 = []


def 记名(名: str, 过: bool, 详情: str = "") -> None:
    print(("  PASS  " if 过 else "  FAIL  ") + 名 + (("  · " + 详情) if 详情 else ""))
    if not 过:
        失败.append(名 + ("：" + 详情 if 详情 else ""))


def 断言(名: str, 条件: bool, 详情: str = "") -> None:
    记名(名, bool(条件), 详情)


def 数库(库: Path, sql: str, 参=()) -> int:
    c = sqlite3.connect(库)
    try:
        return c.execute(sql, 参).fetchone()[0]
    finally:
        c.close()


def 查库(库: Path, sql: str, 参=()):
    c = sqlite3.connect(库)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, 参).fetchall()]
    finally:
        c.close()


def 新库居民(tmp: Path) -> Path:
    d = tmp / "数据"
    d.mkdir(parents=True, exist_ok=True)
    return d





def 进程内() -> None:
    import importlib

    tmp = Path(tempfile.mkdtemp(prefix="冲突-断言-"))
    os.environ["数据目录"] = str(新库居民(tmp))
    os.environ["预置目录"] = str(预置根)
    os.environ["允许故障注入"] = "1"
    for m in list(sys.modules):
        if m == "app" or m.startswith("app."):
            del sys.modules[m]
    from fastapi.testclient import TestClient

    from app.db import 库路径
    from app.main import app

    with TestClient(app) as c:
        健康 = c.get("/健康").json()
        断言("健康", 健康.get("ok") is True, json.dumps(健康, ensure_ascii=False))

        
        r = c.post("/冲突预置/reject")
        断言("拒臂预置装载 200", r.status_code == 200, r.text[:200])
        预 = r.json()
        ns, 目标, 旧号 = 预["名空间键"], 预["目标路径"], 预["旧挂号"]
        再 = 预["再申请"]

        第一 = c.post(
            "/演示/冲突申请", json={**再, "名空间键": ns, "目标路径": 目标}
        )
        断言("拒臂第二笔 409", 第一.status_code == 409, 第一.text[:300])
        回 = 第一.json()
        断言("拒臂回执 处置=拒绝", 回.get("处置") == "拒绝", json.dumps(回, ensure_ascii=False))
        断言("拒臂回执带审计号", bool(回.get("审计号")), str(回.get("审计号")))
        断言(
            "拒臂已挂行数=1",
            数库(库路径, "SELECT COUNT(*) FROM 挂载账 WHERE 名空间键=? AND 目标路径=? AND 状态='已挂'", (ns, 目标)) == 1,
        )
        旧行 = 查库(库路径, "SELECT * FROM 挂载账 WHERE 挂载号=?", (旧号,))[0]
        断言("拒臂旧号仍有效", 旧行["状态"] == "已挂", 旧行["状态"])
        审 = 查库(库路径, "SELECT * FROM 冲突审计 WHERE 审计号=?", (回["审计号"],))
        断言("拒臂审计可查", len(审) == 1 and 审[0]["处置"] == "拒绝")
        断言("拒臂审计旧号对票", bool(审) and 审[0]["旧挂号"] == 旧号)
        断言("拒臂审计 valid=1", bool(审) and 审[0]["valid"] == 1)
        断言("拒臂回执新号未落账", 数库(库路径, "SELECT COUNT(*) FROM 挂载账 WHERE 挂载号=?", (回["新挂号"],)) == 0)
        拒核 = c.get("/冲突核证", params={"名空间键": ns, "目标路径": 目标}).json()
        断言("拒臂核证 valid", 拒核["valid"] is True, json.dumps(拒核["issues"], ensure_ascii=False))

        
        r = c.post("/冲突预置/cover")
        断言("覆盖臂预置装载 200", r.status_code == 200, r.text[:200])
        预2 = r.json()
        ns2, 目标2, 旧号2 = 预2["名空间键"], 预2["目标路径"], 预2["旧挂号"]
        再2 = 预2["再申请"]
        第二 = c.post("/演示/冲突申请", json={**再2, "名空间键": ns2, "目标路径": 目标2})
        断言("覆盖臂 200", 第二.status_code == 200, 第二.text[:300])
        回2 = 第二.json()
        新号2 = 回2.get("新挂号", "")
        断言("覆盖回执 处置=覆盖", 回2.get("处置") == "覆盖", json.dumps(回2, ensure_ascii=False))
        断言("覆盖回执 审计号", bool(回2.get("审计号")))
        断言(
            "覆盖后已挂行数=1",
            数库(库路径, "SELECT COUNT(*) FROM 挂载账 WHERE 名空间键=? AND 目标路径=? AND 状态='已挂'", (ns2, 目标2)) == 1,
        )
        新行 = 查库(库路径, "SELECT * FROM 挂载账 WHERE 挂载号=?", (新号2,))
        断言("覆盖后仅新号已挂", len(新行) == 1 and 新行[0]["状态"] == "已挂" and 新行[0]["前挂号"] == 旧号2)
        旧行2 = 查库(库路径, "SELECT * FROM 挂载账 WHERE 挂载号=?", (旧号2,))[0]
        断言("覆盖后旧号已卸", 旧行2["状态"] == "已卸", 旧行2["状态"])
        断言("覆盖后旧号可回翻(后号)", 旧行2["后挂号"] == 新号2, 旧行2["后挂号"])
        审2 = 查库(库路径, "SELECT * FROM 冲突审计 WHERE 审计号=?", (回2["审计号"],))
        断言("覆盖审计可查", len(审2) == 1 and 审2[0]["处置"] == "覆盖")
        断言(
            "覆盖审计对票",
            bool(审2) and 审2[0]["旧挂号"] == 旧号2 and 审2[0]["新挂号"] == 新号2,
        )
        覆核 = c.get("/冲突核证", params={"名空间键": ns2, "目标路径": 目标2}).json()
        断言("覆盖臂核证 valid", 覆核["valid"] is True, json.dumps(覆核["issues"], ensure_ascii=False))
        页 = c.get("/冲突页", params={"名空间键": ns2, "目标路径": 目标2}).json()
        断言(
            "冲突页同屏旧/新号与处置",
            any(m["挂载号"] == 旧号2 for m in 页["挂载"])
            and any(m["挂载号"] == 新号2 for m in 页["挂载"])
            and all(a["处置"] in ("拒绝", "覆盖") for a in 页["审计"])
            and 页["处置枚举"] == ["拒绝", "覆盖"],
        )
        断言("冲突页当前已挂仅新号", 页["当前已挂"] == [新号2] and 页["已挂行数"] == 1)

        
        ns3 = c.post("/演示/入册", json={"别名": "并发靶"}).json()["名空间键"]
        目标3 = "/mnt/race"
        c.post(
            "/演示/冲突申请",
            json={"名空间键": ns3, "目标路径": 目标3, "源路径": "/srv/seed", "处置": "拒绝"},
        )  
        并发结果 = []

        def 一(处置):
            try:
                并发结果.append(
                    (
                        c.post(
                            "/演示/冲突申请",
                            json={
                                "名空间键": ns3,
                                "目标路径": 目标3,
                                "源路径": "/srv/race-" + 处置,
                                "处置": 处置,
                            },
                        ).status_code,
                        处置,
                    )
                )
            except Exception as e:  
                并发结果.append((-1, 处置, str(e)))

        线程 = []
        import threading

        for i in range(8):
            处置 = "拒绝" if i % 2 == 0 else "覆盖"
            t = threading.Thread(target=一, args=(处置,))
            线程.append(t)
            t.start()
        for t in 线程:
            t.join()
        已挂3 = 数库(
            库路径,
            "SELECT COUNT(*) FROM 挂载账 WHERE 名空间键=? AND 目标路径=? AND 状态='已挂'",
            (ns3, 目标3),
        )
        断言("并发后已挂行数=1", 已挂3 == 1, f"实得 {已挂3}；结果 {并发结果}")
        ns3核 = c.get("/冲突核证", params={"名空间键": ns3, "目标路径": 目标3}).json()
        断言("并发后核证 valid", ns3核["valid"] is True, json.dumps(ns3核["issues"], ensure_ascii=False))

        
        ns5 = c.post("/演示/入册", json={"别名": "无审计负例"}).json()["名空间键"]
        目标5 = "/mnt/noaudit"
        先5 = c.post(
            "/演示/冲突申请",
            json={"名空间键": ns5, "目标路径": 目标5, "源路径": "/srv/a", "处置": "拒绝"},
        ).json()
        
        坏 = 查库(库路径, "SELECT * FROM 挂载账")  
        with sqlite3.connect(库路径) as conn:
            conn.execute(
                "UPDATE 挂载账 SET 状态='已卸', 后挂号='mt-deadbeef' WHERE 挂载号=?",
                (先5["挂载号"],),
            )
            conn.execute(
                """INSERT INTO 挂载账(挂载号,名空间键,源路径,目标路径,模式,传播,状态,只读,申请时,前挂号)
                   VALUES ('mt-deadbeef',?,?,?, 'bind','private','已挂',0,?,?)""",
                (ns5, "/srv/x", 目标5, "2026-01-01T00:00:00Z", 先5["挂载号"]),
            )
            conn.commit()
        负核 = c.get("/冲突核证", params={"名空间键": ns5, "目标路径": 目标5}).json()
        断言("无审计覆盖 核证 valid=false", 负核["valid"] is False, json.dumps(负核["issues"], ensure_ascii=False))
        负申 = c.post(
            "/演示/冲突申请",
            json={"名空间键": ns5, "目标路径": 目标5, "源路径": "/srv/y", "处置": "覆盖"},
        )
        断言("无审计覆盖 申请口失败闭(409)", 负申.status_code == 409, 负申.text[:200])
        断言(
            "无审计覆盖 未静默成功(已挂行数未增)",
            数库(库路径, "SELECT COUNT(*) FROM 挂载账 WHERE 名空间键=? AND 目标路径=? AND 状态='已挂'", (ns5, 目标5)) == 1,
        )

        
        nsA = c.post("/演示/入册", json={"别名": "邻名空间A"}).json()["名空间键"]
        nsB = c.post("/演示/入册", json={"别名": "邻名空间B"}).json()["名空间键"]
        目标N = "/mnt/neighbor"
        A = c.post(
            "/演示/冲突申请",
            json={"名空间键": nsA, "目标路径": 目标N, "源路径": "/srv/a", "处置": "拒绝"},
        ).json()
        B = c.post(
            "/演示/冲突申请",
            json={"名空间键": nsB, "目标路径": 目标N, "源路径": "/srv/b", "处置": "拒绝"},
        ).json()
        断言(
            "邻名空间同目标键互不串用",
            A.get("成功") is True
            and B.get("成功") is True
            and 数库(库路径, "SELECT COUNT(*) FROM 挂载账 WHERE 目标路径=? AND 状态='已挂'", (目标N,)) == 2,
        )

        
        r = c.post("/冲突预置/cover")
        预4 = r.json()
        ns4, 目标4, 旧号4 = 预4["名空间键"], 预4["目标路径"], 预4["旧挂号"]
        审计前 = 数库(
            库路径, "SELECT COUNT(*) FROM 冲突审计 WHERE 名空间键=? AND 目标路径=?", (ns4, 目标4)
        )
        半 = c.post(
            "/演示/冲突申请",
            json={
                **预4["再申请"],
                "名空间键": ns4,
                "目标路径": 目标4,
                "故障点": "覆盖缺审计",
            },
        )
        断言("覆盖缺审计 非 2xx", 半.status_code >= 400, 半.text[:200])
        旧4 = 查库(库路径, "SELECT * FROM 挂载账 WHERE 挂载号=?", (旧号4,))[0]
        断言("缺审计回滚后旧挂仍已挂", 旧4["状态"] == "已挂", 旧4["状态"])
        断言("缺审计回滚后旧号无后号残留", 旧4["后挂号"] == "", 旧4["后挂号"])
        断言(
            "缺审计回滚后已挂行数保持 1",
            数库(库路径, "SELECT COUNT(*) FROM 挂载账 WHERE 名空间键=? AND 目标路径=? AND 状态='已挂'", (ns4, 目标4)) == 1,
        )
        断言(
            "缺审计回滚后审计数不变",
            数库(库路径, "SELECT COUNT(*) FROM 冲突审计 WHERE 名空间键=? AND 目标路径=?", (ns4, 目标4)) == 审计前,
            f"前 {审计前}",
        )

    print("\n[进程内断言完成]")
    shutil.rmtree(tmp, ignore_errors=True)





def 进程杀() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="冲突-杀-"))
    数据 = 新库居民(tmp)
    库 = 数据 / "载界.db"
    端口 = 12299
    环境 = {
        **os.environ,
        "数据目录": str(数据),
        "预置目录": str(预置根),
        "允许故障注入": "1",
    }
    调用 = _起服务(端口, 环境)
    try:
        调用("POST", "/健康", None)
        r = 调用("POST", "/冲突预置/cover", {})
        assert r[0] == 200, r
        预 = r[1]
        ns, 目标, 旧号 = 预["名空间键"], 预["目标路径"], 预["旧挂号"]
        前挂数 = 数库(库, "SELECT COUNT(*) FROM 挂载账 WHERE 名空间键=? AND 目标路径=? AND 状态='已挂'", (ns, 目标))
        assert 前挂数 == 1, 前挂数

        
        try:
            调用(
                "POST",
                "/演示/冲突申请",
                {
                    **预["再申请"],
                    "名空间键": ns,
                    "目标路径": 目标,
                    "故障点": "覆盖半截",
                },
            )
        except Exception:
            pass
        time.sleep(0.5)
    finally:
        _停服务(端口)

    旧行 = 查库(库, "SELECT * FROM 挂载账 WHERE 挂载号=?", (旧号,))
    断言("杀进程后旧挂仍已挂", bool(旧行) and 旧行[0]["状态"] == "已挂", 旧行[0]["状态"] if 旧行 else "缺行")
    断言("杀进程后旧号无后号残留", bool(旧行) and 旧行[0]["后挂号"] == "", 旧行[0]["后挂号"] if 旧行 else "")
    断言(
        "杀进程后已挂行数回到申请前",
        数库(库, "SELECT COUNT(*) FROM 挂载账 WHERE 名空间键=? AND 目标路径=? AND 状态='已挂'", (ns, 目标)) == 1,
    )
    断言(
        "杀进程后无新挂残留",
        数库(库, "SELECT COUNT(*) FROM 挂载账 WHERE 名空间键=? AND 目标路径=?", (ns, 目标)) == 1,
    )
    断言(
        "杀进程后无审计残留",
        数库(库, "SELECT COUNT(*) FROM 冲突审计 WHERE 名空间键=? AND 目标路径=?", (ns, 目标)) == 0,
    )
    shutil.rmtree(tmp, ignore_errors=True)
    print("\n[进程杀断言完成]")


def _起服务(端口: int, 环境: dict):
    日志 = tempfile.NamedTemporaryFile(prefix="冲突-uvicorn-", suffix=".log", delete=False)
    p = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(端口)],
        cwd=str(ROOT),
        env=环境,
        stdout=日志,
        stderr=subprocess.STDOUT,
    )
    基 = f"http://127.0.0.1:{端口}"
    就绪 = False
    import socket

    for _ in range(900):  
        if p.poll() is not None:
            break
        try:
            with socket.create_connection(("127.0.0.1", 端口), timeout=0.3):
                pass
        except OSError:
            time.sleep(0.1)
            continue
        try:
            with urllib.request.urlopen(基 + quote("/健康"), timeout=2):
                就绪 = True
                break
        except Exception:  
            time.sleep(0.1)
    if not 就绪:
        p.terminate()
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
        日志.close()
        内容 = Path(日志.name).read_text(encoding="utf-8", errors="replace")[-2000:]
        raise RuntimeError(f"服务未就绪：{内容}")

    def 调用(method: str, path: str, 体):
        data = None if 体 is None else json.dumps(体).encode()
        req = urllib.request.Request(
            基 + quote(path), data=data, method=method,
            headers={"Content-Type": "application/json"} if data else {},
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode() or "{}")
        except (ConnectionError, urllib.error.URLError):
            raise

    return 调用


def _停服务(端口: int) -> None:
    
    try:
        subprocess.run(
            ["pkill", "-f", f"uvicorn app.main:app --host 127.0.0.1 --port {端口}"],
            check=False,
            capture_output=True,
        )
    except FileNotFoundError:
        pass


if __name__ == "__main__":
    if "--进程杀" in sys.argv:
        进程杀()
    else:
        进程内()
    if 失败:
        print(f"\n共 {len(失败)} 条断言失败：")
        for f in 失败:
            print("  -", f)
        sys.exit(1)
    print("\n全部断言通过")
