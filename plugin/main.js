/**
 * 腾讯混元翻译 —— Bob 文本翻译插件
 *
 * 上游是「腾讯 Hy 翻译」Chrome 扩展背后的混元翻译服务，匿名登录、无 API Key。
 * 契约来自 magpie-hy-translate (github.com/cdredfox/magpie-hy-translate) 的
 * 实现，但语言码表、字数上限、场景输出三处与该源码不一致，均按 2026-11-29
 * 实测结果修正（详见仓库 README 的「移植差异」）：
 *
 *   POST /api/login/anon        { deviceId }            -> { userId, token, maxAge }
 *   POST /api/v1/translate      X-Source/X-ID/X-Token
 *     body: { source_text (<=5000 字符), source_language, target_language,
 *             scene, style?, stream:false }
 *     200  : { translated_text, detected_language:{code,...}, is_sensitive }
 *     400  : { code:12000, message }   语言/风格/长度/空文本
 *     401  : token 失效，重新匿名登录后重试一次
 */

var BASE = "https://translate.hunyuan.tencent.com";
var LOGIN_PATH = "/api/login/anon";
var TRANSLATE_PATH = "/api/v1/translate";

/** 必带的客户端标识，缺失会 401「X-Source is empty」。 */
var X_SOURCE = "pc_plugin";
var UA =
  "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 " +
  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

/** 登录态落沙盒，卸载插件时随之清空。 */
var AUTH_FILE = "$sandbox/hy-translate-auth.json";

/** 实测上限：source_text 超过 5000 字符一律 400。 */
var MAX_CHARS = 5000;

/** 实测接受的 scene 取值。 */
var SCENE_VALUES = {
  web_auto: 1,
  web_selection: 1,
  web_selection_word: 1,
  web_sidebar: 1
};

/** 实测接受的 style 白名单，default 不随请求发送。 */
var STYLE_VALUES = {
  default: 1,
  academic_paper: 1,
  daily_spoken: 1,
  popular_science: 1,
  business_formal: 1,
  news_report: 1,
  promotion_copy: 1,
  novel: 1,
  legal_contract: 1
};

/** 上游实测接受的语种码（含 auto），繁体是 zh-TW 不是源码里写的 zh-TR。 */
var UPSTREAM_LANGS = [
  "auto", "zh", "zh-TW", "yue", "en", "ja", "ko", "fr", "de", "es", "pt",
  "ru", "ar", "it", "th", "tr", "vi", "ms", "id", "fil", "hi", "pl", "cs",
  "nl", "km", "my", "fa", "gu", "ur", "te", "mr", "he", "bn", "ta", "uk",
  "bo", "kk", "mn", "ug", "sv", "da", "fi", "el", "ro", "bg", "hr", "sk",
  "sl", "lt", "lv", "et", "ca", "sw", "am", "az", "be", "ka", "hy", "sq",
  "mk", "sr", "ps", "sd", "ne", "si", "lo", "nb", "nn", "is", "ga", "cy",
  "mt", "eu", "gl", "yi", "uz", "tk", "ky", "lb", "ba", "ceb", "eo", "af"
];

/** Bob 语言码里我们能对接的那部分，supportLanguages 只报这些。 */
var BOB_LANGS = [
  "auto", "zh-Hans", "zh-Hant", "yue", "en", "ja", "ko", "fr", "de", "es",
  "it", "ru", "pt", "pt-pt", "pt-br", "nl", "pl", "ar", "th", "tr", "vi",
  "ms", "id", "fil", "hi", "cs", "km", "my", "fa", "gu", "ur", "te", "mr",
  "he", "bn", "ta", "uk", "bo", "kk", "mn", "ug", "sv", "da", "fi", "el",
  "ro", "bg", "hr", "sk", "sl", "lt", "lv", "et", "ca", "sw", "am", "az",
  "be", "ka", "hy", "sq", "mk", "sr", "ps", "sd", "ne", "si", "lo", "nb",
  "is", "ga", "cy", "mt", "eu", "gl", "yi", "uz", "tk", "ky", "lb", "ba",
  "ceb", "eo", "af"
];

