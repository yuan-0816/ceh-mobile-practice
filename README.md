# CEH v13 Practice - 手機刷題 PWA

純靜態、手機優先、可離線使用的 CEH 單題閱讀器，可直接部署到 GitHub Pages。

## 目前題庫

- **1112 題**，來源為 `questions/NEW-312-50V13-1112Q.pdf`（PDF Q1–Q1112，編號連續），題庫 id 1–1112 與 PDF 題號一致。
- 全部保留英文原題；目前**尚未提供繁體中文翻譯**。
- 1109 題為 4 個選項；Q630、Q653 為 5 個選項；Q643 為 6 個選項。
- 答案以每題 PDF 的 `Correct Answer: X` 行為準，全部 1112 題都是 `source-verified`。
- PDF 沒有逐題解析，本題庫不自行生成官方解析。
- `topic` 是程式依關鍵字做的近似分類，只是介面輔助，不代表 EC-Council 官方分類。
- 來源 PDF 的明顯缺字與錯字已做最小修正，記錄在 `data/source-questions/manifest.json` 與 `scripts/import_new_bank.py`。
- 舊的 `NEW-CEH-312-50v13-Q740.pdf` 已移到 `old_questions/` 歸檔，不再作為正式題庫來源。

> `source-verified` 只代表「與來源 PDF 的 `Correct Answer:` 行一致」，不代表已獨立驗證每一題的技術正確性。若要做技術事實審核，應另建立 review 流程，不應把推測直接覆蓋來源答案。

## 目前功能

- 單題閱讀、上一題／下一題、輸入題號跳題
- 顯示／隱藏答案
- 標註難題（☆／★，快捷鍵 M），頁首的「刷難題」可切換成只刷你標註的題目
- 隨機模式（頁首「隨機」）：打亂全部題庫順序，同一輪每題只出現一次；做完最後一題按「下一輪」會自動重新洗牌接續下一輪。亂序中可隨時按「重新洗牌」，重新整理或重開後會接續同一份亂序清單與位置
- 深色模式
- 桌機鍵盤左右鍵切題、空白鍵切換答案、M 鍵標註難題
- 記住上次閱讀的題號與刷題模式（全部／難題／隨機）
- 難題清單備份與還原（頁首「⇅ 備份」）：可下載 JSON 備份檔、選擇檔案或貼上題號清單還原
- PWA manifest + Service Worker，可離線重新整理
- 手機優先 Responsive UI

標註的難題保存在瀏覽器 `localStorage`（key：`ceh-marked-questions`），只存在這台裝置，不會上傳。清除瀏覽器資料會一併清除標註，因此建議定期用「⇅ 備份」下載備份檔，並存到 OneDrive 等雲端資料夾，另一台電腦再用「還原」匯入。

每次標註變更時，另外會在 `ceh-marked-questions-history` 保留最近 5 份快照；主資料毀損時會自動改用最新的快照。

亂序清單與目前位置保存在 `ceh-random-session`；關閉隨機模式或重新進入「隨機」時會重新洗牌。

目前**尚未實作**：繁體中文翻譯、學習模式、錯題紀錄、模擬考、正確率統計。README 不再把這些列為已完成功能。

## 難題備份檔格式

「⇅ 備份 → 下載備份檔」會產生 `ceh-marked-YYYY-MM-DD.json`：

```json
{
  "app": "ceh-mobile-practice",
  "kind": "marked-questions",
  "version": 1,
  "exportedAt": "2026-12-13T07:50:15.452Z",
  "questionBank": "NEW-312-50V13-1112Q.pdf",
  "totalQuestions": 1112,
  "markedCount": 138,
  "markedIds": [329, 331, 333]
}
```

還原時三種格式都接受：上表的完整物件、只有 `markedIds` 的物件、或單純的題號陣列（例如 `[329, 331, 333]`）。匯入會自動去除重複、忽略非整數與超出題庫範圍的題號。

- **合併匯入**：聯集，適合把另一台裝置的難題帶過來，不會蓋掉現有標記。
- **用備份取代**：以備份內容完全取代目前清單，需要二次確認。

## 30 秒本機啟動

不要直接雙擊 `index.html`，請用 HTTP Server：

