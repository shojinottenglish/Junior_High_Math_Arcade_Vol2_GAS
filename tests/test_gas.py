#!/usr/bin/env python3
"""
中学数学ゲームアーケード Vol.2 — GAS版 総合検証テストスイート (tests/test_gas.py)
================================================================================
1. gas/appsscript.json マニフェスト検証 (V8 / Asia/Tokyo / ANYONE_ANONYMOUS)
2. gas/Code.gs の node --check 構文検証＆必須サーバー関数・4シート・LockService検証
3. gas/Index.html の <?!= include(...) ?> テンプレート展開＆全インライン <script> の node --check (0エラー)
4. Node.js による ArcadeEngine.html 全6ゲーム × Lv.0〜Lv.3 × 15問＝計360問の厳密数学検算＆24体ガチャ抽選検証
5. Node.js による GasBridge.html 全11エンドポイント透過インターセプト＆google.script.run 同期E2E検証
6. preview_local.py によるライブHTTP配信テスト
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
GAS_DIR = ROOT_DIR / "gas"
sys.path.insert(0, str(ROOT_DIR))

import preview_local  # noqa: E402

SCRIPT_RE = re.compile(r"<script\b[^>]*>([\s\S]*?)</script>", re.IGNORECASE)


def extract_script_from_partial(filename: str) -> str:
    text = (GAS_DIR / filename).read_text(encoding="utf-8")
    matches = SCRIPT_RE.findall(text)
    if not matches:
        raise AssertionError(f"No <script> block found in {filename}")
    return "\n".join(matches)


def run_node_check(js_code: str, label: str) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tmp:
        tmp.write(js_code)
        tmp_path = Path(tmp.name)
    try:
        proc = subprocess.run(
            ["node", "--check", str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0:
            raise AssertionError(f"node --check failed for {label}:\n{proc.stderr}\n{proc.stdout}")
    finally:
        tmp_path.unlink(missing_ok=True)


def run_node_script(js_code: str) -> subprocess.CompletedProcess[str]:
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tmp:
        tmp.write(js_code)
        tmp_path = Path(tmp.name)
    try:
        return subprocess.run(
            ["node", str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=25,
        )
    finally:
        tmp_path.unlink(missing_ok=True)


class TestGasEdition(unittest.TestCase):
    def test_01_appsscript_manifest(self):
        manifest_path = GAS_DIR / "appsscript.json"
        self.assertTrue(manifest_path.exists())
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(data.get("runtimeVersion"), "V8")
        self.assertEqual(data.get("timeZone"), "Asia/Tokyo")
        self.assertEqual(data.get("webapp", {}).get("access"), "ANYONE_ANONYMOUS")
        self.assertEqual(data.get("webapp", {}).get("executeAs"), "USER_DEPLOYING")

    def test_02_code_gs_syntax_and_required_symbols(self):
        code_path = GAS_DIR / "Code.gs"
        self.assertTrue(code_path.exists())
        code = code_path.read_text(encoding="utf-8")

        # 1. Pure V8 JS syntax check via node --check
        run_node_check(code, "gas/Code.gs")

        # 2. Required functions
        required_fns = [
            "function doGet(",
            "function include(",
            "function getOrCreateSpreadsheet_(",
            "function gasLoadPlayer(",
            "function gasSaveResult(",
            "function gasSavePlayerState(",
            "function gasGetClassLeaderboard(",
            "function gasResolveRevenge(",
        ]
        for sig in required_fns:
            self.assertIn(sig, code, f"Missing required GAS function signature: {sig}")

        # 3. Required 4 sheets, LockService, iframe ALLOWALL, viewport
        for token in [
            "クラスランキング",
            "生徒ステータス",
            "プレイ履歴ログ",
            "リベンジ苦手集計",
            "LockService.getScriptLock()",
            "ALLOWALL",
            "viewport",
        ]:
            self.assertIn(token, code, f"Missing required token in Code.gs: {token}")

    def test_03_template_expansion_and_all_inline_scripts_node_check(self):
        html = preview_local.render_gas_index(GAS_DIR)
        self.assertGreater(len(html), 250_000, "Expanded HTML unexpectedly small")

        # Zero unresolved GAS template tags
        self.assertNotIn("<?!=", html)
        self.assertNotIn("include(", html)

        # Python-only buttons/license references removed
        self.assertNotIn('id="btn-download-zip"', html)
        self.assertNotIn('id="btn-license-status"', html)
        self.assertNotIn("JMA2License", html)

        # GAS cloud badge present
        self.assertIn('id="gas-cloud-badge"', html)
        self.assertIn("クラススプレッドシート連携", html)

        # Extract all inline <script> blocks and verify each with node --check
        scripts = SCRIPT_RE.findall(html)
        self.assertEqual(
            len(scripts),
            11,
            f"Expected 11 inline <script> blocks (ArcadeEngine, GasBridge, MathRender, SoundFX, 6 Games, App), got {len(scripts)}",
        )
        for idx, script_body in enumerate(scripts, start=1):
            self.assertGreater(len(script_body.strip()), 200, f"Script block #{idx} unexpectedly short")
            run_node_check(script_body, f"expanded Index.html inline <script> #{idx}")

    def test_04_arcade_engine_360_problems_and_24_gacha(self):
        engine_js = extract_script_from_partial("ArcadeEngine.html")

        harness = r"""
