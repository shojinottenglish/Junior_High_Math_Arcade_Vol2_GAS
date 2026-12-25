// =========================================================================
// 🔐 パスコード管理設定（ここだけでON/OFFや初期パスコードを変更できます）
//   ※ 複数発行・クラス別パスコード・有効期限・利用停止は、自動作成される
//     スプレッドシートの「パスコード管理」シートからいつでも編集できます！
//     （シートを書き換えるだけで再デプロイ不要・即座に反映されます）
// =========================================================================
var REQUIRE_PASSCODE = true;       // true: パスコード必須 / false: パスコードなしで誰でも利用可
var DEFAULT_PASSCODE = 'math2026'; // 初期パスコード（自由に変更OK）

/**
 * 中学数学ゲームアーケード Vol.2.5 — Google Apps Script サーバーサイド (Code.gs)
 * ============================================================================
 * ・厳選10大オリジナル数学ゲーム × Lv.0〜Lv.3 / 全22章単元マップ / 24体キャラガチャ / リベンジ道場
 * ・Googleスプレッドシート自動初期化＆4シート構成でクラス全員のリアルタイム集計
 *   1. クラスランキング  : 全員のハイスコアをChromebook間でリアルタイム共有（全10ゲーム対応）
 *   2. 生徒ステータス    : 生徒別のコイン・Lv・XP・連続日数・解放キャラ・相棒・進捗JSON
 *   3. プレイ履歴ログ    : 全プレイ記録の追記ログ
 *   4. リベンジ苦手集計  : クラス全体のつまずき単元・問題・克服状況を一目で把握
 * ・LockService.getScriptLock() による同時書き込み排他制御
 */

var JMA2_CONFIG = {
  SPREADSHEET_PROP_KEY: 'JMA2_SPREADSHEET_ID',
  SPREADSHEET_TITLE: '中学数学アーケード Vol.2.5 — クラス成績＆ランキング帳',
  SHEETS: {
    LEADERBOARD: 'クラスランキング',
    STUDENTS: '生徒ステータス',
    PLAY_LOG: 'プレイ履歴ログ',
    REVENGE: 'リベンジ苦手集計'
  },
  GAME_TITLES: {
    elevator: 'プラス・マイナスエレベーター',
    balance: 'バランス天秤マジック',
    graph_shooter: 'グラフ・レーザーシューター',
    algebra_drop: 'どうるいこう・ブロック合体＆因数分解',
    geometry_bridge: 'かくど＆ピタゴラス・ブリッジ',
    boss_rpg: 'ルート＆計算ダンジョン・ボスバトル',
    double_balance: 'ダブル天秤：連立方程式パズル',
    prob_treasure: 'トレジャー確率＆標本ラボ',
    data_detective: 'データ探偵：代表値＆箱ひげミステリー',
    solid_factory: '立体クラフト＆相似ファクトリー'
  },
  GAME_IDS: [
    'elevator',
    'balance',
    'graph_shooter',
    'algebra_drop',
    'geometry_bridge',
    'boss_rpg',
    'double_balance',
    'prob_treasure',
    'data_detective',
    'solid_factory'
  ]
};

// ============================================================================
// Web App Entrypoint & HTML Template Include
// ============================================================================

/**
 * Webアプリ GET ハンドラ
 */
function doGet(e) {
  var forceRefresh = Boolean(e && e.parameter && e.parameter.refresh === '1');
  var htmlStr = '';
  try {
    htmlStr = HtmlService.createTemplateFromFile('Index').evaluate().getContent();
  } catch (_noLocalIndex) {
    htmlStr = fetchBundledAppHtml_(forceRefresh);
  }
  return HtmlService.createHtmlOutput(htmlStr)
    .setTitle('中学数学アーケード Vol.2 — 全10大ゲーム・中学数学まるごと完全版')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1.0')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL);
}

var DIST_APP_HTML_URL = 'https://raw.githubusercontent.com/shojinottenglish/Junior_High_Math_Arcade_Vol2_GAS/main/dist/app.html';

/**
 * Code.gs だけの1ファイル貼り付け時に GitHub の結合済み dist/app.html を取得＆分割キャッシュする
 */
