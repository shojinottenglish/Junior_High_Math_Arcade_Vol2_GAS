#!/usr/bin/env python3
"""
中学数学ゲームアーケード Vol.2.5 — GAS版 総合検証テストスイート (tests/test_gas.py)
=================================================================================
1. gas/appsscript.json マニフェスト検証 (V8 / Asia/Tokyo / ANYONE_ANONYMOUS)
2. gas/Code.gs の node --check 構文検証＆必須サーバー関数・4シート・全10ゲーム・LockService検証
3. gas/Index.html の <?!= include(...) ?> テンプレート展開＆全15本インライン <script> の node --check (0エラー)
4. Node.js による ArcadeEngine.html 全10ゲーム × Lv.0〜Lv.3 × 10問＝計400問の厳密数学検算
   （反比例 x*y==a / 作図＆合同・相似 / 連立2式代入 / 標本比率 / 日本の四分位数定義 / 立体・相似比 / 全22章マップ / 24体ガチャ）
5. Node.js による GasBridge.html 全11エンドポイント透過インターセプト＆google.script.run 同期E2E検証 (v2.5.0 / 10ゲーム / 22章)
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

ALL_GAME_IDS = [
    "elevator",
    "balance",
    "graph_shooter",
    "algebra_drop",
    "geometry_bridge",
    "boss_rpg",
    "double_balance",
    "prob_treasure",
    "data_detective",
    "solid_factory",
]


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
            timeout=30,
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

        # 3. Required 4 sheets, LockService, iframe ALLOWALL, viewport, and all 10 game IDs
        for token in [
            "クラスランキング",
            "生徒ステータス",
            "プレイ履歴ログ",
            "リベンジ苦手集計",
            "LockService.getScriptLock()",
            "ALLOWALL",
            "viewport",
            "ダブル天秤：連立方程式パズル",
            "トレジャー確率＆標本ラボ",
            "データ探偵：代表値＆箱ひげミステリー",
            "立体クラフト＆相似ファクトリー",
        ] + ALL_GAME_IDS:
            self.assertIn(token, code, f"Missing required token in Code.gs: {token}")

    def test_03_template_expansion_and_all_inline_scripts_node_check(self):
        html = preview_local.render_gas_index(GAS_DIR)
        self.assertGreater(len(html), 450_000, "Expanded HTML unexpectedly small for 10-game edition")

        # Zero unresolved GAS template tags
        self.assertNotIn("<?!=", html)
        self.assertNotIn("include(", html)

        # Python-only buttons/license references removed
        self.assertNotIn('id="btn-download-zip"', html)
        self.assertNotIn('id="btn-license-status"', html)
        self.assertNotIn("JMA2License", html)

        # GAS cloud badge & refresh button & 22-chapter curriculum map present
        self.assertIn('id="gas-cloud-badge"', html)
        self.assertIn("クラススプレッドシート連携", html)
        self.assertIn("スプレッドシートから最新ランキングを取得", html)
        self.assertIn("全10大ゲーム・中学数学まるごと完全版", html)

        # Extract all inline <script> blocks and verify each with node --check
        scripts = SCRIPT_RE.findall(html)
        self.assertEqual(
            len(scripts),
            15,
            f"Expected 15 inline <script> blocks (ArcadeEngine, GasBridge, MathRender, SoundFX, 10 Games, App), got {len(scripts)}",
        )
        for idx, script_body in enumerate(scripts, start=1):
            self.assertGreater(len(script_body.strip()), 200, f"Script block #{idx} unexpectedly short")
            run_node_check(script_body, f"expanded Index.html inline <script> #{idx}")

    def test_04_arcade_engine_400_problems_curriculum_22_and_24_gacha(self):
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
  "boss_rpg",
  "double_balance",
  "prob_treasure",
  "data_detective",
  "solid_factory"
];

// Independent exact Fraction & Japanese New Curriculum quartile verifier
function indGcd(a, b) {
  a = Math.abs(Math.trunc(a));
  b = Math.abs(Math.trunc(b));
  while (b !== 0) { const t = a % b; a = b; b = t; }
  return a || 1;
}
function indFrac(n, d = 1) {
  if (d < 0) { n = -n; d = -d; }
  const g = indGcd(n, d);
  return { n: (n / g) || 0, d: d / g };
}
function indFracFromVal(v) {
  if (typeof v === "object" && v !== null && "n" in v) return v;
  if (Number.isInteger(v)) return indFrac(v, 1);
  const s = String(v);
  const dot = s.indexOf(".");
  const scale = Math.pow(10, s.length - dot - 1);
  return indFrac(Math.round(v * scale), scale);
}
function indFracEq(a, b) { return a.n === b.n && a.d === b.d; }
function indFracSub(a, b) { return indFrac(a.n * b.d - b.n * a.d, a.d * b.d); }
function indFracAdd(a, b) { return indFrac(a.n * b.d + b.n * a.d, a.d * b.d); }
function indFracHalf(a) { return indFrac(a.n, a.d * 2); }
function indFmtFrac(f) {
  if (f.d === 1) return "$" + f.n + "$";
  if (f.n < 0) return "$-\\frac{" + Math.abs(f.n) + "}{" + f.d + "}$";
  return "$\\frac{" + f.n + "}{" + f.d + "}$";
}
function indFmtNum(f) {
  if (f.d === 1) return String(f.n);
  if (f.d === 2) {
    const sign = f.n < 0 ? "-" : "";
    return sign + Math.floor(Math.abs(f.n) / 2) + ".5";
  }
  return (f.n / f.d).toFixed(4).replace(/0+$/, "").replace(/\.$/, "");
}
function independentJpQuartiles(values) {
  const xs = values.slice().sort((a, b) => a - b).map(v => indFracFromVal(v));
  const med = (arr) => {
    const m = arr.length;
    const mid = Math.floor(m / 2);
    return (m % 2 === 1) ? arr[mid] : indFracHalf(indFracAdd(arr[mid - 1], arr[mid]));
  };
  const n = xs.length;
  const q2 = med(xs);
  const half = Math.floor(n / 2);
  const lower = xs.slice(0, half);
  const upper = (n % 2 === 0) ? xs.slice(half) : xs.slice(half + 1);
  return { min: xs[0], q1: med(lower), q2, q3: med(upper), max: xs[n - 1] };
}

// 1. Games catalog (10 games) & 40 mini-lessons (10 games x 4 levels)
const catalog = engine.getGamesCatalog();
assert.deepStrictEqual(catalog.map(g => g.id), ALL_GAME_IDS);
assert.strictEqual(catalog.length, 10);
for (const g of catalog) {
  assert(g.title, "Missing game title");
  assert(g.global_name, "Missing global_name");
  for (const lv of [0, 1, 2, 3]) {
    const ml = engine.getMiniLesson(g.id, lv);
    assert(ml && ml.title && Array.isArray(ml.rules) && ml.rules.length >= 3, `Missing mini_lesson ${g.id} Lv.${lv}`);
  }
}

// 2. Full 22-chapter curriculum_map (Grade 1: 7, Grade 2: 7, Grade 3: 8; all 10 games covered)
const cmap = engine.getCurriculumGameMap();
assert.strictEqual(cmap.length, 3, "Expected 3 grade blocks in curriculum_map");
const expectedGradeCounts = { 1: 7, 2: 7, 3: 8 };
let totalChapters = 0;
const usedGames = new Set();
for (const block of cmap) {
  assert(block.grade in expectedGradeCounts, `Unexpected grade ${block.grade}`);
  assert.strictEqual(block.chapters.length, expectedGradeCounts[block.grade], `Grade ${block.grade} count mismatch`);
  block.chapters.forEach((ch, idx) => {
    assert.strictEqual(ch.chapter_num, idx + 1);
    assert(ch.title && ch.tag);
    assert(ALL_GAME_IDS.includes(ch.game_id), `Unknown game_id in curriculum_map: ${ch.game_id}`);
    assert([0, 1, 2, 3].includes(ch.level));
    usedGames.add(ch.game_id);
    totalChapters += 1;
  });
}
assert.strictEqual(totalChapters, 22, `Expected 22 chapters, got ${totalChapters}`);
assert.strictEqual(usedGames.size, 10, "All 10 games must be covered in 22-chapter map");

// 3. Dedicated stage checks: inverse proportion & geometry construction/congruence_similarity
const g1Pack = engine.generateGamePack("graph_shooter", 1, 30, 42);
const g1Types = new Set(g1Pack.map(p => p.func_type));
assert(g1Types.has("inverse"), "graph_shooter Lv.1 must include inverse proportion");
assert(g1Types.has("proportion"), "graph_shooter Lv.1 must include proportion");
for (const p of g1Pack) {
  if (p.func_type === "inverse") {
    assert([-6, -4, -3, -2, 2, 3, 4, 6].includes(p.target_a));
    assert.strictEqual(p.target_b, 0);
    assert.deepStrictEqual(p.b_options, [0]);
    for (const [tx, ty] of p.targets) {
      assert.notStrictEqual(tx, 0);
      assert.strictEqual(tx * ty, p.target_a);
    }
  }
}

const geo1 = engine.generateGamePack("geometry_bridge", 1, 30, 42);
const geo2 = engine.generateGamePack("geometry_bridge", 2, 30, 42);
const geo3 = engine.generateGamePack("geometry_bridge", 3, 30, 42);
assert(geo1.some(p => p.diagram_type === "construction"), "geometry_bridge Lv.1 must include construction");
assert(geo2.some(p => p.diagram_type === "construction"), "geometry_bridge Lv.2 must include construction");
assert(geo2.some(p => p.diagram_type === "congruence_similarity"), "geometry_bridge Lv.2 must include congruence_similarity");
assert(geo3.some(p => p.diagram_type === "congruence_similarity"), "geometry_bridge Lv.3 must include congruence_similarity");

// 4. Generate 10 games x 4 levels x 10 problems = 400 problems & mathematically verify every single one!
let totalVerified = 0;
for (const gid of ALL_GAME_IDS) {
  for (const lv of [0, 1, 2, 3]) {
    const probs = engine.generateGamePack(gid, lv, 10, 2026 + lv * 31 + ALL_GAME_IDS.indexOf(gid) * 97);
    assert.strictEqual(probs.length, 10, `Expected 10 problems for ${gid} Lv.${lv}`);

    for (const p of probs) {
      assert(p.prompt && p.prompt.length > 0, `${gid} missing prompt`);
      assert(p.hint && p.hint.length > 0, `${gid} missing hint`);
      assert(p.explanation && p.explanation.length > 0, `${gid} missing explanation`);
      assert(p.expected !== undefined && p.expected !== null && String(p.expected).length > 0, `${gid} missing expected`);

      if (gid === "elevator") {
        const tf = p.target_floor;
        assert(Number.isInteger(tf) && tf >= -12 && tf <= 12);
        assert.strictEqual(new Set(p.choices).size, 4);
        assert(p.choices.includes(tf));
        assert.strictEqual(p.expected, String(tf));

      } else if (gid === "balance") {
        const sol = p.solution;
        assert.strictEqual(p.left_x * sol + p.left_c, p.right_x * sol + p.right_c);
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
        assert.strictEqual(lx, 1);
        assert.strictEqual(lc, 0);
        assert.strictEqual(rx, 0);
        assert.strictEqual(rc, sol);
        assert.strictEqual(new Set(p.choices).size, 4);
        assert(p.choices.includes(sol));

      } else if (gid === "graph_shooter") {
        const a = p.target_a;
        const b = p.target_b;
        assert(p.a_options.includes(a));
        if (p.func_type === "linear") assert(p.b_options.includes(b));
        if (p.func_type === "inverse") {
          assert.strictEqual(b, 0);
          assert.deepStrictEqual(p.b_options, [0]);
        }
        assert(Array.isArray(p.targets) && p.targets.length >= 2);
        for (const [tx, ty] of p.targets) {
          assert(tx >= -6 && tx <= 6 && ty >= -6 && ty <= 6);
          if (p.func_type === "inverse") {
            assert.notStrictEqual(tx, 0);
            assert.strictEqual(tx * ty, a);
          } else if (p.func_type === "quadratic") {
            assert(Math.abs(ty - a * tx * tx) < 1e-6);
          } else {
            assert(Math.abs(ty - (a * tx + b)) < 1e-6);
          }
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
        assert.strictEqual(new Set(p.choices).size, 4);
        assert([0, 1, 2, 3].includes(p.answer_index));
        assert.strictEqual(p.choices[p.answer_index], p.expected);

      } else if (gid === "double_balance") {
        const { eq1, eq2, sol_x: sx, sol_y: sy, elim_step: es } = p;
        assert.strictEqual(eq1.a * sx + eq1.b * sy, eq1.c, `eq1 mismatch: ${JSON.stringify(p)}`);
        assert.strictEqual(eq2.a * sx + eq2.b * sy, eq2.c, `eq2 mismatch: ${JSON.stringify(p)}`);
        assert.notStrictEqual(eq1.a * eq2.b - eq2.a * eq1.b, 0, "Singular system");
        assert(["x", "y"].includes(es.result_var));
        assert.notStrictEqual(es.result_coef, 0);
        assert.strictEqual(es.result_coef * es.result_val, es.result_rhs);
        assert.strictEqual(es.result_val, es.result_var === "x" ? sx : sy);
        assert.strictEqual(new Set(p.choices).size, 4);
        assert([0, 1, 2, 3].includes(p.answer_index));
        assert.strictEqual(p.choices[p.answer_index], p.expected);

      } else if (gid === "prob_treasure") {
        assert.strictEqual(new Set(p.choices).size, 4);
        assert([0, 1, 2, 3].includes(p.answer_index));
        assert.strictEqual(p.choices[p.answer_index], p.expected);
        const vp = p.visual_params;
        if (p.submode === "dice") {
          assert([1, 2].includes(vp.num_dice));
          assert.strictEqual(vp.total, vp.num_dice === 1 ? 6 : 36);
          assert.strictEqual(vp.highlight_cells.length, vp.favorable);
          assert.strictEqual(p.expected, indFmtFrac(indFrac(vp.favorable, vp.total)));
        } else if (p.submode === "marble") {
          const totB = vp.red + vp.blue + vp.yellow;
          const cCnt = vp[vp.target_color];
          const fr = vp.draw_count === 1
            ? indFrac(cCnt, totB)
            : indFrac((cCnt * (cCnt - 1)) / 2, (totB * (totB - 1)) / 2);
          assert.strictEqual(p.expected, indFmtFrac(fr));
        } else if (p.submode === "coin") {
          assert([2, 3].includes(vp.flips));
          assert.strictEqual(vp.total, Math.pow(2, vp.flips));
          assert.strictEqual(p.expected, indFmtFrac(indFrac(vp.favorable, vp.total)));
        } else if (p.submode === "sampling") {
          assert(vp.tagged_in_caught > 0);
          assert.strictEqual((vp.tagged_total * vp.caught) % vp.tagged_in_caught, 0);
          assert.strictEqual((vp.tagged_total * vp.caught) / vp.tagged_in_caught, vp.estimated_pop);
          assert(p.expected.includes("$" + vp.estimated_pop + "$"));
        } else {
          assert.fail("Unknown prob_treasure submode: " + p.submode);
        }

      } else if (gid === "data_detective") {
        assert.strictEqual(new Set(p.choices).size, 4);
        assert([0, 1, 2, 3].includes(p.answer_index));
        assert.strictEqual(p.choices[p.answer_index], p.expected);
        assert(p.case_title && p.case_title.length > 0);
        const vp = p.visual_params;
        if (p.submode === "averages") {
          const xs = vp.values.slice().sort((a, b) => a - b);
          let ans;
          if (vp.ask === "mean") {
            const sum = xs.reduce((a, b) => a + b, 0);
            assert.strictEqual(sum % xs.length, 0);
            ans = sum / xs.length;
          } else if (vp.ask === "median") {
            ans = xs[Math.floor(xs.length / 2)];
          } else if (vp.ask === "range") {
            ans = xs[xs.length - 1] - xs[0];
          } else if (vp.ask === "mode") {
            const freq = new Map();
            for (const v of xs) freq.set(v, (freq.get(v) || 0) + 1);
            const sortedFreq = Array.from(freq.entries()).sort((a, b) => b[1] - a[1]);
            assert(sortedFreq[0][1] > sortedFreq[1][1]);
            ans = sortedFreq[0][0];
          } else {
            assert.fail("Unknown averages ask: " + vp.ask);
          }
          assert.strictEqual(p.expected, "$" + ans + "$" + vp.unit);
        } else if (p.submode === "histogram") {
          const sumCnt = vp.bins.reduce((acc, b) => acc + b.count, 0);
          assert.strictEqual(sumCnt, vp.total);
          const tbin = vp.bins[vp.ask_bin_idx];
          if (vp.ask === "freq") {
            assert.strictEqual(p.expected, "$" + tbin.count + "$人");
          } else if (vp.ask === "rel_freq") {
            assert.strictEqual(p.expected, "$" + (tbin.count / vp.total).toFixed(2) + "$");
          } else if (vp.ask === "mode_class") {
            const maxC = Math.max(...vp.bins.map(b => b.count));
            assert.strictEqual(tbin.count, maxC);
            assert.strictEqual(p.expected, tbin.label);
          } else {
            assert.fail("Unknown histogram ask: " + vp.ask);
          }
        } else if (p.submode === "boxplot") {
          const q = independentJpQuartiles(vp.values);
          assert(indFracEq(indFracFromVal(vp.min_v), q.min), "min_v mismatch");
          assert(indFracEq(indFracFromVal(vp.q1), q.q1), "Q1 mismatch (JP definition)");
          assert(indFracEq(indFracFromVal(vp.q2), q.q2), "Q2 mismatch");
          assert(indFracEq(indFracFromVal(vp.q3), q.q3), "Q3 mismatch (JP definition)");
          assert(indFracEq(indFracFromVal(vp.max_v), q.max), "max_v mismatch");
          const askMap = {
            q1: q.q1,
            q2: q.q2,
            q3: q.q3,
            iqr: indFracSub(q.q3, q.q1),
            range: indFracSub(q.max, q.min),
            max: q.max
          };
          assert.strictEqual(p.expected, "$" + indFmtNum(askMap[vp.ask]) + "$" + vp.unit);
        } else {
          assert.fail("Unknown data_detective submode: " + p.submode);
        }

      } else if (gid === "solid_factory") {
        assert.strictEqual(new Set(p.choices).size, 4);
        assert([0, 1, 2, 3].includes(p.answer_index));
        assert.strictEqual(p.choices[p.answer_index], p.expected);
        const vp = p.visual_params;
        if (p.submode === "prism") {
          const { base_w: w, base_d: d, height: h } = vp;
          if (vp.ask === "volume") assert.strictEqual(p.expected, "$" + (w * d * h) + "\\text{ cm}^3$");
          else assert.strictEqual(p.expected, "$" + (2 * (w * d + d * h + h * w)) + "\\text{ cm}^2$");
        } else if (p.submode === "cylinder") {
          const { radius: r, height: h } = vp;
          if (vp.ask === "volume") assert.strictEqual(p.expected, "$" + (r * r * h) + "\\pi\\text{ cm}^3$");
          else assert.strictEqual(p.expected, "$" + (2 * r * r + 2 * r * h) + "\\pi\\text{ cm}^2$");
        } else if (p.submode === "pyramid") {
          const { base_side: s, height: h } = vp;
          assert.strictEqual((s * s * h) % 3, 0);
          assert.strictEqual(p.expected, "$" + ((s * s * h) / 3) + "\\text{ cm}^3$");
        } else if (p.submode === "cone") {
          const { radius: r, height: h, slant: sl } = vp;
          assert.strictEqual(r * r + h * h, sl * sl);
          assert.strictEqual((r * r * h) % 3, 0);
          if (vp.ask === "volume") assert.strictEqual(p.expected, "$" + ((r * r * h) / 3) + "\\pi\\text{ cm}^3$");
          else if (vp.ask === "lateral") assert.strictEqual(p.expected, "$" + (r * sl) + "\\pi\\text{ cm}^2$");
          else assert.strictEqual(p.expected, "$" + (r * r + r * sl) + "\\pi\\text{ cm}^2$");
        } else if (p.submode === "sphere") {
          const r = vp.radius;
          if (vp.ask === "surface") assert.strictEqual(p.expected, "$" + (4 * r * r) + "\\pi\\text{ cm}^2$");
          else {
            assert.strictEqual(r % 3, 0);
            assert.strictEqual(p.expected, "$" + ((4 * r * r * r) / 3) + "\\pi\\text{ cm}^3$");
          }
        } else if (p.submode === "sim_ratio") {
          const { m, n, small_val: sv } = vp;
          if (vp.ask === "area_ratio") assert.strictEqual(p.expected, "$" + (m * m) + " : " + (n * n) + "$");
          else if (vp.ask === "vol_ratio") assert.strictEqual(p.expected, "$" + (m ** 3) + " : " + (n ** 3) + "$");
          else if (vp.ask === "area_val") {
            assert.strictEqual((sv * n * n) % (m * m), 0);
            assert.strictEqual(p.expected, "$" + ((sv * n * n) / (m * m)) + "\\text{ cm}^2$");
          } else {
            assert.strictEqual((sv * (n ** 3)) % (m ** 3), 0);
            assert.strictEqual(p.expected, "$" + ((sv * (n ** 3)) / (m ** 3)) + "\\text{ cm}^3$");
          }
        } else {
          assert.fail("Unknown solid_factory submode: " + p.submode);
        }
      }

      totalVerified += 1;
    }
  }
}

assert.strictEqual(totalVerified, 400, "Expected exactly 400 verified problems");

// 5. Verify 24-character gacha catalog & pull mechanics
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

console.log(JSON.stringify({ ok: true, totalVerified, totalChapters, gachaCount: chars.length, unlockedIn60Pulls: owned.length }));
"""
        proc = run_node_script(engine_js + "\n" + harness)
        self.assertEqual(proc.returncode, 0, f"Node math verification failed:\n{proc.stderr}\n{proc.stdout}")
        summary = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(summary["totalVerified"], 400)
        self.assertEqual(summary["totalChapters"], 22)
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
    date: "2026-12-21 09:00:00",
    student_key: "stu_classmate",
    class_name: "1年B組",
    player_name: "はなこ",
    avatar_icon: "🐉",
    game_title: "ダブル天秤：連立方程式パズル",
    game_id: "double_balance",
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
      setTimeout(() => onOk({ ok: true, found: false, spreadsheetName: "中学数学Vol2.5クラス成績帳" }), 1);
    },
    gasSaveResult(studentKey, summary, payload, fullJson) {
      gasCalls.push(["gasSaveResult", studentKey, summary.class_name, payload.game_id, payload.score]);
      setTimeout(() => onOk({ ok: true, savedAt: "2026-12-21 09:05:00", spreadsheetName: "中学数学Vol2.5クラス成績帳" }), 1);
    },
    gasSavePlayerState(studentKey, summary, fullJson) {
      gasCalls.push(["gasSavePlayerState", studentKey, summary.player_name]);
      setTimeout(() => onOk({ ok: true, savedAt: "2026-12-21 09:05:10", spreadsheetName: "中学数学Vol2.5クラス成績帳" }), 1);
    },
    gasResolveRevenge(studentKey, mid, fullJson) {
      gasCalls.push(["gasResolveRevenge", studentKey, mid]);
      setTimeout(() => onOk({ ok: true, updatedCount: 1, savedAt: "2026-12-21 09:05:20" }), 1);
    },
    gasGetClassLeaderboard() {
      gasCalls.push(["gasGetClassLeaderboard"]);
      setTimeout(() => onOk({
        ok: true,
        cloud_synced: true,
        spreadsheet_name: "中学数学Vol2.5クラス成績帳",
        updated_at: "2026-12-21 09:05:30",
        total_records: 1,
        overall: mockCloudLeaderboard,
        by_game: { double_balance: mockCloudLeaderboard },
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

  // 1. /api/health (v2.5.0, 10 games, 24 gacha)
  const h = await api("/api/health");
  assert.strictEqual(h.status, 200);
  assert.strictEqual(h.data.ok, true);
  assert.strictEqual(h.data.version, "2.5.0");
  assert.strictEqual(h.data.games_count, 10);
  assert.strictEqual(h.data.gacha_count, 24);
  assert.strictEqual(h.data.gas_mode, true);

  // 2. /api/games (10 games + 22-chapter curriculum_map) & /api/game/pack for all 10 games
  const g = await api("/api/games");
  assert.strictEqual(g.data.games.length, 10);
  assert(Array.isArray(g.data.curriculum_map), "Missing curriculum_map in /api/games");
  const totalCh = g.data.curriculum_map.reduce((acc, b) => acc + b.chapters.length, 0);
  assert.strictEqual(totalCh, 22);

  for (const gid of globalThis.ArcadeEngine.GAME_IDS) {
    const pk = await api(`/api/game/pack?game_id=${gid}&level=2&count=5`);
    assert.strictEqual(pk.status, 200, `Pack failed for ${gid}`);
    assert.strictEqual(pk.data.problems.length, 5);
    assert(pk.data.mini_lesson && pk.data.mini_lesson.title);
  }

  // 3. /api/progress & /api/progress/settings (class_name + player_name)
  const p0 = await api("/api/progress");
  assert.strictEqual(p0.status, 200);
  const stg = await api("/api/progress/settings", {
    method: "POST",
    body: JSON.stringify({ class_name: "2年A組", player_name: "ゆうた", theme: "dark" })
  });
  assert.strictEqual(stg.data.settings.class_name, "2年A組");
  assert.strictEqual(stg.data.settings.player_name, "ゆうた");

  // 4. /api/progress/result (classic + new 4 games)
  const res = await api("/api/progress/result", {
    method: "POST",
    body: JSON.stringify({
      game_id: "double_balance",
      level: 2,
      mode: "challenge",
      score: 1680,
      max_combo: 8,
      correct_count: 9,
      total_count: 10,
      mistakes: [{
        prompt: "連立方程式 $x+y=5, x-y=1$",
        expected: "x = 3, y = 2",
        user_answer: "x = 2, y = 3",
        hint: "式①＋式②で y を消そう！",
        explanation: "2x=6 より x=3, y=2",
        topic: "連立方程式"
      }]
    })
  });
  assert.strictEqual(res.status, 200);
  assert.strictEqual(res.data.rank, "S");
  assert(res.data.coins_earned >= 100);
  assert.strictEqual(res.data.added_mistakes, 1);

  for (const newGid of ["prob_treasure", "data_detective", "solid_factory"]) {
    const r2 = await api("/api/progress/result", {
      method: "POST",
      body: JSON.stringify({
        game_id: newGid,
        level: 2,
        mode: "challenge",
        score: 1200,
        max_combo: 5,
        correct_count: 8,
        total_count: 10,
        mistakes: []
      })
    });
    assert.strictEqual(r2.status, 200, `Result failed for ${newGid}`);
  }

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
  assert.strictEqual(lb.data.overall[0].game_id, "double_balance");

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
                self.assertGreater(len(body), 450_000)
                for marker in [
                    "ArcadeEngine",
                    "GasBridge",
                    "MathGameElevator",
                    "MathGameBalance",
                    "MathGameGraphShooter",
                    "MathGameAlgebraDrop",
                    "MathGameGeometryBridge",
                    "MathGameBossRPG",
                    "MathGameDoubleBalance",
                    "MathGameProbTreasure",
                    "MathGameDataDetective",
                    "MathGameSolidFactory",
                    "gas-cloud-badge",
                    "curriculum-panel",
                    "スプレッドシートから最新ランキングを取得",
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
