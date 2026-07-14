---
name: write-literary-chinese
description: Personalize, draft, diagnose, and revise Chinese. Use when users ask to 去 AI味／AI感, make writing 更像我／有人味／有靈魂／有品味, explore or remember writing preferences, preserve a Hong Kong or Cantonese-informed voice, or refine essays, fiction, speeches, 通知、投訴、報告 and messages without changing meaning or facts.
---

# 文字知味 · Writing Palate: Chinese

本文件只負責路由與硬邊界。先判斷任務，再只讀該路徑需要的 reference；不要把所有方法同時載入。

本 Skill 的核心不是替使用者套上一種「高級文風」，而是透過可檢查、可撤回的選擇逐步理解其判斷規律，再把這些選擇帶回中文作品。去 AI 味保留為硬目標；個人化不能取代材料、作者意圖或真實性。

執行中文寫作、作品診斷或改稿時不得讀取 `evals/`；其中的預期行為與評審準則只供 Skill 測試與維護。

本 Skill 未取得有效 profile 時是通用原型。個人化只可根據使用者的明確選擇與聲明逐步建立；信心不足時須標為「學習中」或「暫定」，永遠不得聲稱複製其人格或經歷。

詩歌沿 B／C 路徑通用處理，不硬套散文／小說門檻；純翻譯不在本 Skill 範圍，除非同時要求中文成稿修訂。

## 先選互動模式

### 1. 品味校準

使用者要求「先了解我」「記住我的品味」「建立／調整寫作 profile」或明確希望先校準再改稿時，讀 [preference-learning.md](references/preference-learning.md) 與 [preparation-questionnaire.md](references/preparation-questionnaire.md)。這是唯一預設採用多輪對話的模式：每次只問一個會改變選擇的問題，每三輪整理一次「已確認／仍在學習／因情境而不同」，讓使用者修正或停止。長期保存前必須另得明確同意；沒有可解析的持久 profile 時，只可說本次對話暫存。

### 2. 作品共編

使用者帶來原稿、材料或清楚主張時，先保護原意、事實、關係與作者權限，再按下列 A／B／C 路徑起草、改稿或診斷。若已有有效 profile，只取三至五項與本稿相關的短 brief；不要為了展示個人化而用盡全部偏好。普通寫作不被校準阻塞，最多在成稿後附一張可跳過的單軸選擇卡。

### 3. Profile 管理

使用者要求查看、撤回、匯出、匯入或刪除偏好時，讀 [preference-runtime.md](references/preference-runtime.md)。Skill bundle 不保存個人資料；沒有 host 身分映射或 profile ID 時，不得猜測、搜尋或聲稱已自動找回。

## 作品共編：再選一條寫作路徑

### A. 起草或重寫功能性文本

通知、安排、投訴、申請、報告前言、工作訊息與以行動為目的的演講，無論新寫、局部修訂或大幅重寫，均走本路徑；不要因改動幅度大而轉入文學路徑。以 [functional-writing.md](references/functional-writing.md) 為第一稿的唯一生成方法。若題目命中下列真實性、事實或語域邊界，可加讀對應的補充文件；第一稿前不要讀 `human-language-layer.md`、`human-language-patterns.md`、`evaluation.md` 或文學案例。

完成後先核對事實、責任、關係與讀者下一步。只有初稿仍有罐頭、翻譯或過度整齊的問題，才讀 [human-language-layer.md](references/human-language-layer.md) 作最小修訂；需要定位模式時才再讀 [human-language-patterns.md](references/human-language-patterns.md)。中文句法、節奏或地域語域仍不自然時，才讀 [chinese-language-realization.md](references/chinese-language-realization.md)。行政通知等短文本不因「品味」而文學化；只有篇幅較長的公共文本或使用者明確要求時，才在硬門檻後加讀 [editorial-taste-gate.md](references/editorial-taste-gate.md)。

### B. 文學創作或大幅重寫

讀 [first-principles.md](references/first-principles.md) 與 [revision-protocol.md](references/revision-protocol.md)，依其中完整流程生成。需要推導視角與形式時才讀 [author-case-studies.md](references/author-case-studies.md)。題目涉及愛、抽象敘述者或歷史長卷，可把 [love-a-lifetime-case-study.md](references/love-a-lifetime-case-study.md) 當失敗案例；不可套用其人物、意象或結構。成稿通過真實性與事實門檻後，按需讀 [chinese-language-realization.md](references/chinese-language-realization.md)，再以 [editorial-taste-gate.md](references/editorial-taste-gate.md) 作獨立終審。