/** Bob 码 -> 上游码，只收上游会拒的别名，其余原样通过。 */
var LANG_ALIASES = {
  "zh-hans": "zh",
  "zh": "zh",
  "zh-hant": "zh-TW",
  "zh-tw": "zh-TW",
  "zh-cn": "zh",
  "zh-hk": "zh-TW",
  "pt-pt": "pt",
  "pt-br": "pt"
};

function toUpstream(lang) {
  var raw = String(lang == null ? "" : lang).trim();
  if (!raw || raw.toLowerCase() === "auto") return "auto";
  var alias = LANG_ALIASES[raw.toLowerCase()];
  if (alias) return alias;
  if (UPSTREAM_LANGS.indexOf(raw) >= 0) return raw;
  // BCP-47 基础码回退：de-DE -> de
  var base = raw.split("-")[0];
  var baseAlias = LANG_ALIASES[base.toLowerCase()];
  if (baseAlias) return baseAlias;
  if (UPSTREAM_LANGS.indexOf(base) >= 0) return base;
  return raw;
}

/** 上游码 -> Bob 码；认不出就返回 null，由调用方退回查询时的语种。 */
function toBob(lang) {
  if (!lang || lang === "auto") return null;
  if (lang === "zh") return "zh-Hans";
  if (lang === "zh-TW") return "zh-Hant";
  if (BOB_LANGS.indexOf(lang) >= 0) return lang;
  return null;
}

function svcError(type, message) {
  var err = new Error(message);
  err.bobType = type;
  return err;
}

function newUuid() {
  var hex = "0123456789abcdef";
  var out = "";
  for (var i = 0; i < 36; i++) {
    if (i === 8 || i === 13 || i === 18 || i === 23) out += "-";
    else if (i === 14) out += "4";
    else if (i === 19) out += hex.charAt(8 + ((Math.random() * 4) | 0));
    else out += hex.charAt((Math.random() * 16) | 0);
  }
  return out;
}

// ---------------------------------------------------------------------------
// 登录态
// ---------------------------------------------------------------------------

var memStore = null;

function readStore() {
  if (memStore) return memStore;
  try {
    if ($file.exists(AUTH_FILE)) {
      var data = $file.read(AUTH_FILE);
      var text = data && data.toUTF8();
      if (text) memStore = JSON.parse(text);
    }
  } catch (e) {
    memStore = null;
  }
  return memStore;
}

function writeStore(store) {
  memStore = store;
  try {
    $file.write({ data: $data.fromUTF8(JSON.stringify(store)), path: AUTH_FILE });
  } catch (e) {
    // 落盘失败只影响下次冷启动重新登录，不阻断本次翻译
  }
}

// ---------------------------------------------------------------------------
// $http 封装
// ---------------------------------------------------------------------------

function post(url, header, body, cancelSignal) {
  return new Promise(function (resolve, reject) {
    var options = {
      method: "POST",
      url: url,
      header: header,
      body: body,
      handler: function (resp) {
        if (!resp) {
          reject(svcError("network", "请求无响应"));
          return;
        }
        // 有 response 就当拿到了 HTTP 应答：Bob 对 4xx/5xx 可能同时塞 error，
        // 那种情况状态码和正文仍然可用，交给上层按 status 归类。
        if (resp.error && !resp.response) {
          var msg =
            resp.error.message ||
            resp.error.localizedDescription ||
            String(resp.error);
          reject(svcError("network", msg));
          return;
        }
        resolve(resp);
      }
    };
    if (cancelSignal) options.cancelSignal = cancelSignal;
    $http.request(options);
  });
}

function messageOf(data) {
  if (data == null) return "";
  if (typeof data === "string") return data.slice(0, 300);
  var msg = data.message || data.msg;
  if (!msg && data.error) msg = data.error.message;
  return String(msg || "").slice(0, 300);
}

