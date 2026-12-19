# Phase 39 Buff dataset intake — 2026-12-19

## وضعیت ثبت

این سند ورودی تحقیقاتی بستهٔ Buff را ثبت می‌کند و اعداد را با پایگاه SQLite و فایل coverage تطبیق می‌دهد. این یک snapshot تاریخی با زمان مرجع 2026-12-19 است؛ اعداد آن نباید به‌عنوان وضعیت زندهٔ بازار تفسیر شوند.

- بسته گزارش و داده: `DeFi_Intelligence_Oracle_Risk_Research_2026_12_19_part1_reports.zip`
- بسته سورس و تست‌ها: `DeFi_Intelligence_Oracle_Risk_Research_2026_12_19_part2_source_code.zip`
- فایل ساختاریافته پروتکل‌ها: [phase39-buff-db-snapshot-2026-12-19.csv](../data/phase39-buff-db-snapshot-2026-12-19.csv)
- manifest و SHA-256: [phase39-buff-archive-manifest-2026-12-19.json](../data/phase39-buff-archive-manifest-2026-12-19.json)

## پوشش دیتاست

- 503 پروتکل Lending/CDP در 836 فهرست شبکه‌ای، روی Ethereum، Arbitrum، Base، Optimism، BNB Chain، Polygon و Solana.
- 8,905 رکورد بازار؛ 8,892 تأییدشده (417 آن‌چین و 8,475 از API رسمی) و 13 رکورد تأییدنشده Aave V2 Polygon.
- 3,708 بازار فعال.
- 16 رکورد با پرچم `economic_outlier`; این رکوردها نگه‌داری شده‌اند ولی از جمع‌های اقتصادی headline کنار گذاشته می‌شوند.
- جمع‌های اقتصادی پس از حذف outlierها: عرضه $38.531B، بدهی $20.669B و نقدینگی در دسترس $17.554B.
- 1,850 کاندیدای Yield/Discovery و 559 رویداد تاریخی در دادهٔ triage؛ 166 رویداد دارای tag اوراکل/قیمت. تطبیق حادثه‌ها بر اساس keyword است و انتساب قطعی به پروتکل محسوب نمی‌شود.

## اصلاح مهم: عدد Oracle Dependency

در بخش ابتدایی `reports/final_report.md` و ابتدای `reports/executive_summary.md` عدد قدیمی 443/8,892 (5.0%) دیده می‌شود. اما خود SQLite، ردیف ALL در `reports/coverage_report.csv` و بخش Round-2 همان executive summary با یکدیگر تطبیق دارند:

- **607 رکورد کامل**
- **8,285 رکورد ناقص**
- پوشش کامل: **6.83%** از 8,892 رکورد تأییدشده

بنابراین برای این snapshot، 607 عدد نهایی و معتبرتر است. عدد 443 باید به‌عنوان نتیجهٔ قبل از Round-2 نگه داشته شود، نه نتیجهٔ نهایی. این اختلاف در گزارش منبع حل‌نشده باقی مانده و در اینجا به‌صورت صریح ثبت شده است.

## پروتکل‌های دارای inventory بازار

9 پروتکل: Aave V3، SparkLend، Aave V2، Compound V3، Venus Core، Morpho Blue، Kamino Lend، Jupiter Lend و Save/Solend. فایل CSV همراه، شمار بازار، بازار فعال، تعداد وابستگی کامل اوراکل و جمع‌های اقتصادی هر پروتکل را ثبت می‌کند.

## یافته‌ها و اولویت‌های Round-2

