# Trading System Design (จาก 0 จนจบ)

แหล่งอ้างอิง: Carver *Systematic Trading* (framework, sizing, portfolio), Chan *Quantitative Trading* (process, backtest, business/execution, Kelly), Chan *Algorithmic Trading* (mean reversion, momentum, risk).
Text ที่ extract แล้วอยู่ใน `docs/text/` สำหรับ search อ้างอิง

## 0. หลักการและความจริงที่ต้องยอมรับ
- ไม่มีระบบที่รับประกันกำไร เป้าหมายจริงคือ **edge เล็กๆ + ต้นทุนต่ำ + risk คุมได้ + ทำซ้ำอัตโนมัติ**
- Carver: คาด Sharpe ที่ทำได้จริงของ retail ราว 0.3-0.7 ต่อ strategy, รวมหลาย instrument/rule แล้วอาจได้ ~0.5-1.0
- Chan: ถ้า backtest ได้ Sharpe > 3 ให้สงสัยว่า overfit/bug ก่อน
- ทุกสถานะ capital ต้องผ่าน gate ของแต่ละ Phase ก่อนไปต่อ (ไม่ข้าม paper trading)

## Phase 1: กำหนดกรอบ (1 สัปดาห์)
ตัดสินใจ 6 เรื่อง แล้วเขียนลง `config/constraints.md`
1. ทุนเริ่มต้น และเงินที่ "เสียได้ทั้งหมด"
2. ตลาด: ต้นทุนต่ำและ automate ได้ (ETF/หุ้นสหรัฐ, futures micro, FX, crypto)
3. Broker + API (ตรวจว่าคนไทยเปิดบัญชีได้ เช่น Interactive Brokers, Binance ฯลฯ)
4. ความถี่: **daily bar** (แนะนำ ต้นทุนต่ำ ข้อมูลฟรี ไม่ต้อง infra หนัก)
5. เวลาที่ดูแลได้ต่อวัน
6. Max drawdown ที่ทนได้ (กำหนดเป็นตัวเลข เช่น 20%)

เหตุผลเลือกทุนเล็ก = ใช้ ETF/หุ้น/crypto, ทุนใหญ่ขึ้น = futures หลาย instrument (Carver ต้องการทุนพอจะถือหลายตัว)

## Phase 2: Data (1-2 สัปดาห์)
- ดึง daily OHLCV adjusted (split/dividend) ของ universe 10-30 instrument ที่ไม่ correlated
- เก็บเป็น parquet ใน `data/raw/`, มี script โหลดซ้ำได้ (`src/data/`)
- ตรวจ: missing days, outlier, survivorship bias (Chan บท 3), look-ahead
- Gate: data quality test ผ่านอัตโนมัติ

## Phase 3: Backtest Engine (2 สัปดาห์)
สร้างเอง ง่ายๆ แบบ vectorised (`src/backtest/`)
- สัญญาณวันนี้ใช้ราคา close → เทรดราคา **ถัดไป** (กัน look-ahead)
- หักต้นทุนจริง: commission + spread + slippage (Carver ใช้ต้นทุนเป็น Sharpe units)
- Metrics: CAGR, Sharpe, Sortino, max DD, turnover, skew, ต้นทุน/ปี
- Test: ระบบต้องให้ผลศูนย์บน random walk (ตรวจ engine ไม่ใช้อนาคต)

## Phase 4: Strategy (Carver + Chan) (2-4 สัปดาห์)
เริ่มจากน้อยๆ แล้วค่อยเพิ่ม
1. **Trend following (Carver)**: EWMAC หลายคู่ (เช่น 16/64, 32/128, 64/256)
   - forecast = (EMA เร็ว − EMA ช้า) / (vol ของราคา)
   - scale ให้ mean |forecast| = 10, cap ที่ ±20
   - เฉลี่ยหลาย rule ด้วย forecast diversification multiplier
