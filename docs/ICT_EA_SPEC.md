# ICT EA Spec (ร่าง v0.1) สำหรับ MT5 / US30

แหล่งที่มา: `docs/books/ICT- TraderDen.pdf` (ฉบับแปลไทยของ The Inner Circle Trader) และ `config/constraints.md`
สัญลักษณ์: **[หนังสือ p.X]** = หนังสือกำหนดไว้ชัด, **[ตีความ]** = หนังสือไม่ได้ระบุตัวเลข ผมเสนอค่าเริ่มต้นเอง ต้องทดสอบ

---

## 0. ข้อจำกัดจาก constraints.md ที่กระทบ logic

| ข้อจำกัด | ผลต่อ EA |
|---|---|
| ทุน ~US$300, ความเสี่ยง 1%/ไม้ = ~US$3 | SL ต้องสั้นมาก ถ้า lot ขั้นต่ำของ IUX ทำให้ความเสี่ยงเกิน 1% ให้ข้ามไม้ (ไม่ปัดขึ้น) |
| ตลาด US30 | ใช้ setup ช่วง New York เป็นหลัก ไม่ใช้ London หรือ Asian เป็นจุดเข้า |
| ช่วงเทรด = New York Killzone 07:00-10:00 NY (18:00-21:00 ไทยฤดูร้อนสหรัฐฯ, 19:00-22:00 ฤดูหนาว) | หน้าต่างเข้าเทรดอยู่ในช่วงนี้ (ดูหัวข้อ 11) |
| DD 15% ลด size, 30% หยุดระบบ | EA ต้องมีตัวคุมนี้ (หัวข้อ 11) |
| Contract specs ของ IUX ยังไม่ทราบ | ต้องดึง tick value, tick size, min lot, stops level จาก MT5 ก่อนเขียนโค้ดคำนวณ lot |

---

## 1. พื้นฐานข้อมูลและเวลา

- **เวลาอ้างอิงทั้งหมดเป็นเวลา New York (NY)** [หนังสือ p.431-460]
- EA ต้องแปลงเวลา broker server เป็น NY เอง ด้วย `TimeGMT()` แล้วคำนวณ DST ของสหรัฐฯ (เริ่มวันอาทิตย์ที่ 2 ของมีนาคม, สิ้นสุดวันอาทิตย์แรกของพฤศจิกายน) ห้ามฝังเลขชั่วโมงของ broker ไว้ตายตัว เพราะ DST ของสหรัฐฯ กับ broker เลื่อนไม่พร้อมกัน
- **วันจริงเริ่ม 00:00 NY** ไม่ใช่เวลาเปลี่ยนวันของ MT5 [หนังสือ p.459-460]. EA ต้องสร้าง "แท่งวัน NY" เองจากข้อมูล M1/M5 เพื่อหา PDH, PDL, Open True Day
- **Open True Day** = ราคาเปิดที่ 00:00 NY ใช้เป็นเส้นแบ่ง premium/discount ของวัน [หนังสือ p.461-462]

---

## 2. Swing High / Swing Low

**นิยาม [หนังสือ p.75]:** แท่งกลางมี high สูงกว่าแท่งซ้ายและขวา (Swing High) หรือ low ต่ำกว่าทั้งสองข้าง (Swing Low) ใช้ 3 แท่ง

- พารามิเตอร์ `SwingLen = 1` (แท่งต่อข้าง) ตามหนังสือ
- **[ตีความ]** swing ที่ confirm แล้วเท่านั้น (ต้องรอแท่งขวาปิด) เพื่อไม่ให้ repaint ใน backtest
- **[ตีความ]** เก็บ swing ล่าสุด N=20 จุดในแต่ละ timeframe ที่ใช้

---

## 3. Liquidity (BSL / SSL) และ Sweep

**BSL (Buyside Liquidity) = Old Highs, SSL = Old Lows** [หนังสือ p.77-86]. ระดับที่นับ:
- PDH / PDL (วันก่อนหน้า, วัน NY)
- PWH / PWL (สัปดาห์ก่อน), PMH / PML (เดือนก่อน)
- High/Low ของ session: Asian, London (และ NY ที่เพิ่งจบ)
- Swing High / Low ล่าสุดใน timeframe ที่ใช้เข้า (internal liquidity)

