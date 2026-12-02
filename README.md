# cc-drydock-lab · 坞检台

**领域**：其他垂类 · 其他（船舶坞修适航）  
**题号前缀**：`drydock-*`  
**端口**：12920  
**栈**：Starlette + Uvicorn + SQLite；多 HTML 真翻页 + 左侧钢蓝导航轨

## 主链（中文 UI）

船名册 → 进坞申请 → 船体测厚 → 缺陷分级 → 修复工单 → 适航放行证（草案/正式，正式签发作废草案）→ 扣留匣 → 出坞贯验

## 账号

| 用户名 | 密码 | 权限 |
|--------|------|------|
| dispatcher | drydock | 写库 |
| observer | drydock | 只读 |

## 启动

```powershell
cd claude-workspace/cc-drydock-lab
docker compose up -d --build
```

登录：http://127.0.0.1:12920/login

## 自检

```powershell
cd claude-workspace/scripts
python _baseline_thickness.py cc-drydock-lab
python _smoke_lab_access.py --dir ../cc-drydock-lab
```

## 外部设备占位

- `GET/POST /api/stubs/ultrasonic-gauge` → 501
- `GET/POST /api/stubs/dock-gate-plc` → 501

## 目录

- `backend/` Starlette 路由、services、seed、db
- `frontend/` 多页 HTML + `js/pages/*.js`
- `tests/` 主链与 seed 单测

---

## F07 主能力 · 超声桩五零一禁粉饰闸

骨签（pinned）：`drydock-07-超声桩五零一禁粉饰闸`　尾签：`drydock-07`

叙事：测厚仪值席拒吃超声桩粉饰——浙甬运7（IMO `9311444`，seed id=3）的超声桩
`UT-PILE-501`（呼应占位桩 HTTP 501）被标成「已测成功」。闸以设备真实回执
（`/api/stubs/ultrasonic-gauge` → HTTP 501 / `ok=false` / 真实结果「失败」）定边，
席位声称不被采信；五零一回执与厚度正式额度**分镜**，粉饰影只许旁列。

**择定拓扑（闸键快照 + 旁路账册，双轨分镜）**：

- `ut_pile_receipts`：分镜一，桩回执账（每次事件追加，设备真相指纹 `f07fp-*`）。
- `dock_inspection_snapshots`：闸轨，每桩一个 `gate_key`（501 基线
  `drydock-07:坞检快照:浙甬运7:UT-PILE-501`），恒 `BLOCKED_FAIL / real_tested=0`，
  拒回刷并累积 `rewrite_count`；现行总览改读 `real_tested_piles()` 真实已测集合。
- `pile_whitewash_shadows`：旁路轨，粉饰影 `reconcile_state` 恒「旁影」，永不标绿、
  永不进 `green_fingerprints`。
- `thickness_readings` 新增 `pile_code/source` 与部分唯一索引
  `ux_thickness_pile_code`；带桩码的正式写口只走
  `services/ut_pile_gate.attempt_formal_thickness`，闸闭即 409 并留 `formal_write` 旁影。
- 跨模块共享同一闸真相：`ship_registry.ship_gate_summary`、
  `seaworth_cert.hull_clearance` 与 `issue_formal_from_draft(enforce_pile_gate=True)`
  （违例抛 `PileGateBlocked` / HTTP 409 `F07-CERT-GATE-BLOCKED`）。
  **不是只改 dock_intake 的单点救齐**。

**TDD 红→绿**：`tests/test_dd_f07_a.py`（失败测甲：厚度写口，501 标成功时正式列不增）、
`tests/test_dd_f07_b.py`（失败测乙：对账不得把失败桩影标绿 + 三模块共读 + 适航强闸拒签）、
`tests/test_dd_f07_c.py`（争用失败测：48 轮 × 16 线程，回执与厚度双成不得落地）。
完整套件 9 tests 全绿（日志 `archive/drydock-07/logs/05_green_all.log`）。

**前端五页 07 切口**（共用 `frontend/js/f07_cut.js` + `frontend/css/f07_gate.css`，
面板 `#f07-cut[data-mode]`）：船体测厚 `hull` → 适航放行证 `cert`（业务页07详情 +
强制闸核验签发按钮）→ 船名册 `ships`（表格新增「07 超声桩闸」共享真相列）→
进坞申请 `dock` → 修复工单 `repair`。船体测厚表单新增桩码字段、表格新增桩码/来源列。

**脚本与归档**（`scripts/`，产物在 `archive/drydock-07/`）：

```bash
TMPDIR=/dev/shm python3 scripts/repro_dd_f07.py            # 夹具复现（GREEN 退出 0）
python3 scripts/shadow_reconcile_07.py                     # 分镜归档 + 耗时自检：通过
python3 scripts/race_dd_stub_ut_07.py                      # race_dd_stub_ut_07：128 轮 >110，256 双请求
python3 scripts/patrol_five_pages_07.py --base-url http://127.0.0.1:12926
```

- `scene_01_receipt_501.json` / `scene_02_formal_thickness_07.json`：五零一回执与厚度列分镜归档。
- `shadow_reconcile_07.json`：**同事务双写联查影子对账-07**（`OK_SPLIT`、formal=0、绿影=0）。
- `race_dd_stub_ut_07.report.json`：P6 报告（128/128 回执 BLOCKED、128/128 厚度 409、0 异常）。
- `five_page_patrol.json` / `self_check.json`：五页顺序巡检与「耗时自检：通过」。
- `frontend_render_smoke.json`：jsdom 真实 DOM 渲染 + 按钮点击 17/17。

本地核验端口：容器内 12920；drydock-07 冒烟映射 `127.0.0.1:12926`
（`DRYDOCK_DATA` 建议指向 tmpfs 以获得快速 SQLite 提交）。