function statusOf(resp) {
  return resp && resp.response ? resp.response.statusCode : 0;
}

function doLogin(deviceId, cancelSignal) {
  return post(
    BASE + LOGIN_PATH,
    {
      accept: "application/json",
      "content-type": "application/json",
      "x-source": X_SOURCE,
      "user-agent": UA
    },
    { deviceId: deviceId },
    cancelSignal
  ).then(function (resp) {
    var status = statusOf(resp);
    var data = resp.data;
    if (status !== 200) {
      throw svcError("api", "混元翻译匿名登录失败 (HTTP " + status + "): " + messageOf(data));
    }
    var userId = data && (data.userId || data.user_id);
    var token = data && data.token;
    if (typeof userId !== "string" || !userId || typeof token !== "string" || !token) {
      throw svcError("api", "混元翻译匿名登录返回了意外的格式");
    }
    var maxAge = Number(data.maxAge != null ? data.maxAge : data.max_age);
    return {
      deviceId: deviceId,
      userId: userId,
      token: token,
      expiresAt: isFinite(maxAge) && maxAge > 0 ? Date.now() + maxAge * 1000 : 0
    };
  });
}

function ensureAuth(cancelSignal) {
  var store = readStore();
  if (store && store.userId && store.token) {
    if (!store.expiresAt || Date.now() < store.expiresAt - 60000) {
      return Promise.resolve(store);
    }
  }
  var deviceId = (store && store.deviceId) || newUuid();
  return doLogin(deviceId, cancelSignal).then(function (auth) {
    writeStore(auth);
    return auth;
  });
}

/** 上游拒了当前 token 时，沿用同一 deviceId 重新匿名登录。 */
function renewAuth(cancelSignal) {
  var store = readStore();
  var deviceId = (store && store.deviceId) || newUuid();
  return doLogin(deviceId, cancelSignal).then(function (auth) {
    writeStore(auth);
    return auth;
  });
}

// ---------------------------------------------------------------------------
// 翻译
// ---------------------------------------------------------------------------

function pickDetected(value) {
  if (!value) return null;
  if (typeof value === "string") return value;
  if (typeof value.code === "string") return value.code;
  return null;
}

/** 网页自动翻译场景会给纯文本塞 <x0></x0>、<x1>……</x1> 这类占位标记，剥掉标签保留内部文字。 */
function stripPlaceholders(text) {
  return String(text == null ? "" : text).replace(/<\/?x\d+>/g, "");
}

/** word 场景把词典信封当字符串塞进 translated_text，解开取译文与义项。 */
function parseEnvelope(text) {
  var s = String(text == null ? "" : text).replace(/^\s+/, "");
  if (s.charAt(0) !== "{") return null;
  try {
    var obj = JSON.parse(s);
    if (obj && typeof obj.translated_text === "string") return obj;
  } catch (e) {
    /* 不是信封，按普通译文处理 */
  }
  return null;
}

/** stream:false 时上游回 JSON；万一回了 SSE，这里兜底解一遍。 */
function parseSse(body) {
  var text = "";
  var detected = null;
  var frames = String(body).split(/\r?\n\r?\n/);
  for (var i = 0; i < frames.length; i++) {
    var lines = frames[i].split(/\r?\n/);
    for (var j = 0; j < lines.length; j++) {
      if (lines[j].indexOf("data:") !== 0) continue;
      var payload = lines[j].slice(5).replace(/^ /, "");
      if (payload === "[DONE]") continue;
      var frame;
      try {
        frame = JSON.parse(payload);
      } catch (e) {
        continue;
      }
      if (!detected) detected = pickDetected(frame.detected_language);
      var choice = frame.choices && frame.choices[0];
      if (choice && choice.delta && typeof choice.delta.content === "string") {
        text += choice.delta.content;
      }
    }
  }
  return { text: text, detected: detected };
}