**Sweep [หนังสือ p.84-85]:**
- Sweep BSL = ราคาเกินระดับ BSL แล้ว **เนื้อเทียนปิดกลับต่ำกว่าระดับนั้น**
- ถ้าเนื้อเทียนปิดเหนือ BSL = Engulfing/breakout ไม่ใช่ sweep (ห้ามใช้เป็นสัญญาณกลับตัว)
- Sweep SSL กลับกัน

---

## 4. Displacement

**นิยาม [หนังสือ p.90-106]:** การเคลื่อนที่แรงและเร็วทิศเดียว ที่ (1) ทำให้เกิด FVG และ (2) ทำลายโครงสร้าง (MSS/BOS). ถ้าไม่มี FVG ถือว่าไม่ใช่ displacement และ "ไม่เทรด" [หนังสือ p.93]

ตัวชี้วัดแท่ง displacement (Engulfing/Marubozu) [หนังสือ p.101-105]:
- เนื้อเทียนยาวกว่าแท่งรอบข้าง และแทบไม่มีไส้
- **[ตีความ ต้องจูน]:** `body >= 1.5 x ATR(14)` ของแท่งก่อนหน้า และ `body / range >= 0.7`

---

## 5. Fair Value Gap (FVG)

**นิยาม [หนังสือ p.68-73]:** 3 แท่งติดกัน (แท่งที่ 2 คือแท่ง displacement)
- **Bullish FVG:** `low[3] > high[1]` โซน = `[high[1], low[3]]`
- **Bearish FVG:** `high[3] < low[1]` โซน = `[high[3], low[1]]`
- Consequent Encroachment (CE) = 50% ของโซน

**เงื่อนไขกรอง FVG ที่ใช้เทรด (FVG Checklist) [หนังสือ p.87]:**
1. มี Sweep Liquidity นำหน้า
2. มี Displacement
3. มี MSS ตามมา

**[ตีความ]** ขนาด FVG ขั้นต่ำ `>= 0.1 x ATR` กันช่องว่างเล็กเกิน, FVG หมดอายุเมื่อ close ทะลุอีกฝั่งของโซน (invalidated) หรือเกิน `MaxAgeBars`

**จุดเข้า [หนังสือ p.109]:** limit order ที่ขอบ FVG (หรือ CE) หลังราคา retrace กลับมา

---

## 6. Market Structure Shift (MSS)

**นิยาม [หนังสือ p.95-98]:** หลังมี sweep แล้ว ราคาเคลื่อนแรงทะลุ Higher Low (กรณีขาลง) หรือ Lower High (กรณีขาขึ้น) ด้วย displacement

- **MSS ขาขึ้น (bullish):** เกิด Sweep SSL ก่อน แล้ว **close** เหนือ Swing High ล่าสุดที่อยู่ก่อนจุด low ที่ sweep, ด้วยแท่ง displacement ที่ทิ้ง FVG
- **MSS ขาลง:** กลับกัน
- ข้อยกเว้นที่หนังสือยอมรับ [หนังสือ p.99]: ถ้าราคาไม่ทะลุ swing แต่ทำ equal low และทิ้ง FVG หลัง sweep ให้ถือว่าเข้าเงื่อนไขได้ **[ตีความ]** เวอร์ชันแรกไม่รวมข้อนี้ เพื่อให้กฎเรียบง่าย
- ใช้ `close` ทะลุ ไม่ใช่ไส้เทียน (กัน false signal)

---

## 7. Order Block (OB)

**นิยาม [หนังสือ p.177]:**
- **Bullish OB = แท่ง bearish แท่งสุดท้ายของ swing ลงก่อนราคาขึ้นแรง**
- **Bearish OB = แท่ง bullish แท่งสุดท้ายก่อนราคาลงแรง**
- กรอบ OB ใช้ **เนื้อเทียน (open-close) เท่านั้น** ไม่รวมไส้
- Mean Threshold (MT) = 50% ของ OB [หนังสือ p.175]. ถ้า close ทะลุ MT ถือว่า OB อ่อนแรง

**เงื่อนไขใช้งาน [หนังสือ p.107, 172-221]:** OB ที่ใช้ต้องมี FVG นำหน้า (displacement) และเกิดหลัง MSS. OB ที่ไม่มี FVG ไม่ใช้
**[ตีความ]** ใช้ OB เป็น "โซนทับซ้อนยืนยัน" กับ FVG ไม่ใช่ setup เดี่ยว (ลดความกำกวม)

