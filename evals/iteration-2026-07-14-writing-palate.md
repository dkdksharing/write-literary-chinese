# `write-literary-chinese`「文字知味」定位與校準路由報告

日期：2026-07-14
狀態：Phase 1 完成；跨 task 自動 profile discovery 尚未實作

## 1. 本輪目的

把 Skill 由泛用中文潤稿器重新定位為「先理解使用者的選擇規律，再共同改稿」的中文寫作 Skill，同時保留去 AI 味、事實保真、作者權限與功能文本不被文學化等硬邊界。

顯示名稱改為「文字知味 · Writing Palate: Chinese」；遷移期保留技術 slug `$write-literary-chinese`，避免破壞安裝 symlink、明示調用與既有 profile namespace。

## 2. 路由改動

- 新增「品味校準／作品共編／Profile 管理」三種互動模式。
- 只有使用者明確要求先了解、記住或校準品味時，才啟動多輪對話。
- 深度校準每次只問一題，每三輪整理「已確認／仍在學習／視乎情境」，使用者可隨時停止或轉入寫作。
- 普通寫作先交可用作品，不被問卷阻塞；最多附一張可跳過的稿後比較卡。
- 沒有可解析持久 profile 時，只可說本次對話暫存，不承諾下一個 task 自動記得。

## 3. 驗證

| 驗證 | 結果 |
|---|---|
| Python 狀態測試 | **PASS，21／21** |
| Markdown 相對連結 | **PASS，0 broken** |
| 校準 forward test | **PASS**：先披露 session-only，再只問一題文字類型；沒有提前改稿 |
| 功能文本 forward test | **PASS**：正式通知直接交稿，日期、時段、預約安排及其他服務全部保留；沒有校準題或新增原因 |
| `git diff --check` | **PASS** |

寫作 forward tests 由只讀 `SKILL.md` 及其實際路由 references 的乾淨 agent 執行，沒有讀取 `evals/`。

## 4. 靜態預算

Plugin Eval 維持 **77／100、Grade C、high risk**。description 精簡後 trigger cost 為 81 tokens；invoke cost 由 1,026 增至約 1,145 tokens，仍屬 `good`。主要失分仍是整個 deferred bundle 過大，以及狀態引擎的靜態複雜度；本輪沒有新增 failure。

## 5. 尚未完成

- host identity 到 opaque profile UUID 的自動映射；
- 可審計 consent state、allowed consumers 與 active profile discovery；
- consented exemplar vault；
- 校準、中文寫作與共享 core 的實體拆分；
- PL-H01–H06 與 TL-H01–H04 人類盲測。

因此目前可稱為「已更新定位與多輪校準路由」，不可稱為「已能在所有新 task 自動記住使用者」或「已完全學會使用者風格」。