function fetchBundledAppHtml_(forceRefresh) {
  var cacheKeyPrefix = 'JMA2_ARCADE_HTML_V2_';
  var cache = CacheService.getScriptCache();
  if (!forceRefresh) {
    try {
      var metaRaw = cache.get(cacheKeyPrefix + 'META');
      if (metaRaw) {
        var meta = JSON.parse(metaRaw);
        var keys = [];
        for (var i = 0; i < meta.count; i++) keys.push(cacheKeyPrefix + i);
        var parts = cache.getAll(keys);
        var joined = '';
        var ok = true;
        for (var j = 0; j < meta.count; j++) {
          if (typeof parts[cacheKeyPrefix + j] !== 'string') { ok = false; break; }
          joined += parts[cacheKeyPrefix + j];
        }
        if (ok && joined.length > 1000) return joined;
      }
    } catch (_cacheReadErr) {}
  }

  var resp = UrlFetchApp.fetch(DIST_APP_HTML_URL, { muteHttpExceptions: true });
  if (resp.getResponseCode() !== 200) {
    throw new Error('アプリHTMLの取得に失敗しました (HTTP ' + resp.getResponseCode() + ')');
  }
  var html = resp.getContentText('UTF-8');

  try {
    var chunkSize = 24000;
    var count = Math.ceil(html.length / chunkSize);
    var toPut = {};
    toPut[cacheKeyPrefix + 'META'] = JSON.stringify({ count: count });
    for (var k = 0; k < count; k++) {
      toPut[cacheKeyPrefix + k] = html.slice(k * chunkSize, (k + 1) * chunkSize);
    }
    cache.putAll(toPut, 21600);
  } catch (_cacheWriteErr) {}

  return html;
}


/**
 * HTMLパーシャル展開ヘルパー (Index.html 内の <?!= include('...') ?> から呼ばれる)
 */
function include(filename) {
  return HtmlService.createHtmlOutputFromFile(filename).getContent();
}

// ============================================================================
// Spreadsheet Auto-Provisioning & Formatting
// ============================================================================

/**
 * バインド先スプレッドシートを取得。なければ自動作成して ScriptProperties に保存。
 * 4シート（クラスランキング / 生徒ステータス / プレイ履歴ログ / リベンジ苦手集計）を自動初期化。
 */
function getOrCreateSpreadsheet_() {
  var ss = null;

  // 1. コンテナバインド（スプレッドシートに紐づいている場合）
  try {
    ss = SpreadsheetApp.getActiveSpreadsheet();
  } catch (_err) {
    ss = null;
  }

  // 2. ScriptProperties に保存済みのスプレッドシートID
  var props = PropertiesService.getScriptProperties();
  if (!ss) {
    var savedId = props.getProperty(JMA2_CONFIG.SPREADSHEET_PROP_KEY);
    if (savedId) {
      try {
        ss = SpreadsheetApp.openById(savedId);
      } catch (_err2) {
        ss = null;
      }
    }
  }

  // 3. 新規自動作成
  if (!ss) {
    ss = SpreadsheetApp.create(JMA2_CONFIG.SPREADSHEET_TITLE);
    props.setProperty(JMA2_CONFIG.SPREADSHEET_PROP_KEY, ss.getId());
  }

  ensureSheets_(ss);
  ensurePasscodeSheet_(ss);
  return ss;
}

/**
 * 4つの管理シートを作成・ヘッダー書式設定する
 */