1. **Morpho Blue sUSDS/USDT — Ethereum**: امتیاز اولویت 91.3، بدهی حدود $22.51M، نقدینگی حدود $6.52M؛ تنها مسیر فعال ERC4626 شناسایی‌شده در این بسته (VAULT غیرصفر). این یک مورد اولویت‌دار برای بازبینی منطق vault/implementation و مسیر قیمت است، نه اثبات exploit.
2. **Morpho Blue sUSDe/PYUSD — Ethereum**: امتیاز 86.3، بدهی حدود $47.05M، نقدینگی حدود $5.09M؛ وابستگی اوراکل ناقص.
3. **Morpho Blue USDe/USDC — Base**: امتیاز 85.7، بدهی حدود $204.86M، نقدینگی حدود $28.90M؛ اوراکل سفارشی مشترک، وابستگی زیرین در snapshot کامل نشده.
4. **Morpho Blue syrupUSDC/PYUSD — Ethereum**: امتیاز 83.2، بدهی حدود $45.19M، نقدینگی حدود $5.03M؛ dependency ناقص.
5. **Morpho Blue USDe/PYUSD — Ethereum**: امتیاز 82.8، بدهی حدود $33.995M، نقدینگی حدود $3.64M؛ dependency ناقص.

Round-2 گزارش می‌کند 164 بازار دیگر resolve شده و تعداد oracle-complete از 443 به 607 رسیده است. همچنین 11/11 تست Fork محلی پاس شده‌اند. نتایج Fork فقط رفتار مکانیکی قراردادها را در محیط محلی نشان می‌دهند و اثبات امکان دست‌کاری فید یا بهره‌برداری روی Mainnet نیستند.

نکات مشخص Round-2:
- Morpho wstETH/USDC: شاخهٔ `convertToAssets` در مسیر بررسی‌شده کد مرده گزارش شده و انتقال مستقیم Donation/Exchange-Rate اثبات نشده است.
- Morpho sUSDS/USDT: `VAULT != 0` و مسیر تبدیل ERC4626 فعال گزارش شده؛ این موضوع نیازمند بررسی دقیق‌تر سورس، پیاده‌سازی و کنترل‌های دسترسی است.
- Morpho cbBTC/USDC Base: در این snapshot تنها فید Chainlink BTC/USD و quote=1 گزارش شده است.
- Spark: 11 بازار دیگر به‌واسطهٔ OracleAggregator سه‌منبعی و FixedPriceOracle resolve شده‌اند.
- Venus: 39 بازار با ResilientOracle و مسیرهای MAIN/PIVOT/FALLBACK resolve شده‌اند.

## ساختار فایل‌های منبع

بسته گزارش شامل 59 فایل و حدود 72.17 MB محتوای بازشده است: گزارش‌های MD/CSV، SQLite، JSONهای discovery/evidence، داده‌های monitoring و logهای Fork. بسته سورس شامل 2,426 فایل و حدود 40.56 MB محتوای بازشده است: اسکریپت‌های Python، قراردادهای Solidity و منابع Sourcify، تست‌های Foundry و تنظیمات اجرا.

## روش استفاده در تحقیقات بعدی

- برای موجودی و مقادیر بازار، `database/defi_intelligence.sqlite` و `reports/all_markets.csv` مرجع داده هستند.
- برای پوشش شبکه‌ای و تعداد dependencyهای resolveشده، از `reports/coverage_report.csv` استفاده شود؛ عدد نهایی 607 از ردیف ALL و SQLite استخراج شده است.
- برای رتبه‌بندی، از `reports/priority_markets.csv` استفاده شود؛ امتیاز فقط research priority است، نه احتمال exploit.
- هر `Oracle Dependency Incomplete` باید candidate تلقی شود، نه آسیب‌پذیری.
- داده‌های بازار، بلاک‌ها و قیمت‌ها snapshot تاریخی هستند و قبل از تصمیم یا نتیجه‌گیری جدید باید دوباره از منبع عمومی تأیید شوند.
- تست‌های مخرب یا تراکنش‌های واقعی Mainnet خارج از محدوده‌اند؛ هر بازتولید فقط در fork محلی و با جداسازی کامل انجام شود.

## محدودیت ثبت در مخزن

در این commit، خلاصه ساختاریافته، CSV تجمیعی، manifest و ارجاع‌های پژوهشی به مخزن اضافه می‌شوند. فایل‌های ZIP اصلی و SQLite حجیم به‌صورت باینری در GitHub بارگذاری نشده‌اند؛ SHA-256 آن‌ها در manifest ثبت شده تا اصالت نسخه‌های پیوست قابل تطبیق باشد. فایل‌های اصلی همچنان همان دو پیوست مکالمه هستند.
