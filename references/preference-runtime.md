# 個人偏好狀態引擎：執行契約

本文件把 [preference-learning.md](preference-learning.md) 的編輯原則接到可執行狀態。引擎只保存已確認的結構化選擇，不生成 A／B 文句、不判斷文章好壞，也不自行判定兩個選項是否語義等值。

實作與格式：

- [taste_profile.py](../scripts/taste_profile.py)：Python 3、macOS／POSIX 本機狀態引擎；
- [choice-event-v1.schema.json](../schemas/choice-event-v1.schema.json)：事件結構；
- [taste-profile-v1.schema.json](../schemas/taste-profile-v1.schema.json)：派生快照結構。

## 1. 主機整合的責任邊界

主機先完成以下事項，才可讀寫長期 profile：

1. 取得使用者對「長期記住」的明確同意；未同意時不得建立磁碟 profile。
2. 把已驗證的使用者身分映射至一個隨機、canonical 小寫 UUID。不得以姓名、電郵或文章標題作 `profile_id`，也不得讓不受信任的客戶端任意指定另一人的 UUID。
3. 為每次作品產生 canonical UUID `task_id`；同一作品的多次選擇沿用同一 ID，避免把一次任務冒充多次跨任務證據。
4. 在寫入前驗證 A／B 同義、單軸、事實不漂移。狀態引擎看不到候選全文，不能代替這道語義閘門。
5. 只在使用者明確確認後，把選擇、聲明或「這次改動代表我的風格」寫入；被動接受、停留時間與模型猜測不進引擎。
6. 主機自行負責身分驗證、profile ownership、跨使用者授權、多裝置同步、保留期限、配額與速率限制。本地 UUID 與檔案權限不能取代這些控制。

## 2. 一次完整流程

### 2.1 建立

全域參數 `--root`、`--session-only` 必須放在 command 前。省略 `--profile-id` 時，`init` 會產生新的 UUID：

```bash
python3 scripts/taste_profile.py init
python3 scripts/taste_profile.py --root /approved/profile/root init
```

預設長期位置是：

```text
${CODEX_HOME:-~/.codex}/user-data/write-literary-chinese/profiles/<profile-uuid>/
```

引擎使用 700 目錄、600 檔案、追加式 JSONL、檔案鎖、同步落盤與原子快照。profile、event 與 task ID 均須為 canonical 小寫 UUID。

### 2.2 寫作前解析

主機按當前語言、層次及情境呼叫 `resolve`，再把結果濃縮成最多三至五項、確實會改變本稿的 brief：

```bash
python3 scripts/taste_profile.py resolve \
  --profile-id <profile-uuid> \
  --language zh-HK \
  --layer author_voice \
  --context genre=essay \
  --context audience_relation=public \
  --default explanation_level=balanced
```

優先序固定為：

```text
hard_truth
→ current_task
→ context_explicit
→ context_repeated_choices
→ same-language global_profile
→ generic_default
```

`--hard`、`--task` 與 `--default` 只接受該語言 registry 內的 `axis=value`。中文證據不會 fallback 至英文；`reader_taste`、`author_voice`、`task_voice` 也不互相 fallback。`task_voice` 只有使用者明確要求保存時才可寫入長期 profile。

### 2.3 選擇後寫入

先交成稿，再展示一張符合 [preference-learning.md](preference-learning.md) 的比較卡；主機確認配對有效及儲存範圍後才執行：

```bash
python3 scripts/taste_profile.py record-choice \
  --profile-id <profile-uuid> \
  --language zh-HK \
  --layer author_voice \
  --axis explanation_level \
  --a-value restrained \
  --b-value explicit \
  --choice a \
  --task-id <task-uuid> \
  --context genre=essay \
  --context audience_relation=public
```

明確規則或進階回答經使用者確認後，可用 `record-declaration`；相反聲明會同時保留並標記 `needs_recheck`，不採最新一次覆蓋。`skip`／`no_preference` 可供審計，但不產生方向性權重。

## 3. v1 registry

語言分支只有 `zh-Hant`、`zh-HK`、`yue`、`en`。中文共同軸向為：

```text
density, sentence_rhythm, register, narrative_distance, directness,
imagery, emotional_temperature, structure, humor, ending_closure,
explanation_level, allusion_density
```

`zh-HK` 另有 `regional_marking`；`yue` 另有 `cantonese_marking`。英文只提供獨立狀態分支所需的初始軸向，其中 `sentence_cadence`、`lexical_register` 取代中文的節奏／詞彙層級軸；這不等於英文寫作版已完成。

情境鍵只接受：

```text
genre, audience_relation, channel, stakes, region, purpose
```

精確值以 [taste_profile.py](../scripts/taste_profile.py) 的 `AXIS_REGISTRY` 與 `CONTEXT_REGISTRY` 為 v1 權威來源。未知鍵、未知值、自由文字、無空格的金絲雀字串及非 UUID task label 一律拒絕。擴充 registry 必須提升 `axis_schema_version` 並設計遷移，不能靜默改義。

## 4. session-only 的誠實邊界

CLI 的 `--session-only` 每次執行都建立新的記憶體，因此只在該單一 command 內存在；另一個 CLI command 不會看見上一次狀態。需要在同一對話持續暫存時，主機必須嵌入 `TasteProfileStore(..., session_only=True, session_state=caller_owned_mapping)`，並在該對話重用同一份 `session_state`。

如果主機沒有這種 caller-owned state，就只在對話上下文中處理當次選擇，並明說關閉任務後不會保留；不可用 CLI command-local 狀態假裝已記住。

## 5. 目前可用的控制

v1 直接支援：

- `status`：查看事件計數、語言分支、情境、狀態、信心及 `needs_recheck`；逐項事件由匯出包追溯；
- `undo --target-event-id ...`：追加撤回事實並重建快照，不無痕改寫舊事件；
- `export --output ...`：匯出 features-only 可攜包；
- `import --input ...`：完整驗證後，以 event ID 冪等合併；上限 2,000 個事件，CLI 檔案上限 10 MiB；
- `rebuild`、`doctor`：由事件重建及檢查快照／權限；
- `delete --yes`：刪除整個本地 profile；
- `migrate`：v1 只作明示的 current-schema no-op，不聲稱已有舊格式遷移或備份。

v1 **未**實作匯入預覽／取代、按軸或情境局部清除、暫停長期學習、損壞行自動隔離、舊 schema 遷移、同步或已保存例句。介面在這些功能完成前不得顯示成可用；若產品需要，應作下一個獨立版本，而不是由 agent 假裝執行。

## 6. 校準狀態

引擎只會產生 `generic`、`learning`、`provisional`、`stable_in_context`。達到 20 個有效比較及三個情境，只會標記 `eligible_for_blind_test: true`；`validated` 在 v1 永遠是 false。真正的廣泛校準必須另做未見題目與人類盲測，不能由事件數自動宣布。

同一情境選擇互相拉扯且一致率不足 80%，或明確聲明互相衝突時，該軸標記 `needs_recheck`，不會套用字母排序產生的假勝者；只有硬性事實或本次明示仍可暫時覆蓋。

## 7. 輸出與錯誤

所有 CLI 成功輸出是 JSON，exit code 0；可預期的輸入、格式、路徑或資料錯誤輸出 JSON 至 stderr，exit code 2。不要把絕對 profile 路徑或其他使用者是否存在的資訊回傳給未授權客戶端。