function ensureSheets_(ss) {
  var specs = [
    {
      name: JMA2_CONFIG.SHEETS.LEADERBOARD,
      bg: '#0284c7',
      headers: [
        '日時', '生徒ID', 'クラス', '名前', '相棒アイコン',
        'ゲーム名', '難易度', 'スコア', 'ランク', '最大コンボ',
        '正答率', 'ゲームID', 'モード', '相棒ID'
      ],
      widths: [155, 115, 95, 130, 85, 220, 75, 90, 65, 90, 80, 120, 90, 120]
    },
    {
      name: JMA2_CONFIG.SHEETS.STUDENTS,
      bg: '#059669',
      headers: [
        '生徒ID', 'クラス', '名前', 'コイン', 'Lv', 'XP',
        '連続日数', '解放キャラ数', '相棒', '累計プレイ回数',
        '最終更新日時', '進捗JSON(自動管理)'
      ],
      widths: [120, 95, 130, 85, 65, 85, 85, 100, 130, 110, 155, 160]
    },
    {
      name: JMA2_CONFIG.SHEETS.PLAY_LOG,
      bg: '#ea580c',
      headers: [
        '日時', '生徒ID', 'クラス', '名前', 'ゲーム名',
        '難易度', 'モード', 'スコア', 'ランク', '正解数',
        '出題数', '正答率', '最大コンボ', '獲得コイン', '獲得XP'
      ],
      widths: [155, 115, 95, 130, 220, 75, 90, 85, 65, 75, 75, 80, 85, 90, 80]
    },
    {
      name: JMA2_CONFIG.SHEETS.REVENGE,
      bg: '#dc2626',
      headers: [
        '日時', '生徒ID', '名前', 'ゲーム名', '単元トピック',
        '問題', '正解', '克服状況', 'クラス', '問題ID'
      ],
      widths: [155, 115, 125, 200, 160, 280, 130, 105, 95, 120]
    }
  ];

  for (var i = 0; i < specs.length; i++) {
    var sp = specs[i];
    var sheet = ss.getSheetByName(sp.name);
    if (!sheet) {
      sheet = ss.insertSheet(sp.name);
    }
    if (sheet.getLastRow() === 0) {
      sheet.appendRow(sp.headers);
      var headerRange = sheet.getRange(1, 1, 1, sp.headers.length);
      headerRange
        .setBackground(sp.bg)
        .setFontColor('#ffffff')
        .setFontWeight('bold')
        .setHorizontalAlignment('center')
        .setVerticalAlignment('middle');
      sheet.setFrozenRows(1);
      for (var c = 0; c < sp.widths.length; c++) {
        try {
          sheet.setColumnWidth(c + 1, sp.widths[c]);
        } catch (_wErr) {}
      }
    }
  }
}

// ============================================================================
// Internal Helpers
// ============================================================================

function formatJstNow_() {
  return Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyy-MM-dd HH:mm:ss');
}

function sanitizeKey_(studentKey) {
  var s = String(studentKey || '').trim();
  if (!s) return 'stu_guest';
  return s.slice(0, 64);
}

function safeJsonTruncate_(jsonStr) {
  var str = typeof jsonStr === 'string' ? jsonStr : JSON.stringify(jsonStr || {});
  if (str.length <= 45000) return str;
  // Shrink leaderboard/revenge_bank if unexpectedly huge to stay under Sheets 50,000-char cell limit
  try {
    var obj = JSON.parse(str);
    if (Array.isArray(obj.leaderboard)) obj.leaderboard = obj.leaderboard.slice(0, 50);
    if (Array.isArray(obj.revenge_bank)) obj.revenge_bank = obj.revenge_bank.slice(0, 80);
    str = JSON.stringify(obj);
  } catch (_e) {}
  return str.slice(0, 48000);
}

function getGameTitle_(gameId) {
  return JMA2_CONFIG.GAME_TITLES[gameId] || String(gameId || '不明');
}

function getGameIdFromTitle_(title) {
  var keys = JMA2_CONFIG.GAME_IDS;
  for (var i = 0; i < keys.length; i++) {
    if (JMA2_CONFIG.GAME_TITLES[keys[i]] === title) return keys[i];
  }
  return '';
}

function withScriptLock_(fn) {
  var lock = LockService.getScriptLock();
  lock.waitLock(12000);
  try {
    return fn();
  } finally {
    try {
      lock.releaseLock();
    } catch (_err) {}
  }
}