---

## 8. Breaker / Mitigation Block / Unicorn

หนังสือมีเนื้อหามากแต่เป็นภาพประกอบเป็นหลัก ผมแปลงเป็นกฎดังนี้ **[ตีความ ต้องตรวจกับภาพในหนังสือ p.42-60, 582-]**:
- **Bullish Breaker:** OB ขาลง (bearish OB) ที่ราคาทะลุขึ้นด้วย MSS แล้ว กลายเป็นแนวรับ ใช้เมื่อราคา retrace กลับมาที่โซนนี้
- **Bearish Breaker:** กลับกัน
- **Unicorn Model [หนังสือ p.582]:** จุดเข้า = โซนที่ **Breaker Block ทับซ้อนกับ FVG** เป็นรูปแบบเดียวที่ต้องมีทั้งคู่
- Mitigation Block ไม่ใส่ในเวอร์ชันแรก (กำกวมกว่า Breaker และหนังสือเองระบุว่า SL สั้นกว่าแต่ต้องดุลยพินิจ)

---

## 9. Premium / Discount, Equilibrium, OTE

- **Range อ้างอิง** = ช่วงจาก swing ที่เกิด MSS (low ที่ sweep ถึง high ของ displacement สำหรับฝั่งซื้อ)
- **Equilibrium (EQ) = 50%** ของ range. เหนือ EQ = Premium (ใช้ขาย), ต่ำกว่า EQ = Discount (ใช้ซื้อ) [หนังสือ p.276, PD Array]
- **OTE [หนังสือ p.276-277]:** Fibonacci ของ swing หลัง MSS, โซนเข้า 62% - 79%, จุดที่ดีที่สุดคือ 70.5%
  - เป้าหมาย: -27% (TP1), -62% (TP2), -100%, -200% (ปลายทาง)
- กฎ: **ซื้อเฉพาะใน Discount, ขายเฉพาะใน Premium** [หนังสือ p.573-579 "FVG in Discount Zone"]

---

## 10. Daily Bias (ตัวกรองทิศทาง)

หนังสือมี 3 วิธี (Order Flow, Close Price, Swing Point) [p.383-430]. เวอร์ชันแรกใช้ **Close Price** เพราะเป็นกฎตัวเลขชัดสุด [หนังสือ p.397-401]:

| แท่ง Daily NY ที่ปิดไปแล้ว | Bias วันถัดไป |
|---|---|
| ปิดเหนือ PDH | **Bullish** (เฉพาะซื้อ) |
| ปิดต่ำกว่า PDL | **Bearish** (เฉพาะขาย) |
| ปิดอยู่ในช่วง PDH-PDL | **Neutral, ไม่เทรด** ("อย่าคิดก่อนกราฟ" p.398-399) |

หมายเหตุจากหนังสือ [หนังสือ p.421-423]: ใช้ร่วมกับ Weekly bias ไม่ควรใช้โดดๆ **[ตีความ]** ใส่ตัวกรอง Weekly ใน phase 2

---

## 11. เวลา: Killzone และ Silver Bullet

ตารางในหนังสือ [p.458] (เวลา NY) และการแปลงเป็นเวลาไทย:

| ช่วง | เวลา NY | ไทย (NY เวลาฤดูร้อน EDT) | ไทย (NY เวลาฤดูหนาว EST) |
|---|---|---|---|
| New York Killzone | 07:00-10:00 | 18:00-21:00 | 19:00-22:00 |
| **AM Silver Bullet** | **10:00-11:00** | **21:00-22:00** | 22:00-23:00 |
| London Close KZ | 10:00-12:00 | 21:00-23:00 | 22:00-24:00 |
| PM Silver Bullet | 14:00-15:00 | 01:00-02:00 | 02:00-03:00 |

ข้อสังเกตจากหนังสือ [หนังสือ p.459-460]: ราคามักเริ่มวิ่งจริง 30 นาทีหลังเปิด killzone (เช่น NYKZ เริ่มจริง 07:30 NY)