const assert = require("assert");
const engine = globalThis.ArcadeEngine;
assert(engine, "ArcadeEngine not exported");

const ALL_GAME_IDS = [
  "elevator",
  "balance",
  "graph_shooter",
  "algebra_drop",
  "geometry_bridge",
  "boss_rpg"
];

// 1. Games catalog & 24 mini-lessons (6 games x 4 levels)
const catalog = engine.getGamesCatalog();
assert.deepStrictEqual(catalog.map(g => g.id), ALL_GAME_IDS);
for (const g of catalog) {
  assert(g.title, "Missing game title");
  for (const lv of [0, 1, 2, 3]) {
    const ml = engine.getMiniLesson(g.id, lv);
    assert(ml && ml.title && Array.isArray(ml.rules) && ml.rules.length >= 2, `Missing mini_lesson ${g.id} Lv.${lv}`);
  }
}

// 2. Generate 6 games x 4 levels x 15 problems = 360 problems & mathematically verify every single one!
let totalVerified = 0;
for (const gid of ALL_GAME_IDS) {
  for (const lv of [0, 1, 2, 3]) {
    const probs = engine.generateGamePack(gid, lv, 15, 2026 + lv * 31 + ALL_GAME_IDS.indexOf(gid) * 97);
    assert.strictEqual(probs.length, 15, `Expected 15 problems for ${gid} Lv.${lv}`);

    for (const p of probs) {
      assert(p.prompt && p.prompt.length > 0, `${gid} missing prompt`);
      assert(p.hint && p.hint.length > 0, `${gid} missing hint`);
      assert(p.explanation && p.explanation.length > 0, `${gid} missing explanation`);
      assert(p.expected !== undefined && p.expected !== null && String(p.expected).length > 0, `${gid} missing expected`);

      if (gid === "elevator") {
        const tf = p.target_floor;
        assert(Number.isInteger(tf) && tf >= -12 && tf <= 12, `Elevator out of bounds: ${tf}`);
        assert.strictEqual(new Set(p.choices).size, 4, `Elevator duplicate choices: ${JSON.stringify(p.choices)}`);
        assert(p.choices.includes(tf), `Elevator target ${tf} not in choices`);
        assert.strictEqual(p.expected, String(tf));
      } else if (gid === "balance") {
        const sol = p.solution;
        const lhs = p.left_x * sol + p.left_c;
        const rhs = p.right_x * sol + p.right_c;
        assert.strictEqual(lhs, rhs, `Balance equation mismatch: ${JSON.stringify(p)}`);
        // Replay step_ops to verify exact transformation to (1, 0, 0, sol)
        let lx = p.left_x, lc = p.left_c, rx = p.right_x, rc = p.right_c;
        for (const st of p.step_ops) {
          if (st.divide_by !== 1) {
            assert(lx % st.divide_by === 0, `lx=${lx} not divisible by ${st.divide_by}`);
            assert(rc % st.divide_by === 0, `rc=${rc} not divisible by ${st.divide_by}`);
            lx = Math.trunc(lx / st.divide_by) || 0;
            lc = Math.trunc(lc / st.divide_by) || 0;
            rx = Math.trunc(rx / st.divide_by) || 0;
            rc = Math.trunc(rc / st.divide_by) || 0;
          } else {
            lx += st.delta_lx; lc += st.delta_lc; rx += st.delta_rx; rc += st.delta_rc;
          }
        }
        assert.strictEqual(lx, 1, "Balance steps did not isolate 1x");
        assert.strictEqual(lc, 0, "Balance steps did not clear left const");
        assert.strictEqual(rx, 0, "Balance steps did not clear right x");
        assert.strictEqual(rc, sol, "Balance steps did not yield exact solution");
        assert.strictEqual(new Set(p.choices).size, 4);
        assert(p.choices.includes(sol));
      } else if (gid === "graph_shooter") {
        const a = p.target_a;
        const b = p.target_b;
        assert(p.a_options.includes(a), `target_a ${a} missing from a_options`);
        if (p.func_type === "linear") {
          assert(p.b_options.includes(b), `target_b ${b} missing from b_options`);
        }
        assert(Array.isArray(p.targets) && p.targets.length >= 2, "Need at least 2 graph targets");
        for (const [tx, ty] of p.targets) {
          assert(tx >= -6 && tx <= 6 && ty >= -6 && ty <= 6, `Target out of bounds: (${tx},${ty})`);
          const expectedY = p.func_type === "quadratic" ? a * tx * tx : a * tx + b;
          assert(Math.abs(ty - expectedY) < 1e-6, `Point (${tx},${ty}) not on curve a=${a}, b=${b}, type=${p.func_type}`);
        }
      } else if (gid === "algebra_drop") {
        if (p.submode === "combine") {
          const sx = p.terms.filter(t => t.group === "x").reduce((acc, t) => acc + t.coef, 0);
          const sy = p.terms.filter(t => t.group === "y").reduce((acc, t) => acc + t.coef, 0);
          const sc = p.terms.filter(t => t.group === "const").reduce((acc, t) => acc + t.coef, 0);
          assert.strictEqual(sx, p.result_x);
          assert.strictEqual(sy, p.result_y);
          assert.strictEqual(sc, p.result_const);
          assert.strictEqual(new Set(p.choices).size, 4);
          assert(p.choices.includes(p.expected));
        } else {
          assert.strictEqual(p.submode, "factor");
          assert.strictEqual(p.root_p + p.root_q, p.sum_b);
          assert.strictEqual(p.root_p * p.root_q, p.prod_c);
          assert(p.number_pool.includes(p.root_p));
          assert(p.number_pool.includes(p.root_q));
          assert.strictEqual(new Set(p.choices).size, 4);
          assert(p.choices.includes(p.expected));
        }
      } else if (gid === "geometry_bridge" || gid === "boss_rpg") {
        assert.strictEqual(new Set(p.choices).size, 4, `${gid} Lv.${lv} duplicate choices: ${JSON.stringify(p.choices)}`);
        assert([0, 1, 2, 3].includes(p.answer_index), `${gid} invalid answer_index`);
        assert.strictEqual(p.choices[p.answer_index], p.expected, `${gid} answer_index mismatch`);
      }

      totalVerified += 1;
    }
  }
}

