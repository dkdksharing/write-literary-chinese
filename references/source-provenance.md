# 方法來源與取捨

本 Skill 的生成核心仍是「生命壓力、雙重真相、材料阻力、形式必要性與不可逆代價」。2026-07-11 的人話層修訂參考了下列兩個 MIT 授權專案，但沒有把其規則表直接複製為文學禁令。

## `speak-human-tw`

- 來源：[Raymondhou0917/speak-human-tw](https://github.com/Raymondhou0917/speak-human-tw)，審讀 commit `eade2c93fa82f002929c2c78633b369147cd68c5`。
- 借鑑：先鎖定不可漂移的事實；模式優先、詞表兜底；每項應改模式配不可誤殺反例；區分清理 AI 痕跡與真正的人味；作者材料不足時不可代編人生。
- 不移植：台灣詞彙零容忍、句式／破折號硬配額、所有場景強制兩輪確認，以及把第一人稱或不完整結尾當成人味保證。

## `humanizer-zh`

- 來源：[op7418/humanizer-zh](https://github.com/op7418/humanizer-zh)，審讀 commit `91f3d394db8419c20d67ebe22a96cf8fee0a404b`。
- 該專案說明其核心譯自 `blader/humanizer`，快速檢查與評分參考 `hardikpandya/stop-slop`，模式來源追溯至 Wikipedia 社群的 `Signs of AI writing`。
- 借鑑：把空洞意義提升、模糊歸屬、公式結構、同義詞循環、協作殘留與通用積極結論視為可檢查的表層家族；以直接度、節奏、讀者信任、真實感與精簡度提醒人工評審。
- 不移植：英語限定模式、把「兩項勝過三項」等偏好變成普遍規則、為了具體而補寫原文沒有的數字／履歷／第一人稱經歷，以及把可引用句一概視為問題。

## 主動偏好學習與個人化

- [Bergström 等，*Active preference learning for ordering items in- and out-of-sample*（NeurIPS 2024）](https://papers.nips.cc/paper_files/paper/2024/hash/8443219a991f068c34d9491ad68ffa94-Abstract-Conference.html) 說明：主觀項目難以用絕對分數穩定評定時，成對比較較合適；按不確定性與項目 context 主動選題，可比窮舉比較更節省標註。
- [Mahmud 等，*MAPLE*（AAAI 2025）](https://ojs.aaai.org/index.php/AAAI/article/view/34964) 把自然語言回饋與成對排序放在同一偏好框架，並以「資訊量高而容易回答」作主動提問目標。
- [Dey 等，*GRAVITY*（EACL 2026）](https://aclanthology.org/2026.eacl-long.348/) 顯示 profile-grounded preference pairs 可令個人化生成有別於單次 prompt conditioning；該研究以合成 profile、人口文化及心理特徵建立偏好資料。

本 Skill 採納「小量成對選擇、context 分層、向不確定而高影響的軸提問」；不採納以人口、文化或心理量表推斷個人，亦不以被動互動紀錄或合成偏好更新 profile。這些拒絕是隱私與可追責設計，不是上述研究的結論。初版只保存可讀的選擇事件與衍生特徵，不微調模型權重；每次更新可撤銷、匯出與刪除。

## 中文語言實現

- [Pu，*Beyond explicit references*（2023）](https://doi.org/10.1075/lfab.18.04pu) 從篇章連貫與認知可及性解釋零形回指，提醒省略必須由可復原指稱支撐，而不是把「中文含蓄」當作任意缺主語的許可。
- [Hu、Li、Kübler，*Detecting Syntactic Features of Translated Chinese*（2018）](https://aclanthology.org/W18-1603/) 以語料顯示譯入中文與原生中文在代詞、定語及並列等句法分佈上可被區分，支持把翻譯腔視為句法與篇章問題，而不只是一張禁詞表。

據此建立的 [chinese-language-realization.md](chinese-language-realization.md) 檢查話題鏈、可復原省略、因果、節奏、文白與地域語域。這是可操作的寫作推導，不宣稱每篇中文都應省略主語、意合勝過形合，或所有英語都採相反機制；具體文本、體裁與讀者關係永遠優先。

## 綜合後的方法

既有專案主要回答「哪些語言模式經常暴露模型的平均化傾向」；新增研究則補上「怎樣用低負擔選擇學習個別差異」和「中文如何在篇章中實現指稱與節奏」。整合後形成四層：

1. **真實與生成層**：真實性邊界 → 壓力 → 雙重真相 → 材料阻力 → 必要形式 → 初稿。
2. **中文實現與人話層**：保護清單 → 指稱與因果 → 說話者與言語動作 → 語域及節奏 → 表層模式 → 朗讀與差異核對。
3. **編輯品味層**：在硬門檻後獨立判斷作品是否值得讀；可要求修訂、回復、重建或暫停，但不能直接把作者改成中央 house style。
4. **個人偏好層**：把 `reader_taste`、`author_voice`、`task_voice` 分開，只用明確選擇與聲明建立有 context、有信心標記的 profile。

功能性文本另採取階段隔離：先以 [functional-writing.md](functional-writing.md) 完成正向言語行動，再在確有需要時載入負向模式審計。這是測試後加入的修正：負向例句與禁項若在起草前進入上下文，模型可能把審計語言誤寫成說話者的自我聲明。

未來英文版只共用事件格式、權限、撤銷和衝突處理等狀態引擎；英文的語言軸、選擇題庫、母語例子與評估集必須另建。中文選擇最多成為待驗假設，不能自動更新英文偏好。

核心取捨是：

> 人味不是在文字上撒入不完美，而是讓每個顯眼選擇受到一個具體生命、場景或材料的約束。

兩個 repository 均採 MIT License；`humanizer-zh` 同時說明其材料可追溯至 Wikipedia 的 `Signs of AI writing`，而 Wikipedia 文字另受 CC BY-SA 條款約束。若日後直接複製任何來源的實質規則文字、表格或範例，須重新核對並履行相應授權；本次只以全新結構與措辭獨立推導高階方法，仍保留來源致謝以便追溯。
