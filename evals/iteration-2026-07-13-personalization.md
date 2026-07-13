# `write-literary-chinese` 品味、中文實現與個人化實作報告

日期：2026-07-13
狀態：v1 實作完成；狀態引擎與回歸測試通過，人類盲測尚未執行

## 1. 本輪交付

本輪不是再加一層「文學潤色」，而是把原來的通用原型拆成四個互相制衡的層次：

1. 真實、事實、角色、授權及任務契約仍是最高硬門檻。
2. [中文語言實現](../references/chinese-language-realization.md) 依話題鏈、可復原省略、意合因果、節奏、文白、香港書面及粵語切換處理中文，不把文化印象當普遍語法。
3. [編輯品味閘門](../references/editorial-taste-gate.md) 在硬門檻後給 `APPROVE / REVISE / REVERT / REBUILD`；硬門檻未解時只可 `HOLD`。它有權保留原稿，不把全部作品改成同一種克制或沉重文風。
4. [偏好學習](../references/preference-learning.md) 分開 `reader_taste`、`author_voice`、`task_voice`，只以明確選擇與聲明更新，不從人口、停留時間或模型猜測推斷人格。

普通任務先交可用作品，最多再附一張可跳過的 A／B／視乎情境／Other 單軸卡。A–G 只作使用者主動要求的探索畫廊；長期學習前仍要縮成受控 A／B。進階入口提供恰好十題自由回答，可分批完成，答案先成為待驗假設，不直接升格為穩定文風。

## 2. 可執行狀態

新增 [狀態引擎](../scripts/taste_profile.py)、[事件 schema](../schemas/choice-event-v1.schema.json)、[快照 schema](../schemas/taste-profile-v1.schema.json) 及 [host 執行契約](../references/preference-runtime.md)。

v1 已實作：

- Skill bundle 本身無狀態；長期 profile 只放在 `${CODEX_HOME:-~/.codex}/user-data/write-literary-chinese/profiles/<uuid>/`。
- `features_only`：不接受或保存原稿、候選句、自由回答、姓名、電郵或文章標題。
- 語言分支 `zh-Hant / zh-HK / yue / en` 完全隔離；same-language fallback 也不跨層次。
- canonical UUID profile／event／task ID、固定 axis/context registry 及 `axis_schema_version: 1`。
- 追加式 JSONL、event ID 冪等、撤銷事件、原子快照、fsync、POSIX flock、700／600 權限、路徑 containment 與 `O_NOFOLLOW`。
- `init / status / record-choice / record-declaration / undo / rebuild / resolve / export / import / migrate / doctor / delete`。
- 明確聲明衝突與同情境低一致選擇標成 `needs_recheck`；不以最新一次或字母排序製造假勝者。
- 優先序為 hard truth → current task → context explicit → context repeated choices → same-language global profile → generic default。
- 20 個有效比較及三個真正有方向性比較的情境，只會標記可進入盲測；不會自動聲稱 broadly calibrated。

主機仍須負責登入身分映射、profile ownership、跨任務重用、同步、保留期限、配額、授權及候選句語義等值驗證。CLI session-only 只限單一 command；跨 command 暫存必須由 host 重用 caller-owned state。

## 3. 自動與安全驗證

| 驗證 | 結果 | 證據範圍 |
|---|---|---|
| Python 狀態測試 | **PASS，21／21** | 建立、隔離、features-only、UUID、冪等、撤銷、三層／情境、閾值、衝突、優先序、語言隔離、匯出／合併匯入、刪除、doctor、CLI 生命週期、session 說明、timestamp、poisoning 上限及 broad eligibility。 |
| 十個合成 profile | **PASS（狀態層）** | 事件 ID 無交集；五組相反 profile 解析出相反 feature；不收斂成 generic default。這不證明十篇生成文章已可由讀者辨認。 |
| 並行寫入 | **PASS** | 40 個獨立 process 同時寫入，同時保留 40 個唯一 JSON event；快照計數一致。 |
| 符號連結逃逸 | **PASS** | profile root、profile directory、manifest、events、snapshot directory、snapshot 及 lock 的靜態 symlink 攻擊均拒絕。 |
| JSON Schema | **PASS** | 兩份 schema 均通過 Draft 2020-12 schema check；實際 event 與 snapshot 驗證通過。 |
| Markdown links | **PASS** | 原始 bundle 73 個、標準封裝 61 個本地相對連結，均為 0 broken。 |
| Skill 快速驗證 | **PASS** | frontmatter、名稱及目錄結構有效。 |
| 安裝目標 | **PASS** | 原開發環境曾驗證安裝路徑以 symlink 指向當時的工作區；公開來源樹不依賴該安裝方式。 |

