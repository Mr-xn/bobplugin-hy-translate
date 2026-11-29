#!/usr/bin/env node
/**
 * 端到端测试：用 vm 加载 plugin/main.js，桩掉 Bob 的 $http/$file/$data/$option，
 * 其中 $http 走 Node 原生 fetch 真打线上接口。
 *
 * 用法: node run_tests.js [testName ...]
 */
"use strict";

const fs = require("fs");
const path = require("path");
const vm = require("vm");

// 默认测源目录；设 PLUGIN_DIR 可测打包产物（先解压 .bobplugin 再跑）
const PLUGIN_DIR = process.env.PLUGIN_DIR || path.join(__dirname, "..", "..", "plugin");
const MAIN_PATH = path.join(PLUGIN_DIR, "main.js");
const AUTH_PATH = "$sandbox/hy-translate-auth.json";

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function makeSandbox(opts) {
  opts = opts || {};
  const state = {
    files: Object.assign({}, opts.files),
    option: Object.assign({ scene: "web_selection", style: "default" }, opts.option),
    requests: [],
    logins: 0,
  };

  const $data = {
    fromUTF8(s) {
      return { __s: s, toUTF8() { return this.__s; } };
    },
  };

  const $file = {
    exists(p) {
      return Object.prototype.hasOwnProperty.call(state.files, p);
    },
    read(p) {
      return { toUTF8: () => state.files[p] };
    },
    write(arg) {
      state.files[arg.path] = arg.data.__s;
      return true;
    },
    delete(p) {
      delete state.files[p];
      return true;
    },
  };

  async function runRequest(options) {
    state.requests.push({
      url: options.url,
      header: Object.assign({}, options.header),
      body: options.body,
    });
    if (/\/api\/login\/anon/.test(options.url)) state.logins += 1;

    const headers = Object.assign({}, options.header);
    let body;
    if (options.body != null) {
      const ct = String(headers["content-type"] || headers["Content-Type"] || "").toLowerCase();
      body = ct.indexOf("json") >= 0 ? JSON.stringify(options.body) : String(options.body);
    }

    try {
      const res = await fetch(options.url, {
        method: options.method || "GET",
        headers,
        body,
      });
      const text = await res.text();
      let data = text;
      try {
        data = JSON.parse(text);
      } catch (e) {
        /* 保底为字符串，Bob 也是这个行为 */
      }
      options.handler({
        data,
        response: {
          statusCode: res.status,
          headers: Object.fromEntries(res.headers.entries()),
        },
        error: null,
      });
    } catch (e) {
      options.handler({
        data: null,
        response: null,
        error: { message: String((e && e.message) || e) },
      });
    }
  }

  const $http = {
    request(options) {
      runRequest(options);
    },
    get(options) {
      return runRequest(Object.assign({ method: "GET" }, options));
    },
    post(options) {
      return runRequest(Object.assign({ method: "POST" }, options));
    },
  };

  const sandbox = {
    $http,
    $file,
    $data,
    $option: state.option,
    console,
    setTimeout,
    clearTimeout,
  };

  const context = vm.createContext(sandbox);
  const code = fs.readFileSync(MAIN_PATH, "utf8");
  vm.runInContext(code, context, { filename: "main.js" });

  return { sandbox, state, context };
}

function callTranslate(ctx, query) {
  return new Promise((resolve) => {
    const q = Object.assign(
      {
        text: "",
        from: "auto",
        to: "zh-Hans",
        detectFrom: "auto",
        detectTo: "zh-Hans",
        cancelSignal: null,
      },
      query
    );
    const respond = (res) => resolve(res);
    q.onCompletion = respond;
    ctx.sandbox.translate(q, respond);
  });
}

const results = [];
const args = process.argv.slice(2);
const offline = args.indexOf("--offline") >= 0;
const only = args.filter((a) => a !== "--offline");

// 这些用例会真打线上接口，CI 的 GitHub IP 可能被上游风控，--offline 时跳过
const NET_TESTS = [
  "英文 -> 中文",
  "中文 -> 英文",
  "zh-Hant",
  "pt-br",
  "超长文本",
  "网页自动翻译场景",
  "单词查询场景",
  "翻译风格随请求发送",
  "style=default",
  "登录态跨调用复用",
  "token 被上游拒后",
];

