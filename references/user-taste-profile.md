# 使用者品味檔案：v1 靜態規格

## 本檔案的角色

本檔案只定義 profile 的欄位、狀態與解讀規則。它不是任何人的 profile，也不得加入真實選擇、姓名、文章、正反例或推斷。個人資料只可依 [preference-runtime.md](preference-runtime.md) 儲存在 Skill 套件以外；因此複製、發布或升級這個 Skill，不會複製或覆寫使用者品味。

初始狀態一律是：

> **generic：尚未完成個人校準。**

這只表示使用通用寫作判斷，不表示使用者沒有品味，也不表示系統可從聊天內容暗中建立其人格。

## 1. v1 儲存結構

manifest 與派生快照分開。以下只作欄位示意：

```yaml
manifest:
  schema_version: 1
  axis_schema_version: 1
  profile_id: canonical-random-uuid
  storage_mode: features_only
  created_at: timestamp

snapshot:
  persistence: persistent | session_only
  languages:
    zh-Hant:
      axis_schema_version: 1
      layers:
        reader_taste:
          contexts: {}
        author_voice:
          contexts: {}
        task_voice:      # 主機只有在使用者明確要求保存時才可寫入
          contexts: {}
```

`zh-HK`、`yue`、`en` 若存在，使用同一層 wrapper，但各自保留 `axis_schema_version`、layers 與證據；英文不承接任何中文權重。`session_only` 是持久性，不是 `storage_mode`。v1 只支援 `features_only`，不保存原稿、候選句、自由回答或例句；consented exemplars、learning pause 及同步尚未實作，不能寫進 v1 profile 假裝可用。

三個層次的定義：

| 層次 | 問題 | 預設生命週期 |
|---|---|---|
| `reader_taste` | 我作為讀者／編輯認為甚麼值得讀？ | 可跨任務，但受情境限制 |
| `author_voice` | 我自己的作品希望如何觀看、推進和停止？ | 可跨任務，但受體裁與讀者限制 |
| `task_voice` | 這一次要用甚麼語氣完成甚麼關係動作？ | 只限當前任務；明確要求才保存規則 |

不得因 `reader_taste` 偏好某種文學作品，便自動把 `author_voice` 或工作訊息改成同一風格。

## 2. 語言與情境 registry

語言只接受 `zh-Hant`、`zh-HK`、`yue`、`en`。每項事件另可帶以下零至六個情境鍵：

```yaml
genre: essay | memoir | fiction | poetry | speech | letter | review |
       commentary | social_post | workplace | functional | translation
audience_relation: private | public | professional | family | peer |
                   supervisor | client | intimate | general | specialist
channel: long_form | short_form | spoken | print | digital | message
stakes: low | medium | high
region: taiwan | hong_kong | mainland | overseas | global
purpose: inform | narrate | persuade | explain | request | refuse | report |
         reflect | entertain | commemorate
```

不知道的欄位直接省略，不可填自由文字或 `unspecified`，也不可自行用人口資料補齊。`language` 是獨立頂層分支，不放進 context；書面層級是可學軸向，不與地域身份混成 context。情境的用途是保留差異，不是為使用者貼身份標籤。

## 3. 軸向記錄

每條軸向只描述一組可觀察選擇，不以作家名字或價值詞命名：

```yaml
axis_id: explanation_level
preference: restrained | balanced | explicit | null
status: generic | learning | provisional | stable_in_context
confidence: 0..1
comparison_count: integer
needs_recheck: true | false
values:
  restrained:
    weight: number
    count: integer
    task_ids: [uuid, ...]
declaration:
  status: confirmed | needs_recheck
```

中文共同軸向為：`density`、`sentence_rhythm`、`register`、`narrative_distance`、`directness`、`imagery`、`emotional_temperature`、`structure`、`humor`、`ending_closure`、`explanation_level`、`allusion_density`。`zh-HK` 另有 `regional_marking`，`yue` 另有 `cantonese_marking`。