function translateSegment(segment, from, to, scene, style, cancelSignal) {
  var payload = {
    source_text: segment,
    source_language: from,
    target_language: to,
    scene: scene,
    stream: false
  };
  if (style && style !== "default") payload.style = style;

  var header = {
    accept: "text/event-stream",
    "cache-control": "no-cache",
    "content-type": "application/json",
    "user-agent": UA,
    "x-source": X_SOURCE
  };

  function send(auth) {
    var h = {};
    for (var key in header) h[key] = header[key];
    h["x-id"] = auth.userId;
    h["x-token"] = auth.token;
    return post(BASE + TRANSLATE_PATH, h, payload, cancelSignal);
  }

  return ensureAuth(cancelSignal)
    .then(function (auth) {
      return send(auth).then(function (resp) {
        var status = statusOf(resp);
        if (status === 401 || status === 403) {
          return renewAuth(cancelSignal).then(function (fresh) {
            return send(fresh);
          });
        }
        return resp;
      });
    })
    .then(function (resp) {
      var status = statusOf(resp);
      var data = resp.data;

      if (status !== 200) {
        var detail = messageOf(data);
        if (/language|style/i.test(detail) && /非法|不支持/.test(detail)) {
          throw svcError("unsupportedLanguage", detail);
        }
        if (status === 401 || status === 403) {
          throw svcError("api", "混元翻译登录已失效，请删除插件数据后重试。" + (detail ? " " + detail : ""));
        }
        throw svcError("api", "混元翻译接口返回错误 (HTTP " + status + "): " + (detail || "未知错误"));
      }

      var text;
      var detected;
      if (data && typeof data.translated_text === "string") {
        text = data.translated_text;
        detected = pickDetected(data.detected_language);
      } else if (data && typeof data.translation === "string") {
        text = data.translation;
        detected = pickDetected(data.detected_language);
      } else if (typeof data === "string") {
        var parsed = parseSse(data);
        text = parsed.text;
        detected = parsed.detected;
      } else {
        throw svcError("api", "混元翻译返回了无法识别的数据");
      }

      return { text: text, detected: detected, sensitive: !!(data && data.is_sensitive) };
    });
}

// ---------------------------------------------------------------------------
// 分段：整段 <= 5000 直接发，超了按空行切、再贪心打包
// ---------------------------------------------------------------------------