assert.strictEqual(totalVerified, 360, "Expected exactly 360 verified problems");

// 3. Verify 24-character gacha catalog & pull mechanics
const chars = engine.getCatalog();
assert.strictEqual(chars.length, 24, "Expected 24 gacha characters");
assert.strictEqual(new Set(chars.map(c => c.id)).size, 24, "Duplicate gacha character IDs");
const byRarity = { N: 0, R: 0, SR: 0, SSR: 0 };
for (const c of chars) byRarity[c.rarity] += 1;
assert.deepStrictEqual(byRarity, { N: 10, R: 8, SR: 4, SSR: 2 });

const owned = [];
let newCount = 0;
let dupCount = 0;
for (let i = 0; i < 60; i++) {
  const res = engine.pullGacha(owned, 1000 + i);
  assert(res.character && res.character.id);
  if (res.is_new) {
    assert.strictEqual(res.refund_coins, 0);
    owned.push(res.character.id);
    newCount += 1;
  } else {
    assert.strictEqual(res.refund_coins, engine.DUPLICATE_REFUND);
    dupCount += 1;
  }
}
assert(newCount >= 20, `Guaranteed-new bias should unlock most chars in 60 pulls, got ${newCount}`);
assert(dupCount >= 1, "Expected duplicates once pool fills");