function upsertStudentRow_(sheet, studentKey, summary, fullProgressJson, nowStr) {
  var s = summary && typeof summary === 'object' ? summary : {};
  var className = String(s.class_name || s.className || '未設定').trim().slice(0, 24) || '未設定';
  var playerName = String(s.player_name || s.playerName || 'チャレンジャー').trim().slice(0, 24) || 'チャレンジャー';
  var coins = Number(s.coins || 0);
  var level = Number(s.level || 1);
  var xp = Number(s.xp || 0);
  var streak = Number(s.streak || 0);
  var unlockedCount = Number(s.unlocked_count || 0);
  var avatarLabel = String(s.avatar_label || s.avatar_icon || '🫧').trim().slice(0, 40);
  var gamesPlayed = Number(s.games_played || 0);
  var safeJson = safeJsonTruncate_(fullProgressJson);

  var rowValues = [
    studentKey,
    className,
    playerName,
    coins,
    level,
    xp,
    streak,
    unlockedCount,
    avatarLabel,
    gamesPlayed,
    nowStr,
    safeJson
  ];

  var lastRow = sheet.getLastRow();
  var targetRow = -1;
  if (lastRow >= 2) {
    var keys = sheet.getRange(2, 1, lastRow - 1, 1).getValues();
    for (var i = 0; i < keys.length; i++) {
      if (String(keys[i][0]).trim() === studentKey) {
        targetRow = i + 2;
        break;
      }
    }
  }

  if (targetRow > 0) {
    sheet.getRange(targetRow, 1, 1, rowValues.length).setValues([rowValues]);
  } else {
    sheet.appendRow(rowValues);
  }
}

// ============================================================================
// Public GAS Server Functions (Called via google.script.run)
// ============================================================================

/**
 * 生徒の保存済み進捗データをスプレッドシート（生徒ステータス）から読み込む
 */
function gasLoadPlayer(studentKey) {
  try {
    var key = sanitizeKey_(studentKey);
    var ss = getOrCreateSpreadsheet_();
    var sheet = ss.getSheetByName(JMA2_CONFIG.SHEETS.STUDENTS);
    var lastRow = sheet.getLastRow();

    if (lastRow >= 2) {
      var rows = sheet.getRange(2, 1, lastRow - 1, 12).getValues();
      for (var i = 0; i < rows.length; i++) {
        if (String(rows[i][0]).trim() === key) {
          var rawJson = String(rows[i][11] || '').trim();
          return {
            ok: true,
            found: true,
            studentKey: key,
            className: String(rows[i][1] || ''),
            playerName: String(rows[i][2] || ''),
            fullProgressJson: rawJson,
            spreadsheetName: ss.getName(),
            updatedAt: String(rows[i][10] || '')
          };
        }
      }
    }

    return {
      ok: true,
      found: false,
      studentKey: key,
      fullProgressJson: '',
      spreadsheetName: ss.getName()
    };
  } catch (err) {
    return { ok: false, error: String(err && err.message ? err.message : err) };
  }
}

/**
 * ゲーム結果を4シート（クラスランキング / 生徒ステータス / プレイ履歴ログ / リベンジ苦手集計）へ同時記録
 */