async function test(name, fn) {
  if (only.length && !only.some((k) => name.indexOf(k) >= 0)) return;
  if (offline && NET_TESTS.some((k) => name.indexOf(k) >= 0)) {
    results.push({ name, ok: true, skipped: true });
    console.log("SKIP  " + name);
    return;
  }
  try {
    await fn();
    results.push({ name, ok: true });
    console.log("PASS  " + name);
  } catch (e) {
    results.push({ name, ok: false, err: e });
    console.log("FAIL  " + name + "\n      " + ((e && e.stack) || e));
  }
}

function assert(cond, msg) {
  if (!cond) throw new Error(msg || "assertion failed");
}

const CJK = /[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]/;

async function main() {
  await test("supportLanguages 返回 Bob 语种且含 auto", () => {
    const ctx = makeSandbox({});
    const langs = ctx.sandbox.supportLanguages();
    assert(Array.isArray(langs) && langs.length > 50, "语种数量异常: " + langs.length);
    assert(langs.indexOf("auto") >= 0, "缺 auto");
    assert(langs.indexOf("zh-Hans") >= 0, "缺 zh-Hans");
    assert(langs.indexOf("zh-Hant") >= 0, "缺 zh-Hant");
    assert(langs.indexOf("nn") < 0, "nn 不在 Bob 语种表里，不该上报");
    assert(langs.indexOf("zh-TR") < 0, "zh-TR 是源码的错码，不该上报");
  });

  await test("chunkText 整段不切 / 超限切分与拼回", () => {
    const ctx = makeSandbox({});
    const chunkText = ctx.sandbox.chunkText;

    const short = chunkText("hello world");
    assert(short.length === 1 && short[0].text === "hello world" && short[0].sep === "", "短文本不该切");

    const long = "A".repeat(12000);
    const chunks = chunkText(long);
    assert(chunks.length === 3, "12000 字符应切成 3 段，实际 " + chunks.length);
    assert(chunks.every((c) => c.text.length <= 5000), "有段超过 5000");
    assert(chunks[0].sep === "" && chunks[1].sep === "" && chunks[2].sep === "", "硬切处不该带分隔符");
    assert(chunks.map((c) => c.text).join("") === long, "拼回后与原文不一致");

    const paras = ["第一段", "第二段", "第三段"].join("\n\n");
    const pc = chunkText(paras);
    assert(pc.length === 1, "短多段不该切");

    // 两段各 3000，打包后仍是一段（3000+2+3000 > 5000 才会分）
    const two = ("x".repeat(3000) + "\n\n" + "y".repeat(3000));
    const tc = chunkText(two);
    assert(tc.length === 2, "6002 字符应切成 2 段，实际 " + tc.length);
    assert(tc[1].sep === "\n\n", "段间分隔符应保留，实际 " + JSON.stringify(tc[1].sep));
    const joined = tc[0].text + tc[1].sep + tc[1].text;
    assert(joined === two, "多段拼回后与原文不一致");

    // 单段超限：硬切成多块，块间无分隔符
    const single = "z".repeat(11000);
    const sc = chunkText(single);
    assert(sc.length === 3, "单段 11000 应切 3 块，实际 " + sc.length);
    assert(sc.map((c) => c.text).join("") === single, "硬切拼回不一致");
  });

  await test("英文 -> 中文（默认划词场景）", async () => {
    const ctx = makeSandbox({});
    const res = await callTranslate(ctx, {
      text: "The quick brown fox jumps over the lazy dog.",
      detectFrom: "en",
      detectTo: "zh-Hans",
    });
    assert(res.result, "无 result: " + JSON.stringify(res.error));
    assert(CJK.test(res.result.content.text), "译文不含中文: " + res.result.content.text);
    assert(res.result.from === "en", "from 应为 en，实际 " + res.result.from);
    assert(res.result.to === "zh-Hans", "to 应为 zh-Hans，实际 " + res.result.to);
    assert(!/<x\d+>/.test(res.result.content.text), "译文残留占位标记");
    assert(ctx.state.logins === 1, "登录次数应为 1，实际 " + ctx.state.logins);
    const req = ctx.state.requests.find((r) => /\/api\/v1\/translate/.test(r.url));
    assert(req.body.source_language === "en", "source_language 应为 en");
    assert(req.body.target_language === "zh", "target_language 应为 zh");
    assert(req.body.stream === false, "应带 stream:false");
    assert(req.header["x-source"] === "pc_plugin", "缺 x-source");
    assert(req.header["x-id"] && req.header["x-token"], "缺 x-id/x-token");
  });

  await test("中文 -> 英文", async () => {
    const ctx = makeSandbox({});
    const res = await callTranslate(ctx, {
      text: "今天天气不错。",
      detectFrom: "zh-Hans",
      detectTo: "en",
    });
    assert(res.result, "无 result: " + JSON.stringify(res.error));
    assert(/[a-zA-Z]{3,}/.test(res.result.content.text), "译文不含英文: " + res.result.content.text);
    assert(res.result.from === "zh-Hans", "from 应为 zh-Hans，实际 " + res.result.from);
  });

  await test("Bob 码 zh-Hant 映射为上游 zh-TW", async () => {
    const ctx = makeSandbox({});
    const res = await callTranslate(ctx, {
      text: "Hello, how are you today?",
      detectFrom: "en",
      detectTo: "zh-Hant",
    });
    assert(res.result, "zh-Hant 应可用: " + JSON.stringify(res.error));
    const req = ctx.state.requests.find((r) => /\/api\/v1\/translate/.test(r.url));
    assert(req.body.target_language === "zh-TW", "应映射成 zh-TW，实际 " + req.body.target_language);
    assert(res.result.to === "zh-Hant", "回传 to 应为 zh-Hant，实际 " + res.result.to);
  });

  await test("不支持的目标语言报 unsupportedLanguage", async () => {
    const ctx = makeSandbox({});
    const res = await callTranslate(ctx, {
      text: "hello",
      detectFrom: "en",
      detectTo: "wyw",
    });
    assert(res.error, "应返回 error");
    assert(res.error.type === "unsupportedLanguage", "type 应为 unsupportedLanguage，实际 " + res.error.type);
    assert(ctx.state.requests.length === 0, "不该发起网络请求");
  });

  await test("pt-br 别名映射为上游 pt", async () => {
    const ctx = makeSandbox({});
    const res = await callTranslate(ctx, {
      text: "Good morning.",
      detectFrom: "en",
      detectTo: "pt-br",
    });
    assert(res.result, "pt-br 应可用: " + JSON.stringify(res.error));
    const req = ctx.state.requests.find((r) => /\/api\/v1\/translate/.test(r.url));
    assert(req.body.target_language === "pt", "应映射成 pt，实际 " + req.body.target_language);
  });

  await test("超长文本分段翻译并按原文拼回", async () => {
    const ctx = makeSandbox({});
    const unit = "Machine translation converts text from one language into another. ";
    const long = unit.repeat(Math.ceil(12000 / unit.length)).slice(0, 12000);
    const res = await callTranslate(ctx, { text: long, detectFrom: "en", detectTo: "zh-Hans" });
    assert(res.result, "长文本应成功: " + JSON.stringify(res.error));
    const reqs = ctx.state.requests.filter((r) => /\/api\/v1\/translate/.test(r.url));
    assert(reqs.length >= 3, "应至少 3 个分段请求，实际 " + reqs.length);
    assert(reqs.every((r) => r.body.source_text.length <= 5000), "有分段超过 5000 字符");
    assert(res.result.content.text.length > 0, "译文为空");
    assert(ctx.state.logins === 1, "多段只该登录一次，实际 " + ctx.state.logins);
  });

  await test("网页自动翻译场景剥掉 <xN> 占位标记", async () => {
    const ctx = makeSandbox({ option: { scene: "web_auto" } });
    const res = await callTranslate(ctx, {
      text: "The quick brown fox jumps over the lazy dog.",
      detectFrom: "en",
      detectTo: "zh-Hans",
    });
    assert(res.result, "web_auto 应成功: " + JSON.stringify(res.error));
    assert(
      !/<x\d+>|<\/x\d+>/.test(res.result.content.text),
      "占位标记未剥净: " + res.result.content.text
    );
    const req = ctx.state.requests.find((r) => /\/api\/v1\/translate/.test(r.url));
    assert(req.body.scene === "web_auto", "scene 应为 web_auto");
  });

  await test("单词查询场景返回词典 toDict", async () => {
    const ctx = makeSandbox({ option: { scene: "web_selection_word" } });
    const res = await callTranslate(ctx, {
      text: "serendipity",
      detectFrom: "en",
      detectTo: "zh-Hans",
    });
    assert(res.result, "单词查询应成功: " + JSON.stringify(res.error));
    assert(!/^\s*\{/.test(res.result.content.text), "译文仍是未解开的 JSON 信封");
    assert(CJK.test(res.result.content.text), "译文不含中文: " + res.result.content.text);
    assert(res.result.toDict, "应带 toDict");
    assert(res.result.toDict.parts && res.result.toDict.parts.length > 0, "toDict.parts 为空");
    assert(typeof res.result.toDict.parts[0].part === "string", "part 应为字符串");
    assert(Array.isArray(res.result.toDict.parts[0].means), "means 应为数组");
  });

  await test("翻译风格随请求发送", async () => {
    const ctx = makeSandbox({ option: { style: "academic_paper" } });
    const res = await callTranslate(ctx, {
      text: "The plan was approved by the committee.",
      detectFrom: "en",
      detectTo: "zh-Hans",
    });
    assert(res.result, "带 style 应成功: " + JSON.stringify(res.error));
    const req = ctx.state.requests.find((r) => /\/api\/v1\/translate/.test(r.url));
    assert(req.body.style === "academic_paper", "请求体缺 style，实际 " + req.body.style);
  });

  await test("style=default 不发送 style 字段", async () => {
    const ctx = makeSandbox({ option: { style: "default" } });
    await callTranslate(ctx, { text: "hello", detectFrom: "en", detectTo: "zh-Hans" });
    const req = ctx.state.requests.find((r) => /\/api\/v1\/translate/.test(r.url));
    assert(!("style" in req.body), "default 不该带 style 字段");
  });

  await test("登录态跨调用复用（只登录一次）", async () => {
    const ctx = makeSandbox({});
    await callTranslate(ctx, { text: "hello world", detectFrom: "en", detectTo: "zh-Hans" });
    await callTranslate(ctx, { text: "good morning", detectFrom: "en", detectTo: "zh-Hans" });
    assert(ctx.state.logins === 1, "两次调用只该登录 1 次，实际 " + ctx.state.logins);
    assert(ctx.state.files[AUTH_PATH], "登录态没落盘");
    const saved = JSON.parse(ctx.state.files[AUTH_PATH]);
    assert(saved.deviceId && /^[0-9a-f-]{36}$/.test(saved.deviceId), "deviceId 不是 UUID");
    assert(saved.userId && saved.token, "落盘缺 userId/token");
  });

  await test("token 被上游拒后自动重新登录重试", async () => {
    const poisoned = {
      deviceId: "11111111-2222-4333-8444-555555555555",
      userId: "a_deadbeef",
      token: "this-token-is-not-valid",
      expiresAt: 0,
    };
    const ctx = makeSandbox({ files: { [AUTH_PATH]: JSON.stringify(poisoned) } });
    const res = await callTranslate(ctx, { text: "hello world", detectFrom: "en", detectTo: "zh-Hans" });
    assert(res.result, "401 后应重登成功: " + JSON.stringify(res.error));
    assert(CJK.test(res.result.content.text), "译文不含中文: " + res.result.content.text);
    assert(ctx.state.logins === 1, "应恰好重新登录 1 次，实际 " + ctx.state.logins);
    const reqs = ctx.state.requests.filter((r) => /\/api\/v1\/translate/.test(r.url));
    assert(reqs.length === 2, "应先失败再重试共 2 次，实际 " + reqs.length);
    assert(reqs[0].header["x-token"] === "this-token-is-not-valid", "首次该用旧 token");
    assert(reqs[1].header["x-token"] !== "this-token-is-not-valid", "重试该用新 token");
    const saved = JSON.parse(ctx.state.files[AUTH_PATH]);
    assert(saved.token !== "this-token-is-not-valid", "新 token 没落盘");
    assert(saved.deviceId === poisoned.deviceId, "重登应沿用同一 deviceId");
  });

  await test("pluginTimeoutInterval 返回 120", () => {
    const ctx = makeSandbox({});
    assert(ctx.sandbox.pluginTimeoutInterval() === 120, "超时应为 120");
  });

  await test("空文本返回空译文不发请求", async () => {
    const ctx = makeSandbox({});
    const res = await callTranslate(ctx, { text: "", detectFrom: "auto", detectTo: "zh-Hans" });
    assert(res.result, "空文本不该报错: " + JSON.stringify(res.error));
    assert(res.result.content.text === "", "应返回空译文");
    assert(ctx.state.requests.length === 0, "不该发请求");
  });

  const failed = results.filter((r) => !r.ok);
  const skipped = results.filter((r) => r.skipped);
  console.log(
    "\n" +
      (results.length - failed.length - skipped.length) +
      "/" +
      results.length +
      " passed" +
      (skipped.length ? " (" + skipped.length + " skipped: --offline)" : "")
  );
  process.exit(failed.length ? 1 : 0);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