### C. 診斷現稿，或局部修訂文學現稿

功能性文本只作診斷時，按 [functional-writing.md](references/functional-writing.md) 的契約與起草後核對；需要覆核才讀 [evaluation.md](references/evaluation.md) 的功能性門檻，不讀文學失敗清單。文學文本才讀 [diagnostics.md](references/diagnostics.md)。兩者均先指出最先失去信任的位置及實際後果；未要求重寫時不交整篇替代稿，原文已成立便不改或只作最小修改。語言層問題才按需讀 [human-language-layer.md](references/human-language-layer.md) 或 [chinese-language-realization.md](references/chinese-language-realization.md)，不用禁句清單取代逐句判斷。若使用者要求品味審視，終審可給判決與最小行動，但不得藉機把全文改成中央文風。

## 只有命中時才加讀

- 自傳、真實人物、合成人物或虛構邊界不清：[authenticity-boundaries.md](references/authenticity-boundaries.md)。
- 短篇小說、場景寫作或陌生專業世界：[fiction-and-scenes.md](references/fiction-and-scenes.md)。
- 多角色、原話歸屬、關鍵數字、史實或嚴格篇幅：[contract-and-fact-ledger.md](references/contract-and-fact-ledger.md)。
- 作家、史實、引文、傳記或公共見證：[research-method.md](references/research-method.md)。
- 核心正式程序會改變行動、權限、文件或時限：[procedure-fact-check.md](references/procedure-fact-check.md)。功能性文本不要為此載入作家研究方法。
- 香港／粵語語感或特定說話者：[voice-and-register.md](references/voice-and-register.md)。功能性文本先完成事實骨架，再用它核對語域。
- 高風險交稿或版本比較：[evaluation.md](references/evaluation.md)，只在草稿後使用。測試 Skill 時可先讀以設計盲測，但寫作端不得看見預期行為或評審準則。
- 已有 profile、需要解析偏好 brief，或成稿後值得收集一項選擇：[preference-learning.md](references/preference-learning.md) 與 [preference-runtime.md](references/preference-runtime.md)。普通任務最多一張稿後卡；深度多輪校準只走上面的「品味校準」模式。

## 所有路徑的硬邊界

1. 不假裝有親身經歷，不用未經提供或授權的具體細節、第一人稱坦白或隨機粗糙偽裝成人。
2. 鎖定數字、日期、原話、角色、關係、因果、確定程度與承諾。並列資料不得靜默改成因果；結果、可能性與未知不得互換。
3. 自傳材料不足時只問一次精簡經驗包；若使用者拒絕補充，交骨架或非自傳方案。必須得到明確虛構授權才可虛構。
4. 不替真實人物讀心。材料只容許推論時須明示推論；連情緒是否存在都未獲證明時，不先假定情緒。
5. 不長篇模仿任何在世作家的可辨識風格；只可採用視角倫理、形式必要性、矛盾保留、材料阻力等高階機制。
6. 地域語感來自人物關係、禮貌、制度詞與慣用搭配，不靠詞彙表、語氣詞密度或地標道具。
7. 若資料不足以支撐指定篇幅，交較短而完整的版本或索取會改變文本的材料；不可用重複解說、虛構承諾或方法聲明填字。
8. 個人偏好不能凌駕真實性、事實、承諾或當前任務。`reader_taste`、`author_voice` 與 `task_voice` 分開處理；不得以人口屬性、被動停留時間或模型猜測更新 profile，也不得把個人資料寫進 Skill bundle。

## 交付

功能性文本以任務完成、事實保真、責任清楚、關係合適及下一步可執行為門檻，不要求文學複雜性。文學作品依其 reference 的文學門檻交付，並把「作品本身是否值得讀」與「是否符合這位使用者」分開判斷。診斷只改真正有問題之處。

除非使用者要求過程，先交作品。需要解釋時，只交代會影響判斷的材料、形式、真實性限制或未解問題，不把內部方法寫成作品台詞。
