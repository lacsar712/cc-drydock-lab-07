# drydock-07 脚本集 · 超声桩五零一禁粉饰闸

骨签：`drydock-07-超声桩五零一禁粉饰闸`　尾签：`drydock-07`

## 脚本清单

| 脚本 | 作用 | 运行方式 |
| --- | --- | --- |
| `repro_dd_f07.py` | 夹具复现功能 07：全新库播种 → 粉饰上报 → 正式厚度写口被拒 → 影子对账；RED/GREEN 退出码 | `python3 scripts/repro_dd_f07.py` |
| `shadow_reconcile_07.py` | 「同事务双写联查影子对账-07」归档：分镜一回执、分镜二正式厚度列分别落 JSON，写 `signature.json` 与耗时自检 | `python3 scripts/shadow_reconcile_07.py` |
| `race_dd_stub_ut_07.py` | `race_dd_stub_ut_07` 并发双请求 P6 压测（默认 128 轮 > 110，每轮回执+厚度两请求同窗并发，外层 16 路） | 自起服务：`python3 scripts/race_dd_stub_ut_07.py`；打已有服务：`python3 scripts/race_dd_stub_ut_07.py --base-url http://127.0.0.1:12926` |
| `patrol_five_pages_07.py` | 收工五页按固定顺序巡检 07 切口标记 + 资产 + 全量 API E2E（含 observer 403），写 `five_page_patrol.json`/`self_check.json` | `python3 scripts/patrol_five_pages_07.py --base-url http://127.0.0.1:12926` |
| `frontend_jsdom_smoke_07.js` | 可选：jsdom 真实 DOM 加载 `f07_cut.js`，断言五页共用面板渲染与三个闸按钮点击消息（17 项） | `npm i jsdom` 后 `node scripts/frontend_jsdom_smoke_07.js http://127.0.0.1:12926` |

## 测试（TDD 红→绿）

```bash
# 三个 F07 红测文件（失败测甲/乙/争用失败测）+ 原有主链回归
TMPDIR=/dev/shm python3 -m unittest discover -s tests -p 'test_dd_f07_*.py' -v
TMPDIR=/dev/shm python3 -m unittest discover -s tests -p 'test_*.py' -v
```

- `tests/test_dd_f07_a.py`：失败测甲 —— 五零一被标「已测成功」时正式厚度不得增（厚度写口盯防）。
- `tests/test_dd_f07_b.py`：失败测乙 —— 对账不得把失败桩旁影标成已测绿；`ship_registry`/`seaworth_cert` 跨模块共读同一闸真相，强制闸核验签发被拒。
- `tests/test_dd_f07_c.py`：争用失败测 —— 桩回执与厚度入账双成场景，48 轮 × 16 线程争用下正式 501 行恒 0。

## 本地起服务（端口 12926）

```bash
python3 -m venv /tmp/dd07venv
/tmp/dd07venv/bin/pip install -r backend/requirements.txt
DRYDOCK_DATA=/dev/shm/dd07-live DRYDOCK_FRONTEND=/workspace/frontend \
  /tmp/dd07venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 12926 \
  --app-dir /workspace/backend
# 登录：dispatcher / drydock（写）；observer / drydock（只读）
```

五页 07 切口巡检顺序：`/hull-thickness`（船体测厚）→ `/seaworth-cert`（适航放行证/业务页07详情）
→ `/ships`（船名册）→ `/dock-intake`（进坞申请）→ `/repair-orders`（修复工单）。

## 归档产物

全部位于 `archive/drydock-07/`：

- `logs/01_red_missing_gate.log` —— 首红：闸模块缺失，三测试 ImportError。
- `logs/02_repro_naive_red.log` / `03_red_behavioral_naive.log` —— 有意的朴素 vulnerability 复现红象。
- `logs/04_repro_final_green.log`、`logs/05_green_all.log` —— 最终闸绿证。
- `scene_01_receipt_501.json` —— 五零一回执分镜（HTTP 501 / ok=false / 真实失败 + 粉饰声称留痕）。
- `scene_02_formal_thickness_07.json` —— 正式厚度列分镜（UT-PILE-501 恒 0 行）。
- `shadow_reconcile_07.json` —— 同事务双写联查影子对账-07。
- `race_dd_stub_ut_07.report.json` —— P6 并发压测报告（128 轮 / 256 双请求）。
- `signature.json` —— 骨签尾签、校验清单、耗时自检：通过。
- `five_page_patrol.json`、`self_check.json` —— 收工五页巡检与总自检。
