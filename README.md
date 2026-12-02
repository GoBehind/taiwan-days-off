# 台灣休假日 ICS 訂閱

GoBehind 專用公開訂閱服務。固定網址：

https://gobehind.github.io/taiwan-days-off/taiwan-days-off.ics

Apple 訂閱連結：webcal://gobehind.github.io/taiwan-days-off/taiwan-days-off.ics

## 資料與驗證

只使用[行政院人事行政總處資料集 14718](https://data.gov.tw/dataset/14718) 的逐日 CSV（非 Google 匯入版）。`是否放假=2` 才建立事件，`0` 一律排除，因此週六補班不會被週末規則誤加回。每年驗證 365/366 個唯一且完整日期、星期、欄位及旗標，再驗證休假數。2025 修正版 118 日，2026 120 日，2027 121 日；CSV 實算與官方公告交叉確認：

- https://www.dgpa.gov.tw/information?pid=12574&uid=83
- https://www.dgpa.gov.tw/information?pid=12983&uid=82
- https://www.dgpa.gov.tw/FileConversion?filename=dgpa%2Ffiles%2F202507%2Fdc5de28c-f052-4b70-9ec0-96a398d10b7c.pdf&name=11406重要行事紀錄一覽表.pdf&nfix=

原始 CSV 保存在 data，來源連結及 SHA256 保存在 public/status.json。新年度從官方目錄自動發現，不必改年分；僅發布完整官方年度，保留自 2025 年起的歷年資料。目前總計 359 個事件。新年度先檢查完整性、星期、旗標及 100–135 天合理範圍；這個範圍只是異常防護，並非官方天數確認。已核對年度採嚴格天數驗證，若官方修訂導致總數不同需人工核對後更新 EXPECTED；未核對年度會在 status 中顯示逐日計算總數。

## 更新與失敗處理

GitHub Actions 每日台灣時間 06:17（可能排隊延遲），也可手動執行。先測試，再下載全部年度，在記憶體完成驗證，最後才寫入及提交。任一年度下載/解析/完整性/已核對天數驗證失敗，workflow 失敗且不部署，Pages 留在上次成功版本；歷年資料意外從目錄消失也停止發布。部署失敗時舊 Pages 仍有效，下次執行再試。每次成功檢查提交日期紀錄，避免公開 repo 長期無活動導致定時 workflow 停用。可在 Actions 查看失敗通知及手動重跑。GitHub 平台停機、帳號停用或網站結構改版仍需維護。

## ICS

一日期一個 VEVENT；UID 僅取決於日期與固定命名空間，名稱變更也不改 UID。全天 DTSTART、排他 DTEND（次日）、CRLF、UTF-8 75 octet 折行、文字跳脫。無 VALARM，並設 X-APPLE-DEFAULT-ALARM:FALSE、TRANSP:TRANSPARENT。若裝置有預設提醒，仍請關閉此訂閱的事件提示。未變更內容時保持時間戳不變。

## Apple iCloud 訂閱

Mac「行事曆」→「檔案」→「新增行事曆訂閱」，貼上固定 HTTPS 網址 →「訂閱」，位置選 **iCloud**，自動更新選每天，移除提示／關閉事件提示。

iPhone「行事曆」→「行事曆」→「加入行事曆」→「加入訂閱行事曆」，貼網址，依版本點「尋找」或「訂閱」，帳號選 **iCloud**，關閉事件提示後完成。同 Apple 帳號的裝置會同步，勿重複加入。這是訂閱，不是下載後匯入。舊 TW Holidays 或 Apple 台灣節日可隱藏或取消訂閱避免跨來源重複。

Apple 官方：https://support.apple.com/zh-tw/102301

## 本機執行

Python 3.12+，無額外依賴：

```
python -m unittest -v
python calendar_service.py
python calendar_service.py --offline
```

Pages 設定 Source 為 GitHub Actions。只部署 public 目錄。

## 適用範圍及授權

政府行政機關辦公日曆；不包含颱風臨時停班、個別企業／族群／特殊機關休假。官方資料按政府資料開放授權條款第 1 版使用：https://data.gov.tw/license 。資料來源為行政院人事行政總處；本服務轉換為 ICS，非官方發布的 ICS。程式碼 MIT，見 LICENSE。