function gasSaveResult(studentKey, playerSummary, resultPayload, fullProgressJson) {
  try {
    return withScriptLock_(function () {
      var key = sanitizeKey_(studentKey);
      var ss = getOrCreateSpreadsheet_();
      var nowStr = formatJstNow_();
      var sum = playerSummary && typeof playerSummary === 'object' ? playerSummary : {};
      var res = resultPayload && typeof resultPayload === 'object' ? resultPayload : {};

      var className = String(sum.class_name || res.class_name || '未設定').trim().slice(0, 24) || '未設定';
      var playerName = String(sum.player_name || res.player_name || 'チャレンジャー').trim().slice(0, 24) || 'チャレンジャー';
      var avatarIcon = String(sum.avatar_icon || res.avatar_icon || '🫧').trim().slice(0, 8);
      var avatarId = String(sum.avatar_id || res.avatar || '').trim().slice(0, 40);
      var gameId = String(res.game_id || '').trim();
      var gameTitle = getGameTitle_(gameId);
      var levelNum = Number(res.level != null ? res.level : 1);
      var levelLabel = 'Lv.' + levelNum;
      var mode = String(res.mode || 'challenge');
      var score = Number(res.score || 0);
      var rank = String(res.rank || 'C');
      var maxCombo = Number(res.max_combo || 0);
      var correctCount = Number(res.correct_count || 0);
      var totalCount = Number(res.total_count || 0);
      var accuracyPct = totalCount > 0
        ? Math.round((correctCount / totalCount) * 1000) / 10
        : Number(res.accuracy || 0);
      var coinsEarned = Number(res.coins_earned || 0);
      var xpEarned = Number(res.xp_earned || 0);

      // 1. クラスランキングへ追記
      var lbSheet = ss.getSheetByName(JMA2_CONFIG.SHEETS.LEADERBOARD);
      lbSheet.appendRow([
        nowStr,
        key,
        className,
        playerName,
        avatarIcon,
        gameTitle,
        levelLabel,
        score,
        rank,
        maxCombo,
        accuracyPct + '%',
        gameId,
        mode,
        avatarId
      ]);

      // 2. 生徒ステータスをUPSERT
      var stuSheet = ss.getSheetByName(JMA2_CONFIG.SHEETS.STUDENTS);
      upsertStudentRow_(stuSheet, key, sum, fullProgressJson, nowStr);

      // 3. プレイ履歴ログへ追記
      var logSheet = ss.getSheetByName(JMA2_CONFIG.SHEETS.PLAY_LOG);
      logSheet.appendRow([
        nowStr,
        key,
        className,
        playerName,
        gameTitle,
        levelLabel,
        mode,
        score,
        rank,
        correctCount,
        totalCount,
        accuracyPct + '%',
        maxCombo,
        coinsEarned,
        xpEarned
      ]);

      // 4. リベンジ苦手集計へ間違い問題を追記
      var mistakes = Array.isArray(res.mistakes) ? res.mistakes : [];
      if (mistakes.length > 0) {
        var revSheet = ss.getSheetByName(JMA2_CONFIG.SHEETS.REVENGE);
        var revRows = [];
        for (var i = 0; i < mistakes.length; i++) {
          var m = mistakes[i];
          if (!m || !m.prompt) continue;
          revRows.push([
            nowStr,
            key,
            playerName,
            gameTitle,
            String(m.topic || ''),
            String(m.prompt || '').slice(0, 300),
            String(m.expected || '').slice(0, 120),
            '未克服',
            className,
            String(m.id || '')
          ]);
        }
        if (revRows.length > 0) {
          var startRow = revSheet.getLastRow() + 1;
          revSheet.getRange(startRow, 1, revRows.length, revRows[0].length).setValues(revRows);
        }
      }

      return {
        ok: true,
        savedAt: nowStr,
        spreadsheetName: ss.getName()
      };
    });
  } catch (err) {
    return { ok: false, error: String(err && err.message ? err.message : err) };
  }
}

/**
 * 生徒ステータス（設定・ガチャ・相棒変更・リセットなど）をスプレッドシートへ保存
 */
function gasSavePlayerState(studentKey, playerSummary, fullProgressJson) {
  try {
    return withScriptLock_(function () {
      var key = sanitizeKey_(studentKey);
      var ss = getOrCreateSpreadsheet_();
      var nowStr = formatJstNow_();
      var stuSheet = ss.getSheetByName(JMA2_CONFIG.SHEETS.STUDENTS);
      upsertStudentRow_(stuSheet, key, playerSummary, fullProgressJson, nowStr);
      return {
        ok: true,
        savedAt: nowStr,
        spreadsheetName: ss.getName()
      };
    });
  } catch (err) {
    return { ok: false, error: String(err && err.message ? err.message : err) };
  }
}

/**
 * クラス全員の共有ハイスコアランキングを「クラスランキング」シートからリアルタイム取得
 */
