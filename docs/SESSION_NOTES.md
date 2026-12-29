# Session Notes (สรุปสถานะ ณ ตอนหยุดพัก)

## เป้าหมายและข้อจำกัดของผู้ใช้ (ดู config/constraints.md)
- ทุน 10,000 บาท (~$300), เสียได้สูงสุด 1% ต่อไม้
- Max drawdown ที่ทนได้ 30% (ลด size ที่ 15%)
- Broker: IUX, MT5 (ยังไม่มี contract spec)
- เป้า: >= 12%/ปี (~1%/เดือน) วัดแบบ rolling 12 เดือน
- เวลาว่าง: 20:00-22:00 น. ไทย (ตลาดสหรัฐเปิด 20:30 หรือ 21:30 ตาม DST)
- ตอนนี้ผู้ใช้ต้องการเริ่มจาก US30 และ NAS100 เท่านั้น

## สิ่งที่ทำเสร็จ
- `docs/DESIGN.md`: แผน 10 Phase
- `docs/text/`: text ที่ extract จากหนังสือ 3 เล่ม (Chan x2, Carver)
- Phase 2: `src/data/fetch_daily.py` ดึง daily จาก Yahoo ลง `data/raw/*.parquet` (16 instruments)
- Phase 3: `src/backtest/engine.py` (vectorised, เทรดวันถัดไป, หักต้นทุน bp)
- Tests: `tests/` (8 ผ่าน) รันด้วย `python -m pytest -q`
- Phase 4: `src/signals/ewmac.py`, `src/sizing/vol_target.py`, `scripts/run_ewmac.py`, `scripts/run_multi.py`

## ผลที่ได้ (daily EWMAC แบบ Carver, vol target 20%, ต้นทุน 3 bp, ไม่ได้จูน parameter)
| ชุด | CAGR | Sharpe | Max DD |
|---|---|---|---|
| US30 ตัวเดียว | 1.5% | 0.17 | -70% |
| US30+NAS100+SPX500 | 4.6% | 0.32 | -48% |
| 16 instruments | 1.7% | 0.18 | -43% |
| เฉพาะโลหะ | 5.3% | 0.36 | -54% |

สรุป: trend daily ไม่ถึงเป้า 12%/ปี และ DD เกิน 30%
ข้อควรระวัง: ข้อมูล Yahoo เป็น futures ไม่ปรับ roll, FX ไม่มี carry (ผลอาจต่ำกว่าความจริงของข้อมูลสะอาด)
ข้อเสนอที่ค้าง: mean reversion ของ Chan (จำกัด <= 3 สมมติฐาน, แยกข้อมูลทดสอบ)

## แนวทางปัจจุบัน: intraday volatility ช่วง 20:00-22:00 ไทย
- Strategy: Opening Range Breakout (15/30 นาที), opening gap momentum, volatility filter (Chan บท 7)
- กติกา: <= 3 สมมติฐาน, แบ่ง train/test ไม่แตะ test, ใช้ spread จริงตอนเปิดตลาด
- Risk: stop = กรอบตรงข้ามหรือ 1xATR(5m), size = 1% / ระยะ stop, 1 ไม้/วัน, ขาดทุนรายวัน <= 2%, ปิดก่อน 22:00
- ไม่ถือข้ามคืน; ข้ามไม้ถ้า spread กว้าง หรือ lot ต่ำสุดทำให้เสี่ยง > 1%

## สถานะติดขัด
- ติดตั้งแพ็กเกจ `MetaTrader5` แล้ว แต่ `initialize()` ได้ `IPC timeout (-10005)`
- MT5 อยู่ที่ `C:\Users\terjr\AppData\Roaming\MetaTrader 5\terminal64.exe` และดูเหมือนยังไม่เคย login IUX บนเครื่องนี้
- terminal64.exe อาจยังเปิดค้างอยู่

## สิ่งที่ต้องทำต่อ (เรียงลำดับ)
1. ผู้ใช้: login IUX (demo ก็ได้) ใน MT5 บนเครื่องนี้ แล้วบอกให้รันดึงข้อมูล
   หรือ export M1 ของ US30/NAS100 (F2 > History Center) ไว้ที่ `data/mt5/`
2. ผู้ใช้: ส่ง contract spec จาก MT5 (Specification): contract size, min volume, tick value, spread, swap, margin, account type/currency
3. เขียน intraday data loader + quality check (timezone ของ server -> America/New_York)
4. เขียน intraday backtester + test, ทดสอบ ORB ตามกติกา
5. Phase 6 validation -> Phase 7 execution -> Phase 8 paper trading (>= 2-3 เดือน) -> Phase 9 live ทุนเล็ก
6. ผู้ใช้ควรตรวจ license/การกำกับของ IUX ก่อนฝากเงินจริง