2. **Mean reversion (Chan ch.2-5)**: pair/ETF cointegration หรือ cross-sectional หุ้น (ทำทีหลัง เมื่อ trend ครบแล้ว)
3. **Carry** (ถ้าใช้ futures/FX) ตาม Carver เป็น rule เสริม
- กฎ: จำนวน parameter น้อย, ไม่ optimize เดี่ยว ใช้ค่ากว้างๆ ที่สมเหตุสมผลทางเศรษฐศาสตร์ (Carver ch.3 Fitting)
- Gate: Sharpe หลังต้นทุน > 0.3 บน out-of-sample และไม่พึ่งปีเดียว/instrument เดียว

## Phase 5: Position Sizing & Portfolio (1-2 สัปดาห์)
ตามสูตร Carver
- Volatility target: เช่น 15-20% ต่อปี
- Position = forecast/10 × (target vol × capital) / (instrument vol × price × multiplier)
- Instrument Diversification Multiplier จาก correlation
- Buffering ~10% ลด turnover
- Cap leverage; **Kelly (Chan ch.6)** ใช้แค่เป็นเพดานบน ใช้จริงที่ half-Kelly หรือน้อยกว่า
- Drawdown rule: ลด size ตาม DD ที่กำหนดใน Phase 1

## Phase 6: Validation (2 สัปดาห์) — ด่านสำคัญที่สุด
- Walk-forward / out-of-sample แยกช่วงเวลา, ไม่แตะ test set ซ้ำ
- Parameter sensitivity: เปลี่ยนค่า ±30% ผลต้องไม่พัง
- Cross-instrument: ใช้ได้กับหลายตัว ไม่ใช่ตัวเดียว
- Monte Carlo/bootstrap ดูช่วงของ DD
- Stress: 2008, 2020, 2022
- ตรวจ data-snooping: นับจำนวนที่ทดลอง ปรับ Sharpe ลด
- Gate: ผ่านทุกข้อ ไม่งั้นกลับ Phase 4

## Phase 7: Execution Engine (2-3 สัปดาห์)
- โมดูล: data fetcher → signal → target position → order generator → broker adapter → reconciliation
- Idempotent, log ทุก order/state, ตรวจ position จริงเทียบ target ทุกวัน
- Order แบบ limit/MOC ลด slippage
- Scheduler รันวันละครั้งหลังตลาดปิด
- Safety: kill switch, max order size, max daily loss, alert (Line/Telegram)
- รองรับ mode: `backtest | paper | live`

## Phase 8: Paper Trading (อย่างน้อย 2-3 เดือน)
- รันกับ broker paper account
- เทียบ fills/ต้นทุนจริงกับ backtest (Chan ch.5: ควร match)
- Gate: slippage และ Sharpe ใกล้ backtest, ไม่มี bug execution

## Phase 9: Live ทุนเล็ก (3-6 เดือน)
- เริ่ม 10-25% ของเงินที่ตั้งไว้
- เพิ่มทุนเมื่อ live ตรงกับคาดการณ์ ตาม DD limit
- ถ้า DD เกินเกณฑ์: หยุด วิเคราะห์ ไม่ใช่ "แก้ parameter"

## Phase 10: Operate & Improve
- Monitor รายวัน/สัปดาห์: PnL, tracking error ต่อ backtest, ต้นทุนจริง
- Review รายไตรมาส; เพิ่ม instrument/rule ใหม่ผ่าน Phase 4-6 ทุกครั้ง
- Reinvest กำไร (compound), ภาษี/บัญชี (Chan ch.4)

## โครงสร้างโปรเจกต์
```
trading_system/
  config/        constraints.md, universe.yaml, params.yaml
  data/          raw/, processed/
  src/
    data/        loaders, quality checks
    signals/     ewmac.py, meanrev.py, carry.py
    sizing/      vol_target.py, idm.py, buffer.py
    backtest/    engine.py, metrics.py
    execution/   broker_adapter.py, reconcile.py, risk_guard.py
    ops/         scheduler.py, alerts.py
  notebooks/     research
  tests/
  docs/
```

## ลำดับที่แนะนำให้เริ่มทำ
1. Phase 1 (ตอบคำถามกรอบ) → 2. data → 3. engine + test → 4. EWMAC อย่างเดียว → วัดผล → ค่อยต่อ