function gasGetClassLeaderboard() {
  try {
    var ss = getOrCreateSpreadsheet_();
    var sheet = ss.getSheetByName(JMA2_CONFIG.SHEETS.LEADERBOARD);
    var lastRow = sheet.getLastRow();
    var entries = [];

    if (lastRow >= 2) {
      var numCols = Math.min(14, sheet.getLastColumn());
      var rows = sheet.getRange(2, 1, lastRow - 1, numCols).getValues();
      for (var i = 0; i < rows.length; i++) {
        var r = rows[i];
        var scoreVal = Number(r[7] || 0);
        var gameTitle = String(r[5] || '');
        var gameId = (numCols >= 12 && r[11]) ? String(r[11]).trim() : getGameIdFromTitle_(gameTitle);
        var lvStr = String(r[6] || 'Lv.1').replace(/[^0-9]/g, '');
        var lvNum = lvStr !== '' ? Number(lvStr) : 1;
        var accRaw = String(r[10] || '0').replace('%', '').trim();
        var accNum = Number(accRaw) || 0;
        var dateVal = r[0] instanceof Date
          ? Utilities.formatDate(r[0], 'Asia/Tokyo', 'yyyy-MM-dd HH:mm:ss')
          : String(r[0] || '');

        entries.push({
          id: 'row_' + (i + 2),
          date: dateVal,
          student_key: String(r[1] || ''),
          class_name: String(r[2] || ''),
          player_name: String(r[3] || 'チャレンジャー'),
          avatar_icon: String(r[4] || '🎮'),
          game_title: gameTitle,
          game_id: gameId,
          level: lvNum,
          score: scoreVal,
          rank: String(r[8] || 'C'),
          max_combo: Number(r[9] || 0),
          accuracy: accNum,
          mode: (numCols >= 13 && r[12]) ? String(r[12]) : 'challenge',
          avatar: (numCols >= 14 && r[13]) ? String(r[13]) : ''
        });
      }
    }

    // スコア降順 → 正答率降順 → 日時降順でソート
    entries.sort(function (a, b) {
      if (b.score !== a.score) return b.score - a.score;
      if (b.accuracy !== a.accuracy) return b.accuracy - a.accuracy;
      return String(b.date).localeCompare(String(a.date));
    });

    var byGame = {};
    for (var g = 0; g < JMA2_CONFIG.GAME_IDS.length; g++) {
      byGame[JMA2_CONFIG.GAME_IDS[g]] = [];
    }
    for (var j = 0; j < entries.length; j++) {
      var ent = entries[j];
      if (ent.game_id && byGame[ent.game_id] && byGame[ent.game_id].length < 30) {
        byGame[ent.game_id].push(ent);
      }
    }

    var overall = entries.slice(0, 40);
    return {
      ok: true,
      cloud_synced: true,
      spreadsheet_name: ss.getName(),
      updated_at: formatJstNow_(),
      total_records: entries.length,
      overall: overall,
      by_game: byGame,
      entries: overall
    };
  } catch (err) {
    return { ok: false, error: String(err && err.message ? err.message : err) };
  }
}

/**
 * リベンジ道場で弱点を克服したときに「リベンジ苦手集計」を「克服済み ✅」に更新し、生徒ステータスも保存
 */
function gasResolveRevenge(studentKey, mistakeId, fullProgressJson) {
  try {
    return withScriptLock_(function () {
      var key = sanitizeKey_(studentKey);
      var mid = String(mistakeId || '').trim();
      var ss = getOrCreateSpreadsheet_();
      var nowStr = formatJstNow_();

      // 1. リベンジ苦手集計シートの該当行を「克服済み ✅」に更新
      var revSheet = ss.getSheetByName(JMA2_CONFIG.SHEETS.REVENGE);
      var lastRow = revSheet.getLastRow();
      var updatedCount = 0;
      if (lastRow >= 2 && mid) {
        var rows = revSheet.getRange(2, 1, lastRow - 1, 10).getValues();
        for (var i = 0; i < rows.length; i++) {
          var rowStudent = String(rows[i][1] || '').trim();
          var rowMistakeId = String(rows[i][9] || '').trim();
          if (rowStudent === key && rowMistakeId === mid) {
            revSheet.getRange(i + 2, 8).setValue('克服済み ✅ (' + nowStr.slice(5, 16) + ')');
            updatedCount++;
          }
        }
      }

      // 2. 生徒ステータス側の進捗JSONも最新化
      if (fullProgressJson) {
        var stuSheet = ss.getSheetByName(JMA2_CONFIG.SHEETS.STUDENTS);
        var summary = null;
        try {
          var parsed = typeof fullProgressJson === 'string' ? JSON.parse(fullProgressJson) : fullProgressJson;
          var stg = parsed.settings || {};
          var totals = parsed.totals || {};
          var streakObj = parsed.streak || {};
          summary = {
            class_name: stg.class_name || '未設定',
            player_name: stg.player_name || 'チャレンジャー',
            coins: parsed.coins || 0,
            level: parsed.level || 1,
            xp: parsed.xp || 0,
            streak: streakObj.current || 0,
            unlocked_count: Array.isArray(parsed.unlocked_chars) ? parsed.unlocked_chars.length : 0,
            avatar_label: parsed.active_avatar || '🫧',
            games_played: totals.games_played || 0
          };
        } catch (_e) {}
        if (summary) {
          upsertStudentRow_(stuSheet, key, summary, fullProgressJson, nowStr);
        }
      }

      return {
        ok: true,
        updatedCount: updatedCount,
        savedAt: nowStr
      };
    });
  } catch (err) {
    return { ok: false, error: String(err && err.message ? err.message : err) };
  }
}