**ช่วงเทรดที่เลือก: New York Killzone 07:00-10:00 NY** (ตามผู้ใช้)
- ฤดูร้อนสหรัฐฯ = 18:00-21:00 ไทย, ฤดูหนาว = 19:00-22:00 ไทย
- Silver Bullet (10:00-11:00 NY) อยู่นอกช่วงนี้ จึง **ไม่ใช้ใน EA เวอร์ชันแรก**
- ข่าวสหรัฐฯ 08:30 NY อยู่กลางช่วง ต้องกำหนดนโยบาย (หัวข้อ 13)
- ราคามักเริ่มวิ่งจริงราว 07:30 NY จึงเริ่มหาสัญญาณตั้งแต่ 07:30

**ตัวกำหนดเวลาในโค้ด:** พารามิเตอร์ `EntryWindowStartNY = 07:30`, `EntryWindowEndNY = 10:00` และ flag ปิดเข้าไม้ใหม่นอกช่วง

---

## 12. Setup ที่ EA จะเทรด (เวอร์ชันแรก)

### Setup A: Model 1 "Classic 2022" ใน NY Killzone (หลัก) [หนังสือ p.572-573]
ต้องมี HTF POI (PDH/PDL/PWH/PWL หรือ high/low ของ Asian/London) ถูกแตะก่อน ใช้ TF เข้า M5/M15 เข้าที่ FVG

เงื่อนไขทั้งหมด (ลำดับเวลา):
1. Daily Bias ไม่ Neutral (หัวข้อ 10)
2. เวลาอยู่ในหน้าต่าง NY Killzone 07:30-10:00 NY (หัวข้อ 11)
3. มี **Sweep** ของ liquidity ในทิศตรงข้าม bias ในช่วงก่อนหน้า (PDH/PDL, Asian/London high-low, swing ล่าสุด) [หนังสือ p.486]
4. เกิด **MSS ตาม bias** พร้อม displacement ที่ทิ้ง FVG (หัวข้อ 4-6)
5. FVG อยู่ใน **Discount** (ซื้อ) หรือ **Premium** (ขาย) ของ range นั้น (หัวข้อ 9)
6. วาง limit ที่ขอบ FVG (หรือ CE), ถ้าราคาไม่กลับมาภายใน `OrderExpiryBars` ให้ยกเลิก
7. **RR >= 1:2** ไม่งั้นข้าม [หนังสือ p.573]

**SL:** เหนือ high (ขาย) / ใต้ low (ซื้อ) ของแท่ง 1-2 ของ FVG หรือใต้ low ที่ sweep [หนังสือ p.109] **[ตีความ]** + buffer `SLBufferPoints`
**TP:** Liquidity ฝั่งตรงข้ามที่ใกล้สุด (swing/PDH/PDL/session high-low) [หนังสือ p.487] ต้องให้ RR >= 2

### Setup B: Silver Bullet (ปิดไว้ก่อน เพราะอยู่นอกช่วง 07:00-10:00 NY) [หนังสือ p.486-491]
เหมือน A แต่ใช้ช่วง 10:00-11:00 NY และ TF 1-5 นาที เปิดใช้เมื่อขยายเวลาเทรด

### Setup C: OTE (ทางเลือกของจุดเข้า) [หนังสือ p.578-579]
แทนที่จะเข้า FVG ให้เข้าที่ OTE 62-79% (ค่า 70.5%) ของ swing หลัง MSS. ถ้า OTE ทับ FVG ให้ใช้โซนทับซ้อนนั้น

### Setup D: Unicorn (phase 2) [หนังสือ p.582]
Breaker + FVG ทับกัน

### นอกขอบเขตเวอร์ชันแรก (ต้องการดุลยพินิจสูง)
Power of Three/AMD, Standard Deviation projection, CBDR, Turtle Soup, Judas Swing, Market Maker Model, Smart Money Reversal, Weekly/Daily Profile

---

## 13. การจัดการความเสี่ยงและออเดอร์

- **Lot:** `lot = (Equity x 1%) / (SL_points x value_per_point_per_lot)` ปัดลงตาม `SYMBOL_VOLUME_STEP`
  - ถ้า `lot < SYMBOL_VOLUME_MIN` หรือความเสี่ยงที่ lot ขั้นต่ำ > 1% ของ equity ให้ **ข้ามไม้**
  - ใช้ทุน ~US$300 ความเสี่ยง ~US$3: SL ที่ใช้ได้ถูกจำกัดตาม min lot ของ IUX (ยังไม่ทราบ)