英文分支使用獨立 registry，其中 `sentence_cadence` 與 `lexical_register` 取代相應中文軸；它只避免狀態交叉污染，不表示英文寫作方法已完成。精確值以 [preference-runtime.md](preference-runtime.md) 指向的 v1 registry 為準。詞頻、口頭禪和作家相似度不能單獨成為人格欄位。

## 4. 狀態機

| 狀態 | 最低證據 | 可做甚麼 |
|---|---|---|
| `generic` | 沒有方向性證據 | 只用通用安全預設 |
| `learning` | 有選擇但未達暫定門檻，或同情境證據互相拉扯 | 顯示觀察，不主動套用 |
| `provisional` | 同向至少 3 次、至少 2 個任務、約 80% 一致 | 僅在相近情境輕量套用，標明暫定 |
| `stable_in_context` | 至少 6 次、至少 3 個任務、約 80% 一致 | 可在該情境作預設，當前指示優先 |

十次來自同一篇文章的選擇仍只是一個任務。狀態可以下降；撤銷事件或相同情境出現反向證據時，應重算而非保住高標籤。

`broadly_calibrated` 不是 v1 自動狀態。20 個有效比較並覆蓋至少 3 個情境，只令 `eligible_for_blind_test` 成為 true；未見題目與人類盲測未完成前，`validated` 保持 false。

## 5. 事件來源

快照中的每項數字必須能回溯至事件：

- 受控 A／B 選擇；
- 使用者逐段標註、再確認為偏好的正反例；
- 使用者明確確認代表個人風格的手動改寫；
- 使用者直接聲明的偏好、例外或適用範圍；
- 撤銷事件。

未回覆、跳過、普通聊天、被動接受、模型推斷及系統自己生成的候選版本，預設都不是方向性事件。`features_only` 模式只保存 registry 內的軸向、方向、情境、UUID、權重與時間，不保存原文或自由回答。

匯入、刪除與 v1 no-op migrate 是生命週期操作，不偽裝成偏好證據。引擎匯入既有事件並重建快照；不把「匯入了一次」增加成一票。

## 6. 衝突表示法

不要把相反選擇平均成「中等」。依序處理：

1. 檢查是否分屬 `reader_taste`、`author_voice` 或 `task_voice`。
2. 檢查體裁、讀者關係、目的、地域或語言是否不同。
3. 若可解釋，保留兩條情境分支。
4. 若同一情境仍衝突，降低信心並標記 `needs_recheck`。
5. 下一個適合的任務才提出一張受控比較卡，不即時連問。

同情境方向一致率不足約 80%，不得用字母或詞彙排序選出假勝者。相反的明確聲明也全部保留；衝突未解前，不得退而套用同範圍內較低優先序的重複選擇。硬性事實及本次明示仍可暫時優先。

profile 應能表達「公開評論喜歡直接；家人訊息需要含蓄」這類有條件的品味，而不是把使用者壓成單一風格座標。

## 7. 套用輸出

每次讀取 profile 時，內部只產生一份短 brief：

```text
適用層次：author_voice
適用情境：zh-HK / essay / public
穩定偏好：最多三項，附狀態與證據量
暫定偏好：最多兩項，不能壓過本次指示
衝突／勿套用：列明 needs_recheck 與不適用情境
資料狀態：persistent 或 session_only；最後更新時間
```

不要把整個事件紀錄塞入寫作提示，也不要為了「用盡 profile」把所有偏好同時表演出來。只有會改變本稿選擇的三至五項進入工作紙。

## 8. 個人校準的誠實說法

可以說：

- 「在三次香港書面評論中，你都選擇較少作者解說的版本。」
- 「這項偏好仍在 learning，今次不會自動套用。」
- 「你在家庭訊息和公開文章的直接程度相反，已分開處理。」

不可說：

- 「我已完全掌握你的聲音。」
- 「你天生是含蓄／高級／冷峻的人。」
- 「我從你的所有文章學會了你」，若沒有明確同意和可追溯事件。

即使外部盲測日後確認可作較廣泛預測，也只描述可觀察的選擇規律。作品的生命仍來自當次材料、限制與責任，不來自 profile 標籤。