/**
 * 先生用：スプレッドシートの4管理シートを今すぐ作成・初期化して確認する
 * （Apps Script 上部のプルダウンから setupSpreadsheet を選んで ▶ 実行できます）
 */
function setupSpreadsheet() {
  var ss = getOrCreateSpreadsheet_();
  Logger.log('✅ 初期化完了: ' + ss.getName() + ' / URL: ' + ss.getUrl());
  return { ok: true, name: ss.getName(), url: ss.getUrl(), id: ss.getId() };
}

/**
 * 任意：特定のスプレッドシートIDを手動で紐付けたい場合に使用
 */
function setSpreadsheet(spreadsheetId) {
  if (!spreadsheetId) {
    return setupSpreadsheet();
  }
  var ss = SpreadsheetApp.openById(String(spreadsheetId).trim());
  PropertiesService.getScriptProperties().setProperty(JMA2_CONFIG.SPREADSHEET_PROP_KEY, ss.getId());
  ensureSheets_(ss);
  Logger.log('✅ スプレッドシートを紐付けました: ' + ss.getName() + ' / URL: ' + ss.getUrl());
  return { ok: true, name: ss.getName(), url: ss.getUrl(), id: ss.getId() };
}

// =========================================================================
// 🔐 パスコード管理シート自動作成＆サーバー側検証エンジン
// =========================================================================

var SHEET_PASSCODE_MGMT = 'パスコード管理';

function ensurePasscodeSheet_(ss) {
  if (!ss) return null;
  var sheet = ss.getSheetByName(SHEET_PASSCODE_MGMT);
  if (!sheet) {
    sheet = ss.insertSheet(SHEET_PASSCODE_MGMT);
    var headers = ['パスコード', 'クラス・グループ', '状態（有効/停止）', '有効期限（YYYY-MM-DD）', 'メモ', '最終利用日時', '利用回数'];
    sheet.getRange(1, 1, 1, headers.length).setValues([headers]);
    sheet.getRange(1, 1, 1, headers.length)
      .setBackground('#0f766e')
      .setFontColor('#ffffff')
      .setFontWeight('bold')
      .setHorizontalAlignment('center');
    sheet.setFrozenRows(1);
    sheet.setColumnWidth(1, 150);
    sheet.setColumnWidth(2, 140);
    sheet.setColumnWidth(3, 130);
    sheet.setColumnWidth(4, 170);
    sheet.setColumnWidth(5, 280);
    sheet.setColumnWidth(6, 170);
    sheet.setColumnWidth(7, 90);
    var initCode = (typeof DEFAULT_PASSCODE === 'string' && DEFAULT_PASSCODE.trim()) ? DEFAULT_PASSCODE.trim() : 'math2026';
    sheet.appendRow([initCode, '共通', '有効', '', '初期パスコード（この行を書き換えたり行を追加して自由に管理できます）', '', 0]);
  }
  return sheet;
}