console.log(JSON.stringify({ ok: true, totalVerified, gachaCount: chars.length, unlockedIn60Pulls: owned.length }));
"""
        proc = run_node_script(engine_js + "\n" + harness)
        self.assertEqual(proc.returncode, 0, f"Node math verification failed:\n{proc.stderr}\n{proc.stdout}")
        summary = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(summary["totalVerified"], 360)
        self.assertEqual(summary["gachaCount"], 24)

    def test_05_gas_bridge_virtual_api_and_cloud_sync_e2e(self):
        engine_js = extract_script_from_partial("ArcadeEngine.html")
        bridge_js = extract_script_from_partial("GasBridge.html")

        harness = r"""
const assert = require("assert");

// Mock localStorage & google.script.run BEFORE loading GasBridge
const storageMap = new Map();
globalThis.localStorage = {
  getItem: k => (storageMap.has(k) ? storageMap.get(k) : null),
  setItem: (k, v) => storageMap.set(k, String(v)),
  removeItem: k => storageMap.delete(k)
};

const gasCalls = [];
const mockCloudLeaderboard = [
  {
    id: "row_2",
    date: "2026-12-14 09:00:00",
    student_key: "stu_classmate",
    class_name: "1年B組",
    player_name: "はなこ",
    avatar_icon: "🐉",
    game_title: "プラス・マイナスエレベーター",
    game_id: "elevator",
    level: 2,
    score: 2100,
    rank: "S",
    max_combo: 10,
    accuracy: 100
  }
];

function makeRunner() {
  let onOk = () => {};
  let onErr = () => {};
  const api = {
    withSuccessHandler(fn) { onOk = fn; return api; },
    withFailureHandler(fn) { onErr = fn; return api; },
    gasLoadPlayer(studentKey) {
      gasCalls.push(["gasLoadPlayer", studentKey]);
      setTimeout(() => onOk({ ok: true, found: false, spreadsheetName: "1年数学クラス成績帳" }), 1);
    },
    gasSaveResult(studentKey, summary, payload, fullJson) {
      gasCalls.push(["gasSaveResult", studentKey, summary.class_name, payload.score]);
      setTimeout(() => onOk({ ok: true, savedAt: "2026-12-14 09:05:00", spreadsheetName: "1年数学クラス成績帳" }), 1);
    },
    gasSavePlayerState(studentKey, summary, fullJson) {
      gasCalls.push(["gasSavePlayerState", studentKey, summary.player_name]);
      setTimeout(() => onOk({ ok: true, savedAt: "2026-12-14 09:05:10", spreadsheetName: "1年数学クラス成績帳" }), 1);
    },
    gasResolveRevenge(studentKey, mid, fullJson) {
      gasCalls.push(["gasResolveRevenge", studentKey, mid]);
      setTimeout(() => onOk({ ok: true, updatedCount: 1, savedAt: "2026-12-14 09:05:20" }), 1);
    },
    gasGetClassLeaderboard() {
      gasCalls.push(["gasGetClassLeaderboard"]);
      setTimeout(() => onOk({
        ok: true,
        cloud_synced: true,
        spreadsheet_name: "1年数学クラス成績帳",
        updated_at: "2026-12-14 09:05:30",
        total_records: 1,
        overall: mockCloudLeaderboard,
        by_game: { elevator: mockCloudLeaderboard },
        entries: mockCloudLeaderboard
      }), 1);
    }
  };
  return api;
}

globalThis.google = { script: { run: { withSuccessHandler(fn) { return makeRunner().withSuccessHandler(fn); } } } };
"""
        runner_test = r"""
