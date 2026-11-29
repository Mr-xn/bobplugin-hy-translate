# 腾讯混元翻译 Bob 插件

[![Release](https://img.shields.io/github/v/release/Mr-xn/bobplugin-hy-translate)](https://github.com/Mr-xn/bobplugin-hy-translate/releases)
[![topic: bobplugin](https://img.shields.io/badge/topic-bobplugin-blueviolet)](https://github.com/topics/bobplugin)

调用腾讯混元翻译服务的 Bob 文本翻译插件。匿名登录，不用注册账号，不用 API Key。

移植自 [magpie-hy-translate](https://github.com/cdredfox/magpie-hy-translate)（MIT）。语言表、字数上限、默认场景这三处和上游写的不一样，都是对着线上接口一条条请求改过来的，见下文「与上游实现的差异」。

## 安装

1. 从 [Releases](https://github.com/Mr-xn/bobplugin-hy-translate/releases) 下载 `hytranslate-x.y.z.bobplugin`
2. 双击该文件，Bob 弹窗提示安装完成
3. Bob 偏好设置 → 服务 → 「文本翻译」列表下方点 `+` → 菜单里选「腾讯混元翻译」→ 勾上 → 保存

Bob 需要 1.14.0 及以上，插件用了内置图标 135。

## 选项

插件设置里两个下拉。

### 翻译场景

对应接口的 `scene` 参数。

| 选项 | 值 | 说明 |
|---|---|---|
| 划词翻译（推荐） | `web_selection` | 输出干净，插件默认值 |
| 侧边栏 | `web_sidebar` | 输出干净 |
| 网页自动翻译 | `web_auto` | 会给纯文本塞 `<x0></x0>` 这类占位标记，插件剥掉标签 |
| 单词查询 | `web_selection_word` | 单个英文单词返回词典义项，进 Bob 词典面板 |

### 翻译风格

对应接口的 `style` 参数，选「默认」时不随请求发送。

`academic_paper` 学术论文、`daily_spoken` 日常口语、`popular_science` 科普文章、`business_formal` 商务公文、`news_report` 新闻报道、`promotion_copy` 营销文案、`novel` 小说、`legal_contract` 法律合同。

## 工作原理

两个接口，请求头都带 `x-source: pc_plugin`，缺这个头返回 401 `X-Source is empty`。

登录，`deviceId` 是 UUID：

```
POST https://translate.hunyuan.tencent.com/api/login/anon
{"deviceId": "58d2364f-7b84-49f2-ad68-510b2d5945e8"}

200 {"userId":"a_73d39c...","token":"tZ/OrU10...","maxAge":0,"isAnon":true}
```

翻译，`x-id` 和 `x-token` 取自上一步：

```
POST https://translate.hunyuan.tencent.com/api/v1/translate
x-id: <userId>    x-token: <token>

{
  "source_text": "The quick brown fox jumps over the lazy dog.",
  "source_language": "auto",
  "target_language": "zh",
  "scene": "web_selection",
  "stream": false
}

200 {"translated_text":"敏捷的棕色狐狸跃过了懒狗。",
     "detected_language":{"code":"en","label":"英语","prob":0.72},
     "is_sensitive":false}
```

`source_text` 超过 5000 字符返回 400 `source_text 超过长度限制`，空文本返回 `source_text 不能为空`。`stream` 不发这个字段时回 SSE，发 `false` 回 JSON，插件走 JSON 这条。`style` 不在上面那 8 个值里返回 400 `style 非法`。

登录态写在插件沙盒 `$sandbox/hy-translate-auth.json`。登录返回的 `maxAge` 是 0，等于不给过期时间，token 按长期有效处理；翻译接口返回 401 时沿用同一个 `deviceId` 重新登录再发一次。

目标语言接口只认自己的码表，别名一律 400 `target_language 非法`。繁体是 `zh-TW`，简体是 `zh`，`auto` 只能当源语言。Bob 的 `zh-Hans`、`zh-Hant`、`pt-br` 由插件转成上游认的码，完整 82 个写在 `plugin/main.js` 的 `UPSTREAM_LANGS` 里。

文本超过 5000 字符时插件按空行切段，逐段请求，再按原文的分隔符拼回去。

## 与上游实现的差异

上游指 magpie-hy-translate 的实现，每条都对着线上接口请求过。

| 项 | 上游写法 | 这个插件 |
|---|---|---|
| 繁体语言码 | `zh-TR` | 请求返回 400，改成 `zh-TW` |
| 语种数量 | 39 个 | 82 个，补上 `sv` `da` `fi` `el` `nb` `is` `ga` `cy` 等 |
| 单次字数上限 | 10000 | 5000，ASCII 5001 和中文 5001 都返回 400 |
| 默认场景 | `web_auto` | 6 次请求 6 次都带占位标记，改用 `web_selection`，另加标签剥离 |
| 响应格式 | 解析 SSE 流 | 发 `stream:false` 吃 JSON，同一段文本 3.4 秒对 8.8 秒 |
| 上层桥接 | 把 chat-completions 请求解码成待译文本，从提示语里猜目标语言 | 整段删掉，Bob 直接给 `detectFrom` 和 `detectTo` |
| 词典 | 只取 `translated_text` | `senses` 接进 Bob 的 `toDict`；`pronunciation` 是国际音标，Bob 的 `phonetics` 只收 `us` 和 `uk`，丢弃 |

## 本地开发

```
plugin/            插件本体，info.json + main.js
tools/harness/     测试，桩掉 $http/$file/$data/$option，其中 $http 走真实 fetch 打线上
tools/probe_*.py   接口探测脚本，上面那张表靠它们复核
.github/           发布用的 Action
```

跑测试：

```bash
node tools/harness/run_tests.js            # 16 项，会打线上接口
node tools/harness/run_tests.js --offline  # 只跑不联网的 5 项
PLUGIN_DIR=/解压后的目录 node tools/harness/run_tests.js   # 测打包产物
```

改完代码手动打包：

```bash
cd plugin && zip -X -9 ../hytranslate.bobplugin info.json main.js
```

压缩要进 `plugin/` 目录选文件压，别压整个 `plugin/` 文件夹，否则 `info.json` 落到压缩包下一层，Bob 读不到。调试期也可以把 `plugin` 文件夹改名成 `xxx.bobplugin`，双击就能装。

## 发布

推 `v*` 标签触发 Action，它依次做四件事：校验标签和 `plugin/info.json` 的 `version` 一致、跑离线自检、打包挂到 Release、把新版本写回 `appcast.json` 提交到 main。

```bash
# 1. 改 plugin/info.json 的 version
# 2. 提交
git commit -am "bump 1.1.0"
# 3. 打标签，标签注释会成为 appcast 里的更新说明
git tag -a v1.1.0 -m "修复xxx"
git push origin main v1.1.0
```

`info.json` 的 `appcast` 指向仓库根目录的 `appcast.json`，Bob 靠它检查更新。仓库挂了 `bobplugin` topic，插件列表每天从 `github.com/topics/bobplugin` 抓一次。

## 说明

这个插件调的是「腾讯 Hy 翻译」Chrome 扩展背后的接口，不是腾讯开放平台的官方 API。匿名通道没有服务承诺，接口改版、加风控、下线都有可能，插件里也不存任何账号信息。文本会发到腾讯的服务器，敏感内容别拿它翻。

## 参考

- https://github.com/cdredfox/magpie-hy-translate （MIT，移植来源）
- https://bobtranslate.com/plugin/ （Bob 插件开发文档）