function normalizePasscode_(raw) {
  return String(raw == null ? '' : raw)
    .replace(/[Ａ-Ｚａ-ｚ０-９]/g, function (s) { return String.fromCharCode(s.charCodeAt(0) - 0xFEE0); })
    .replace(/[ー−－]/g, '-')
    .replace(/\s+/g, '')
    .trim()
    .toLowerCase();
}

function parsePasscodeExpiry_(val) {
  if (!val) return null;
  if (val instanceof Date && !isNaN(val.getTime())) {
    var d = new Date(val.getFullYear(), val.getMonth(), val.getDate(), 23, 59, 59, 999);
    return d.getTime();
  }
  var s = String(val).trim().replace(/\//g, '-');
  var m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/);
  if (!m) return null;
  var dt = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), 23, 59, 59, 999);
  return isNaN(dt.getTime()) ? null : dt.getTime();
}

function verifyPasscodeInternal_(ss, rawCode, bumpUsage) {
  if (!REQUIRE_PASSCODE) {
    return { ok: true, required: false, groupName: '', message: 'パスコード不要モードです。' };
  }
  var sheet = ensurePasscodeSheet_(ss);
  var normInput = normalizePasscode_(rawCode);
  if (!normInput) {
    return { ok: false, required: true, reason: 'EMPTY', message: '先生から伝えられたパスコードを入力してください。' };
  }
  var lastRow = sheet.getLastRow();
  if (lastRow < 2) {
    return { ok: false, required: true, reason: 'NO_CODES', message: '「パスコード管理」シートに有効なパスコードが登録されていません。' };
  }
  var values = sheet.getRange(2, 1, lastRow - 1, 7).getValues();
  var nowMs = new Date().getTime();
  for (var i = 0; i < values.length; i++) {
    var row = values[i];
    var rowCode = normalizePasscode_(row[0]);
    if (!rowCode || rowCode !== normInput) continue;

    var groupName = String(row[1] == null ? '' : row[1]).trim();
    var statusStr = String(row[2] == null ? '' : row[2]).trim().toLowerCase();
    var isStopped = (statusStr === '停止' || statusStr === '無効' || statusStr === 'off' || statusStr === 'false' || statusStr === '0');
    if (isStopped) {
      return { ok: false, required: true, reason: 'DISABLED', message: 'このパスコードは現在「停止」になっています。先生に新しいパスコードを確認してください。' };
    }
    var expMs = parsePasscodeExpiry_(row[3]);
    if (expMs !== null && nowMs > expMs) {
      return { ok: false, required: true, reason: 'EXPIRED', message: 'このパスコードの有効期限が切れています。先生に新しいパスコードを確認してください。' };
    }
    if (bumpUsage) {
      try {
        var nowStr = Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyy-MM-dd HH:mm:ss');
        var cnt = Number(row[6] || 0) + 1;
        sheet.getRange(i + 2, 6, 1, 2).setValues([[nowStr, cnt]]);
      } catch (_e) {}
    }
    return {
      ok: true,
      required: true,
      groupName: (groupName && groupName !== '共通') ? groupName : '',
      label: groupName || '認証済み',
      message: 'パスコード認証に成功しました！'
    };
  }
  return { ok: false, required: true, reason: 'MISMATCH', message: 'パスコードが違います。半角・全角や打ち間違いを確認してもう一度入力してください。' };
}

/**
 * クライアント起動時：パスコード必須設定を確認する
 */
function gasGetPasscodeConfig() {
  var ss = getOrCreateSpreadsheet_();
  ensurePasscodeSheet_(ss);
  return {
    ok: true,
    required: Boolean(REQUIRE_PASSCODE)
  };
}

/**
 * クライアント認証：入力されたパスコードを「パスコード管理」シートで検証する
 */
function gasVerifyPasscode(rawCode) {
  var lock = LockService.getScriptLock();
  var locked = false;
  try {
    locked = lock.tryLock(8000);
    var ss = getOrCreateSpreadsheet_();
    return verifyPasscodeInternal_(ss, rawCode, true);
  } catch (err) {
    return { ok: false, required: true, reason: 'ERROR', message: '認証処理でエラーが発生しました: ' + String(err) };
  } finally {
    if (locked) {
      try { lock.releaseLock(); } catch (_e) {}
    }
  }
}