```bash
cd ceh-mobile-practice
uv run python -m http.server 8080
```

電腦瀏覽器開：

```text
http://localhost:8080
```

## 手機測試

手機與電腦在同一 Wi-Fi：

1. Windows 執行 `ipconfig`，找到電腦 IPv4，例如 `192.168.1.20`
2. 啟動：`uv run python -m http.server 8080 --bind 0.0.0.0`
3. 手機開：`http://192.168.1.20:8080`

這樣可以測試手機介面。Service Worker／安裝 PWA 在非 localhost 的純 HTTP LAN 位址可能受瀏覽器限制；正式部署到 HTTPS 後即可正常安裝。

## 正式上線：GitHub Pages

專案已包含 `.github/workflows/pages.yml`，推送到 `main` 後可自動部署：

1. 在 GitHub repository 開啟 **Settings → Pages**
2. 將 **Source** 設為 **GitHub Actions**
3. 推送到 `main`，或在 **Actions → Deploy to GitHub Pages** 手動執行 workflow
4. 部署完成後開啟 `https://yuan-0816.github.io/ceh-mobile-practice/`
5. 用手機瀏覽器開啟 HTTPS 網址，即可「加入主畫面」

部署流程只會發布網站檔案，不會把 `questions/` 或 `old_questions/` 內的來源 PDF 放進 Pages 成品。

## 另一個快速方式：Vercel

此專案完全是靜態網站，不需要 Framework。

- Import Git repository
- Framework Preset: Other
- Build Command: 留空
- Output Directory: `.`

## 題庫資料格式

正式資料：`data/source-questions/NEW-312-50V13-1112Q.json`

```json
{
  "id": 1,
  "sourceQuestionId": 1,
  "question": "English question...",
  "questionZh": "",
  "options": ["A...", "B...", "C...", "D..."],
  "optionsZh": [],
  "correctIndex": 3,
  "answerLetter": "D",
  "answerText": "Option D text",
  "sourceAnswerText": "D",
  "answerStatus": "source-verified",
  "topic": "Network and Perimeter Hacking",
  "source": "NEW-312-50V13-1112Q.pdf"
}
```

- `options` 長度可為 4–6；`correctIndex` 必須落在實際選項範圍內。
- 目前 `questionZh` 與 `optionsZh` 保留空值；未來加入繁中翻譯時再填寫。
- `data/source-questions/manifest.json` 記錄總題數、來源檔名與答案狀態統計。
- 重新匯入題庫：

```bash
uv run --with pymupdf python scripts/import_new_bank.py
```

- 獨立重讀檢查：

```bash
uv run --with pymupdf python scripts/verify_bank.py
```

## 答案與題目檢查

匯入腳本會執行下列檢查，任一項失敗就不會覆寫題庫：

- 題號必須是 1–1112 且連續、唯一，`sourceQuestionId` 與題庫 id 一致。
- 每題必須有 4–6 個非空選項，選項之間不可重複。
- 每題必須恰好有一行 `Correct Answer: X`，且答案字母必須是實際選項之一。
- `correctIndex` 必須對應 `answerLetter`，`answerText` 必須等於 `options[correctIndex]`。
- 題目、選項不可殘留浮水印、`Question #`、`Correct Answer` 等解析雜訊。
- 題目文字不可重複。

`scripts/verify_bank.py` 會用獨立程式路徑重新讀取 `NEW-312-50V13-1112Q.pdf`，逐題比對 1112 題的題目、選項與答案，包括 `answerLetter`、`sourceAnswerText`、`correctIndex`、`answerText` 是否與 PDF 的 `Correct Answer: X` 行及其對應選項一致，也會檢查 manifest 與前端載入設定。

## 下一版建議

1. 對 1112 題做技術事實審核，將有爭議的答案標記為 `review-needed`，不直接覆蓋來源。
2. 加入繁體中文翻譯（`questionZh`／`optionsZh`），保留英文原題。
3. 實作學習模式、錯題／收藏複習與模擬考。
4. 加入 Domain 篩選與真正的 spaced repetition。
5. 若需要跨裝置自動同步（不用手動備份），再評估 Chrome 擴充功能搭配 `chrome.storage.sync`。