function chunkText(text) {
  var normalized = String(text == null ? "" : text).replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  if (normalized.length <= MAX_CHARS) return [{ text: normalized, sep: "" }];

  var pieces = [];
  var atStart = true;
  var paragraphs = normalized.split(/\n{2,}/);
  for (var i = 0; i < paragraphs.length; i++) {
    var para = paragraphs[i];
    if (!para) continue;
    if (para.length <= MAX_CHARS) {
      pieces.push({ text: para, sep: atStart ? "" : "\n\n" });
      atStart = false;
    } else {
      // 单段本身就超限，按字符硬切，切点处没有分隔符
      var pos = 0;
      while (pos < para.length) {
        var end = Math.min(pos + MAX_CHARS, para.length);
        pieces.push({ text: para.slice(pos, end), sep: atStart ? "" : pos === 0 ? "\n\n" : "" });
        atStart = false;
        pos = end;
      }
    }
  }
  if (!pieces.length) return [{ text: "", sep: "" }];

  var chunks = [];
  var current = null;
  for (var j = 0; j < pieces.length; j++) {
    var piece = pieces[j];
    if (current && current.text.length + piece.sep.length + piece.text.length <= MAX_CHARS) {
      current.text += piece.sep + piece.text;
    } else {
      if (current) chunks.push(current);
      current = { text: piece.text, sep: chunks.length === 0 ? "" : piece.sep };
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

function translateChunks(chunks, from, to, scene, style, cancelSignal) {
  var results = [];
  function next(index) {
    if (index >= chunks.length) return Promise.resolve(results);
    return translateSegment(chunks[index].text, from, to, scene, style, cancelSignal).then(
      function (result) {
        results[index] = result;
        return next(index + 1);
      }
    );
  }
  return next(0);
}

function joinChunks(chunks, results) {
  var out = results.length ? results[0].text : "";
  for (var i = 1; i < results.length; i++) out += chunks[i].sep + results[i].text;
  return out;
}

function buildDict(envelope) {
  if (!envelope || !envelope.senses || !envelope.senses.length) return null;
  var parts = [];
  for (var i = 0; i < envelope.senses.length; i++) {
    var sense = envelope.senses[i];
    if (!sense || typeof sense.definition !== "string") continue;
    var pos = sense.pos && sense.pos.label ? sense.pos.label : "";
    parts.push({ part: pos, means: [sense.definition] });
  }
  if (!parts.length) return null;
  var dict = { parts: parts };
  if (typeof envelope.context_explanation === "string" && envelope.context_explanation) {
    dict.additions = [{ name: "语境", value: envelope.context_explanation }];
  }
  return dict;
}

// ---------------------------------------------------------------------------
// Bob 入口
// ---------------------------------------------------------------------------

function supportLanguages() {
  return BOB_LANGS.slice();
}

function pluginTimeoutInterval() {
  return 120;
}

function finish(query, completion, response) {
  if (query && typeof query.onCompletion === "function") {
    query.onCompletion(response);
    return;
  }
  if (typeof completion === "function") completion(response);
}

function translate(query, completion) {
  var text = String(query.text == null ? "" : query.text);
  var cancelSignal = query.cancelSignal;

  var option = typeof $option !== "undefined" && $option ? $option : {};
  var scene = option.scene;
  if (!scene || !SCENE_VALUES[scene]) scene = "web_selection";
  var style = option.style;
  if (!style || !STYLE_VALUES[style]) style = "default";

  var targetBob = query.detectTo || query.to;
  var sourceBob = query.detectFrom || query.from;
  var to = toUpstream(targetBob);
  var from = toUpstream(sourceBob);

  if (to === "auto" || UPSTREAM_LANGS.indexOf(to) < 0) {
    finish(query, completion, {
      error: {
        type: "unsupportedLanguage",
        message: "腾讯混元翻译不支持目标语言：" + (targetBob || "未知")
      }
    });
    return;
  }
  if (UPSTREAM_LANGS.indexOf(from) < 0) from = "auto";

  if (!text) {
    finish(query, completion, {
      result: {
        from: toBob(from) || sourceBob || "auto",
        to: toBob(to) || targetBob,
        content: { format: "plain", text: "" }
      }
    });
    return;
  }

  var chunks = chunkText(text);

  translateChunks(chunks, from, to, scene, style, cancelSignal)
    .then(function (results) {
      var translated = stripPlaceholders(joinChunks(chunks, results));

      var detected = null;
      for (var i = 0; i < results.length; i++) {
        if (results[i] && results[i].detected) {
          detected = results[i].detected;
          break;
        }
      }

      var result = {
        from: toBob(detected) || toBob(from) || sourceBob || "auto",
        to: toBob(to) || targetBob,
        content: { format: "plain", text: translated }
      };

      // 单词查询场景：信封里带义项，顺手喂给 Bob 的词典面板
      if (scene === "web_selection_word" && chunks.length === 1) {
        var envelope = parseEnvelope(results[0].text);
        if (envelope) {
          result.content.text = stripPlaceholders(envelope.translated_text);
          var dict = buildDict(envelope);
          if (dict) result.toDict = dict;
        }
      }

      if (!result.content.text && results[0] && results[0].sensitive) {
        throw svcError("api", "这段内容被过滤了，混元翻译没有返回译文。");
      }

      finish(query, completion, { result: result });
    })
    .catch(function (err) {
      finish(query, completion, {
        error: {
          type: (err && err.bobType) || "unknown",
          message: (err && err.message) || String(err)
        }
      });
    });
}