- **จำนวนไม้:** สูงสุด 1 ไม้เปิดพร้อมกัน, สูงสุด 1-2 ไม้ต่อวัน, หยุดวันนั้นถ้าแพ้ 2 ไม้ติด **[ตีความ]**
- **การจัดการไม้:** เลื่อน SL ไป BE เมื่อถึง 1R **[ตีความ]**. ปิดครึ่งที่ TP1 (-27%) ถ้าใช้ OTE
- **Time stop:** ปิดไม้ทั้งหมดก่อน `ForceCloseNY` (เช่น 11:00 NY) **[ตีความ]**
- **Drawdown:** DD >= 15% ลด size เหลือครึ่ง, DD >= 30% หยุดเปิดไม้ใหม่ทั้งระบบ [constraints.md]
- **Filter:** ไม่เข้าถ้า spread > `MaxSpreadPoints`, ไม่เทรดช่วงข่าวแรงของสหรัฐฯ (08:30 NY) ถ้าไม่ได้ตั้งใจ [หนังสือ p.458 ระบุเวลาข่าว US 08:30]

---

## 14. โครงสร้างโมดูลของ EA (เสนอ)

```
TimeNY.mqh        แปลงเวลา broker -> NY, DST, วัน NY, Open True Day
Swings.mqh        หา swing (confirmed)
Liquidity.mqh     PDH/PDL, session H/L, sweep detection
Structure.mqh     displacement, MSS
Zones.mqh         FVG, OB, Breaker, premium/discount, OTE
Bias.mqh          daily bias (close vs PDH/PDL)
Risk.mqh          lot, DD guard, daily limits
Exec.mqh          ส่ง/ยกเลิก pending order, จัดการไม้
ICT_EA.mq5        state machine: Bias -> Sweep -> MSS -> FVG -> Order
```

State machine ต่อวัน: `IDLE -> SWEEP_SEEN -> MSS_CONFIRMED -> WAIT_RETRACE -> ORDER_PLACED -> DONE`

---

## 15. การทดสอบที่ต้องทำ

- ข้อมูล: tick จริงจาก IUX หรือ M1 คุณภาพสูง, อย่างน้อย 3 ปี (US30 ช่วงที่ DST สหรัฐฯ ต่างจาก DST ของ broker ต้องทดสอบเป็นพิเศษ)
- ตรวจสอบค่า "ไม่มี repaint": swing/MSS ต้องใช้แท่งที่ปิดแล้ว
- Walk-forward: แบ่ง in-sample / out-of-sample, ห้ามจูนพารามิเตอร์จนเหมาะกับอดีต
- ใส่ spread/slippage จริง (US30 ช่วงเปิด NY spread กว้าง)
- เทียบกับเป้า 12%/ปี และ DD 30% ใน constraints
- หนังสือเองเตือน: เทรดฝึกในบัญชี cent ก่อน [หนังสือ p.569]

---

## 16. คำถามที่ต้องตัดสินใจก่อนเขียนโค้ด

1. **ข่าว 08:30 NY** ซึ่งอยู่กลาง Killzone: เลี่ยงเข้าไม้ 08:15-08:45 NY, หรือเทรดผ่านข่าวได้ (spread/slippage สูง)
2. **Contract specs IUX US30:** min lot, ขนาด contract, tick value, stops level, spread ช่วง NY open (ต้องการเพื่อยืนยันว่า $3 ความเสี่ยงต่อไม้ทำได้จริงกับ SL ที่ setup ต้องการ)
3. **Setup แรก:** เริ่มจาก A (Model 1 ใน NY Killzone) อย่างเดียวแล้วค่อยเพิ่ม C/D ตกลงไหม
4. **Daily bias:** ใช้ Close Price อย่างเดียวในเวอร์ชันแรก ตกลงไหม
5. **จำนวนไม้ต่อวัน** และเงื่อนไขหยุดหลังแพ้ติด (ค่าเสนอ: 1-2 ไม้/วัน, หยุดเมื่อแพ้ 2 ไม้ติด)
6. **Pending หรือ market:** เข้าด้วย limit ที่ขอบ FVG (ค่าเสนอ) หรือรอแท่งยืนยันแล้วเข้า market
