# 台股每日選股研究站 V2

## 網站功能
- 上市 TWSE＋上櫃 TPEx 全市場盤後行情。
- 個股與 ETF 分開分類及統計。
- 穩健／高度成長／配息穩定三種策略。
- 依財務欄位計分；缺少基本面資料時明確標示，不以行情資料假造財務評分。
- 響應式網頁，適用手機與電腦。

## GitHub Pages 雲端網站設定
1. 開啟此 Repository 的 Settings → Pages。
2. 在 Build and deployment 選擇 Deploy from a branch。
3. Branch 選 main，資料夾選 / (root)，按 Save。
4. 等待 GitHub Pages 完成發布。
5. 網站網址為：https://kkshum.github.io/tw-stock-research/

## 每日盤後更新
GitHub Actions 工作流程 Daily Taiwan market refresh：
- 週一至週五 UTC 10:30（台灣時間 18:30）執行。
- 每次抓取 TWSE 與 TPEx 最新收盤行情，檢查回傳筆數及兩市場交易日期。
- 成功後更新 data/latest.json。
- 可在 Actions 分頁手動執行 Run workflow。
- GitHub 排程可能延遲，且非交易日不會有新的收盤資料。

## 資料來源
- TWSE OpenAPI 上市行情：https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL
- TPEx OpenAPI 上櫃行情：https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes
- TWSE OpenAPI 規格：https://openapi.twse.com.tw/v1/swagger.json
- TPEx OpenAPI 規格：https://www.tpex.org.tw/openapi/swagger.json

## 基本面資料補充（必要）
官方免費盤後行情不等於完整財報。EPS 五年趨勢、ROE、負債比、連續配息、ETF 規模、費用率、折溢價等欄位，需在 data/fundamentals.csv 填入已核實資料後，才會產生有意義的基本面評分。

欄位：
code,roe5,revenue_yoy,eps_positive_years,dividend_years,payout,debt_ratio,profit_margin_positive,eps_trend_up,aum_billion,avg_volume_lots,fee_pct,premium_pct,distribution_yield,beats_0050_2y,listed_years,holdings_diversified

百分比請填數字（例如 15 代表 15%）；布林欄位填 true 或 false。個股及 ETF 使用相同的 code 欄位；未填欄位會顯示缺漏，不會自動推估。

## 重要限制
- ETF 代號採 00 開頭規則初步分類；正式投資使用前應以 TWSE／TPEx 官方 ETF 主檔進一步核對，避免與 ETN 等商品混淆。
- 本版目前自動化的是每日市場行情。完整基本面資料尚未串接全自動財報與 ETF 主檔管線，因此不能把缺少財務資料的標的視為合格推薦。
- 本工具僅供研究參考，不構成投資建議；請勿只依分數下單。