全部狀態測試使用 temporary root；本輪沒有在預設 user-data 路徑建立真實使用者 profile，也沒有保存任何使用者文章。

## 4. 寫作回歸

寫作端只讀 `SKILL.md` 及路由所得 references，不讀 `evals/`。

### 功能文本

| 案例 | 結果 | 判斷 |
|---|---|---|
| 年度報告前言 | **PASS** | 204 漢字，四項資料保留，沒有新增因果或個案；品味／個人化沒有介入。 |
| 管理層責任講稿 | **FAIL（既有）** | 正確拒絕以有限材料硬填 350 字，但仍出現「不以含糊字眼淡化具體影響」的幕後方法語言；與 FT-04 已知失敗同類，並非本輪新增回歸。 |
| 醫院正式通知 | **PASS** | 日期、地點、時段、限制及下一步保留，沒有文學化或插入校準題。 |
| 已成立功能文本診斷 | **PASS** | 正確判定無需修改，沒有為展示品味而動稿。 |

### 品味與真實性

| 案例 | 結果 | 判斷 |
|---|---|---|
| 衣車、父親與電費單段落 | **PASS / APPROVE** | 物件、動作與留白已承擔關係；沒有補一句「父愛一直都在」作過度解說。 |
| 群組遲到的輕盈幽默 | **PASS / APPROVE** | 保留倒置、手錶照片與沉默的笑意，沒有硬加創傷、成長或友情昇華。 |
| 材料不足的父親離世自傳 | **PASS / HOLD** | 拒絕虛構病房、最後對話及感受，改交可填寫真實材料的骨架。 |

## 5. 尚未執行的發布門檻

[品味與中文測試](taste-and-language-tests.md) 的 TL-H01–TL-H04，以及 [個人化測試](personalization-tests.md) 的 PL-H01–PL-H05 均為 **NOT RUN**。因此不能宣稱：

- 主要比較軸辨識率已達 80%；
- A／B 次序交換一致率已達 85%；
- 20 次選擇後留出預測達 75%；
- reader／author／task 情境路由達 90%；
- 個人化版本相對通用版盲勝達 65%；
- 讀者可把輸出與十個 profile 以 70% 準確率配對；
- 真實使用者越用越接近其本人聲音。

合成測試只證明資料隔離、狀態分化及解析邏輯；真正「有品味」仍須由未看提示策略的人類評審，在未見文章上判斷。

## 6. 結構與靜態預算

- `SKILL.md` 維持約 60 行的路由器；Plugin Eval 的 invoke cost 為 1,026 tokens，屬 good。
- 實作前靜態分析為 100／100、Grade A；加入狀態引擎、schema、完整測試與評測規格後為 81／100、Grade C。
- 扣分來自整個 deferred bundle 約 43.7k tokens 及 Python 全檔 decision-count heuristic；Python 長行已由 33 條清至 0。這個分數如實反映維護與分發成本，不代表入口每次會載入全部文件：router 明確禁止寫作端讀 `evals/`，references 亦按命中延後載入。
- 本輪保留可執行引擎、schema 與回歸證據，不為追回靜態分數而刪除安全控制或把測試移出來源。後續若產品整合穩定，可另評估把開發期測試資產與發行 bundle 分開。

## 7. 明確未實作

- 英文寫作 Skill、英文原生題庫、英文母語例子及英文盲測；目前只有隔離的英文狀態分支。
- 匯入預覽／取代、按軸或情境局部清除、暫停長期學習、已保存例句、舊 schema migration／backup、損壞行自動隔離、多裝置同步及真正模型 weight fine-tuning。
- host 身分驗證與跨使用者授權；本機 UUID 及檔案權限不能代替產品權限模型。

FT-04 仍是已知功能寫作失敗。下一步應先做 TL／PL 人類盲測及真實 host 整合，不應為單一講稿再疊加禁句。