(async () => {
  const api = async (url, opts) => {
    const r = await globalThis.fetch(url, opts);
    return { status: r.status, data: await r.json() };
  };

  // 1. /api/health
  const h = await api("/api/health");
  assert.strictEqual(h.status, 200);
  assert.strictEqual(h.data.ok, true);
  assert.strictEqual(h.data.games_count, 6);
  assert.strictEqual(h.data.gacha_count, 24);
  assert.strictEqual(h.data.gas_mode, true);

  // 2. /api/games & /api/game/pack
  const g = await api("/api/games");
  assert.strictEqual(g.data.games.length, 6);
  const pk = await api("/api/game/pack?game_id=balance&level=2&count=5");
  assert.strictEqual(pk.status, 200);
  assert.strictEqual(pk.data.problems.length, 5);
  assert(pk.data.mini_lesson && pk.data.mini_lesson.title);

  // 3. /api/progress & /api/progress/settings (class_name + player_name)
  const p0 = await api("/api/progress");
  assert.strictEqual(p0.status, 200);
  const stg = await api("/api/progress/settings", {
    method: "POST",
    body: JSON.stringify({ class_name: "1年A組", player_name: "ゆうた", theme: "dark" })
  });
  assert.strictEqual(stg.data.settings.class_name, "1年A組");
  assert.strictEqual(stg.data.settings.player_name, "ゆうた");

  // 4. /api/progress/result (S rank + 1 mistake -> coins >= 100)
  const res = await api("/api/progress/result", {
    method: "POST",
    body: JSON.stringify({
      game_id: "elevator",
      level: 1,
      mode: "challenge",
      score: 1680,
      max_combo: 8,
      correct_count: 9,
      total_count: 10,
      mistakes: [{
        prompt: "$-4 - (-6)$",
        expected: "2",
        user_answer: "-10",
        hint: "マイナスをひくとプラス！",
        explanation: "$-4 + 6 = 2$",
        topic: "負の数をひく"
      }]
    })
  });
  assert.strictEqual(res.status, 200);
  assert.strictEqual(res.data.rank, "S");
  assert(res.data.coins_earned >= 100);
  assert.strictEqual(res.data.added_mistakes, 1);

  // 5. /api/gacha/catalog & /api/gacha/pull
  const cat = await api("/api/gacha/catalog");
  assert.strictEqual(cat.data.characters.length, 24);
  const pull = await api("/api/gacha/pull", { method: "POST", body: "{}" });
  assert.strictEqual(pull.status, 200);
  assert.strictEqual(pull.data.is_new, true);
  assert.strictEqual(pull.data.owned_count, 1);

  // 6. /api/progress/revenge/resolve
  const mid = res.data.progress.revenge_bank[0].id;
  const rev = await api("/api/progress/revenge/resolve", {
    method: "POST",
    body: JSON.stringify({ id: mid })
  });
  assert.strictEqual(rev.status, 200);
  assert.strictEqual(rev.data.coins_earned, 20);

  // 7. /api/leaderboard (Cloud GAS leaderboard!)
  const lb = await api("/api/leaderboard");
  assert.strictEqual(lb.status, 200);
  assert.strictEqual(lb.data.cloud_synced, true);
  assert.strictEqual(lb.data.overall[0].player_name, "はなこ");
  assert.strictEqual(lb.data.overall[0].class_name, "1年B組");

  // 8. /api/progress/reset
  const rst = await api("/api/progress/reset", { method: "POST", body: "{}" });
  assert.strictEqual(rst.status, 200);
  assert.strictEqual(rst.data.progress.coins, 0);

  await new Promise(r => setTimeout(r, 30));
  const calledNames = gasCalls.map(c => c[0]);
  for (const fn of ["gasLoadPlayer", "gasSavePlayerState", "gasSaveResult", "gasResolveRevenge", "gasGetClassLeaderboard"]) {
    assert(calledNames.includes(fn), `Expected GAS server call ${fn}, got ${JSON.stringify(calledNames)}`);
  }

  console.log(JSON.stringify({ ok: true, gasCallsCount: gasCalls.length, calledNames }));
})().catch(err => {
  console.error(err);
  process.exit(1);
});
"""
        proc = run_node_script(harness + "\n" + engine_js + "\n" + bridge_js + "\n" + runner_test)
        self.assertEqual(proc.returncode, 0, f"GasBridge E2E failed:\n{proc.stderr}\n{proc.stdout}")
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertTrue(out["ok"])

    def test_06_preview_local_live_http(self):
        server, port = preview_local.create_server(host="127.0.0.1", port=0, gas_dir=GAS_DIR)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{port}/"
            with urllib.request.urlopen(url, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                ctype = resp.headers.get("Content-Type", "")
                self.assertIn("text/html", ctype)
                body = resp.read().decode("utf-8")
                self.assertGreater(len(body), 250_000)
                for marker in [
                    "ArcadeEngine",
                    "GasBridge",
                    "MathGameElevator",
                    "MathGameBalance",
                    "MathGameGraphShooter",
                    "MathGameAlgebraDrop",
                    "MathGameGeometryBridge",
                    "MathGameBossRPG",
                    "gas-cloud-badge",
                ]:
                    self.assertIn(marker, body, f"Missing marker in preview HTTP response: {marker}")

            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/nonexistent", timeout=5)
            self.assertEqual(ctx.exception.code, 404)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
