# งานวิจัย: การทดสอบคุณภาพ Expert Advisor (EA) บน MetaTrader 4/5

เอกสารนี้สรุปจาก primary sources เท่านั้น (เอกสารทางการของ MetaQuotes, paper ต้นฉบับ, และหนังสือของ Chan ที่มีอยู่ใน repo) ทุกข้อความอ้างอิงด้วยรหัส `[Sx]` ที่ชี้ไปยัง URL ในหัวข้อ Sources ท้ายไฟล์

สัญลักษณ์ความน่าเชื่อถือ:
- **[sourced]** มีแหล่งหลักรองรับโดยตรง
- **[rule of thumb]** ไม่มีแหล่งหลักรองรับ เป็นแนวปฏิบัติทั่วไป ใช้เป็นจุดเริ่มต้นเท่านั้น
- **[uncertain]** ตรวจสอบไม่ครบหรือพบเฉพาะแหล่งรอง

---

## 1. Scope

- ครอบคลุม EA บน MT4 และ MT5 โดยเน้น MT5 Strategy Tester เพราะเอกสารละเอียดกว่า
- ครอบคลุมตั้งแต่การตรวจโค้ด คุณภาพข้อมูล การตั้งค่า tester การตรวจ overfitting walk-forward Monte Carlo จนถึง forward/demo และ live ขนาดเล็ก
- ไม่ครอบคลุม: การออกแบบ strategy, position sizing, การคัดเลือก broker
- ข้อจำกัดของงานนี้: ไม่ได้ทดลองรัน tester จริง ทุกข้อมาจากเอกสาร ส่วนหน้าเว็บ SSRN ของ DSR เปิดไม่ได้ (HTTP 403) จึงอ่านจาก PDF ที่ davidhbailey.com แทน

---

## 2. Test stages

### Stage 1: Code validation (ตรวจโค้ดก่อนดู profit)

MetaQuotes ระบุว่า tester ใช้ตรวจ "ความถูกต้องของการทำงานตามกฎ" และ "ความสามารถทำกำไรบนข้อมูลย้อนหลัง" เป็นสองเงื่อนไขแยกกัน [S2] ให้ตรวจข้อแรกก่อน

วิธีที่ MetaQuotes แนะนำ [S5]:
1. รัน tester แล้วเปิด Journal viewer โหมด "Errors only" เพื่อดู error
2. ถ้ายังไม่พบ error ให้รันซ้ำกับหลาย symbol, หลาย timeframe, หลายค่า input และหลายค่า initial deposit บทความระบุว่าวิธีนี้จับ error ได้ "99%" (เป็นคำกล่าวของ MetaQuotes ในบทความ ไม่มีหลักฐานเชิงสถิติแนบ **[uncertain]** ในแง่ตัวเลข)
3. ทดสอบด้วย initial deposit เล็กมาก เช่น 1 USD เพื่อบังคับให้เจอกรณีเงินไม่พอ [S5]
4. ใช้ Debugging on History Data ใน MetaEditor ร่วมกับ visual mode เพื่อดูค่าตัวแปรทุก tick [S5]
5. ใช้โหมด visual เพื่อตรวจตำแหน่ง entry/exit ด้วยตา [S1]

สิ่งที่ต้องเช็กในโค้ด (จาก [S5]): เงินพอก่อนส่งคำสั่ง (`OrderCalcMargin`), volume ถูกต้องตาม `SYMBOL_VOLUME_MIN/MAX/STEP`, จำนวน pending order ไม่เกิน `ACCOUNT_LIMIT_ORDERS`, SL/TP ไม่ใกล้กว่า `SYMBOL_TRADE_STOPS_LEVEL`, ไม่แก้ order ในช่วง `SYMBOL_TRADE_FREEZE_LEVEL`, ไม่ส่งคำสั่ง modify ที่ค่าไม่เปลี่ยน, ไม่มี array out of range และ zero divide

ข้อควรรู้เมื่อทดสอบ [S2]:
- `Alert()`, `MessageBox()`, `PlaySound()`, `SendFTP()`, `SendMail()`, `SendNotification()`, `WebRequest()` ไม่ทำงานใน tester ดังนั้น logic ที่พึ่ง WebRequest (เช่น ดึงข่าว) ทดสอบใน tester ไม่ได้ตรงๆ
- `Comment()`, `Print()`, `PrintFormat()` ไม่ทำงานตอน optimization ยกเว้นใน `OnInit()`
- DLL ห้ามใช้บน remote agent เด็ดขาด ใช้บน local agent ได้เมื่อเปิดสิทธิ์ "Allow import DLL"
- ถ้าใช้ MQL5 Cloud Network: EA ต้องไม่เขียนดิสก์เกิน 4 GB หรือใช้ RAM เกิน 4 GB มิฉะนั้นผลไม่สมบูรณ์แต่ยังถูกคิดค่าบริการ

### Stage 2: Backtest data quality

**MT5 History Quality** [S3] **[sourced]**: คิดเป็นเปอร์เซ็นต์ของข้อมูล M1 ที่ถูกต้องต่อที่ไม่ถูกต้อง แท่งที่ volume = 1 แต่ OHLC ต่างกัน และช่อง gap ในประวัติ ถือว่าผิด ช่วงทดสอบถูกแบ่งเป็น 1 ถึง 199 ช่วงแล้วคิดคุณภาพแยกกัน ช่วงที่คุณภาพต่ำกว่า 50% แสดงเป็นสีแดงในกราฟ

**MT4 Modelling Quality** [S7][S8] **[sourced]**: คำนวณจากสูตร

```
ModellingQuality = ((0.25*(StartGen-StartBar) + 0.5*(StartGenM1-StartGen) + 0.9*(HistoryTotal-StartGenM1)) / (HistoryTotal-StartBar)) * 100%
```

ผลของสูตรนี้: ส่วนที่จำลองจาก M1 ถูกถ่วงน้ำหนัก 0.9 ดังนั้นค่าสูงสุดตามสูตรคือ 90% (เป็นข้อสรุปที่ผมอนุมานจากสูตร ไม่ใช่ข้อความตรงในเอกสาร) โหมด "Open prices only" แสดง "n/a" และแถบเป็นสีแดงทั้งหมด [S8]

**Real ticks ใน MT5** [S2] **[sourced]**:
- tester เทียบ tick กับแท่ง M1: tick ต้องไม่เกิน High/Low, tick แรกและสุดท้ายต้องตรง Open/Close และ volume ต้องสอดคล้อง ถ้าไม่ตรง tick ทั้งนาทีนั้นถูกทิ้งแล้วใช้ tick ที่สร้างขึ้นแทน (แบบ Every tick)
- ถ้ามีแท่ง M1 แต่ไม่มี tick ของนาทีนั้น tester จะสร้าง tick เอง
- MetaQuotes ถือข้อมูล M1 น่าเชื่อถือกว่า tick
- สรุปคือ แม้เลือก "real ticks" บางนาทีอาจเป็น tick ที่สร้างขึ้น ควรตรวจ History Quality ควบคู่

**Spread** [S2] **[sourced]**: tester ไม่จำลอง spread แต่ใช้ spread จากข้อมูลย้อนหลัง ถ้า spread ในข้อมูลเป็น 0 หรือติดลบ จะใช้ spread ล่าสุดที่รู้ และ spread ถือเป็น floating เสมอ

**ช่วงวันที่** [S1] **[sourced]**: วันเริ่มต้นรวมอยู่ในช่วง วันสิ้นสุดไม่รวม tester โหลดข้อมูลก่อนหน้าช่วงทดสอบเพิ่มให้ครบอย่างน้อย 100 แท่ง

### Stage 3: Tester settings

**Tick generation modes** [S1][S2] **[sourced]**:

| โหมด | พฤติกรรมตามเอกสาร | ใช้เมื่อ |
|---|---|---|
| Every tick based on real ticks | ใช้ tick จริงที่ broker สะสม ไม่มีการจำลอง ดาวน์โหลดครั้งแรกอาจนาน | ตรวจขั้นสุดท้าย |
| Every tick | จำลอง tick ทุกตัวจากแท่ง M1 ละเอียดสุดและช้าสุดในโหมดจำลอง | ตรวจ logic ที่ไวต่อลำดับราคาใน bar |
| 1 minute OHLC | จำลองแค่ 4 ราคา (O,H,L,C) ต่อนาที | คัดกรองเร็ว |
| Open prices only | `OnTick()` ทำงานเฉพาะตอนเปิดแท่ง; SL/TP/pending อาจถูกเรียกที่ราคาต่างจากที่ตั้ง | เฉพาะ EA ที่ตัดสินใจตอนเปิดแท่ง ไม่ใช้ pending/SL/TP |
| Math calculations | ไม่โหลดประวัติ ไม่สร้าง tick เรียกแค่ `OnInit/OnTester/OnDeinit` | ใช้ optimize ปัญหาคณิตศาสตร์ ไม่ใช่การทดสอบ EA |

คำเตือนจาก MetaQuotes [S2]: โหมดหยาบทำให้เกิด "Testing Grail" ได้ (EA ที่อาศัยลำดับ tick ที่เดาได้ภายในแท่ง M1 แล้วโชว์กราฟกำไรสวย แต่ล้มเหลวเมื่อรันจริงหรือรันโหมด Every tick) ถ้าผลในโหมดหยาบ "ดีเกินไป" ให้รัน Every tick ซ้ำ

ข้อจำกัดของ Open prices only [S2]: ใช้ Random Delay ไม่ได้, เข้าถึงข้อมูล timeframe ที่เล็กกว่าหรือไม่ใช่ตัวคูณของ timeframe ทดสอบไม่ได้

**Execution delay (stress delays)** [S1] **[sourced]**:
- No Delay: ทุกคำสั่งสำเร็จที่ราคาที่ขอ ไม่มี requote ใช้เป็นสภาวะ "อุดมคติ"
- Random Delay: สุ่ม 0 ถึง 9 วินาที ถ้าได้ 9 จะสุ่มอีกครั้งแล้วบวกเพิ่ม ดังนั้นโอกาส 90% ที่ delay อยู่ที่ 0 ถึง 8 วินาที และ 10% ที่อยู่ที่ 9 ถึง 18 วินาที
- Fixed Delay: เลือกค่าเอง หรือใช้ ping ที่วัดจริงไปยัง trade server
- delay มีผลเฉพาะคำสั่งจาก EA (ส่งคำสั่ง, แก้ stop) ไม่มีผลกับการ trigger ของ pending order ที่ฝั่ง server
- ในโหมด instant execution ถ้าราคาต่างจากที่ขอเกิน deviation จะเกิด requote

**Advanced settings** [S1] **[sourced]**: ตั้ง commission (รายดีล/รายวัน/รายเดือน, ต่อ lot หรือต่อดีล), margin call/stop out level, จำนวน order/position สูงสุด, ช่วงเวลาห้ามเทรด และแก้ symbol specification ที่ใช้ทดสอบได้เกือบทั้งหมด ควรตั้งให้ตรงบัญชีจริง `Use predefined commissions` ใช้ค่าจากบัญชีปัจจุบัน

**Profit calculation in pips** [S1]: เร็วแต่ตัด swap/commission และไม่ตรวจ margin MetaQuotes ระบุให้ใช้เพื่อประเมินหยาบแล้วยืนยันด้วยโหมดแม่นยำ

### Stage 4: Overfitting checks

**เครื่องมือใน tester** [S1][S4] **[sourced]**:
- (แหล่ง S4b) Optimization แบบ Complete (ทุกชุดค่า) หรือ Genetic Algorithm genetic ใช้ population 64 ถึง 256 และ 15 ถึง 31 generations ก่อนหยุดเมื่อไม่ดีขึ้น และเปลี่ยนเป็น genetic อัตโนมัติถ้าจำนวนขั้นเกิน 1,000,000 (32-bit) หรือ 100,000,000 (64-bit)
- (แหล่ง S4b) Optimization criterion: Balance max, Profit Factor max, Expected Payoff max, Drawdown min, Recovery Factor max, Sharpe Ratio max, Custom max (ค่าจาก `OnTester()`), Complex Criterion max (เรียงตามจำนวนดีล, Expected Payoff, Recovery Factor, Sharpe ฯลฯ) criterion ใช้จริงเฉพาะแบบ genetic
- **Forward period** [S1][S4]: เลือกแบ่งช่วง 1/2, 1/3, 1/4 หรือกำหนดวันเอง ช่วงหลังสุดเป็น forward เสมอ ตอน optimize จะนำผลดีที่สุด 10% (แบบ complete) หรือ 25% (แบบ genetic) ไปทดสอบต่อบนช่วง forward และเทียบกันได้ในแท็บ Optimization/Forward Results
- `OnTester()` สร้าง custom criterion ได้ ตัวอย่างทางการใช้ linear regression ของเส้น balance หารด้วย standard error ซึ่งสะท้อนความเรียบของเส้นกำไร [S6] (ตัวอย่างคืนค่า 0 เมื่อมีน้อยกว่า 10 ดีล ตัวเลขนี้เป็นเพียงตัวอย่างโค้ด ไม่ใช่เกณฑ์ที่ MetaQuotes แนะนำ)

**วิธีเชิงสถิติจาก paper**:

1. **Backtest overfitting กับจำนวน trial** [S10] **[sourced]**: Bailey et al. พิสูจน์ว่าได้ผลจำลองสูงได้ง่ายหากทดลองการตั้งค่าจำนวนน้อย ยิ่งทดลองมาก ยิ่งมีโอกาส overfit สูง และมีแนวคิด Minimum Backtest Length (MinBTL) ซึ่งต้องยาวขึ้นเมื่อทดลองมากขึ้น (ผมไม่ได้ตรวจสูตร MinBTL ในรายละเอียด)

2. **Probability of Backtest Overfitting (PBO)** [S9] **[sourced]**:
   - นิยาม: กลยุทธ์ที่ดีที่สุดใน in-sample (IS) มีโอกาสไม่ใช่ที่ดีที่สุดใน out-of-sample (OOS) และโอกาสที่มันอยู่ต่ำกว่า median ของ OOS คือ PBO
   - วิธีประมาณ: Combinatorially Symmetric Cross-Validation (CSCV) จัดเมทริกซ์ผลตอบแทน (N กลยุทธ์/ชุดพารามิเตอร์ × T เวลา) แบ่งเป็น S ส่วนย่อยขนาดเท่ากัน (S เป็นเลขคู่) แล้วจัดชุดรวม S/2 ส่วนเป็น IS ส่วนที่เหลือเป็น OOS ทุกชุดที่เป็นไปได้
   - paper ระบุว่า hold-out แบบเดิมไม่น่าเชื่อถือในบริบท backtest เพราะไม่คิดจำนวน trial ที่ลองไป ผันผวนสูงในตัวอย่างเล็ก และผู้วิจัยมักใช้ hold-out ซ้ำจนกลายเป็น IS
   - เกณฑ์ตัวเลขของ PBO: ผมไม่ได้ตรวจพบเกณฑ์ตายตัวใน paper **[uncertain]** อย่าใช้ตัวเลข cut-off ที่ไม่มีแหล่ง
   - ข้อสังเกตในทางปฏิบัติ: CSCV ต้องใช้ผลของ "ทุกชุดพารามิเตอร์ที่ลอง" เป็นอนุกรมเวลาเดียวกัน ต้องส่งออกจาก optimization (เช่นผ่าน frames ของ MT5) ซึ่งไม่ใช่ฟีเจอร์ในตัว **[uncertain]**

3. **Deflated Sharpe Ratio (DSR)** [S11] **[sourced]**:
   - แก้ performance ที่พองจาก 2 สาเหตุ: selection bias จาก multiple testing และ non-Normal returns
   - ปัจจัยที่ DSR ใช้: skewness/kurtosis ของผลตอบแทน, ความยาวอนุกรม, ความแปรปรวนของ SR ที่ทดลอง, และจำนวน independent trials
   - แนวคิดสำคัญ: ค่าคาดหวังของ Sharpe สูงสุดจาก N trial มากกว่าศูนย์ แม้ SR จริงเป็นศูนย์ และเพิ่มตามจำนวน trial
   - นัยต่อ MT5: Sharpe ที่ tester รายงาน [S3] ไม่ได้ปรับตามจำนวนชุดพารามิเตอร์ที่เคย optimize ให้เก็บจำนวน trial ทั้งหมดไว้ (รวมการรัน optimization หลายรอบ)

4. **White's Reality Check** [S12] **[sourced]**: ทดสอบสมมติฐานว่า "โมเดลที่ดีที่สุดจากการค้นหา ไม่ได้เหนือกว่า benchmark" โดยคิดการค้นหาหลายโมเดลเข้าไปด้วย ปัญหาที่แก้คือ data snooping คือการใช้ข้อมูลชุดเดียวซ้ำหลายครั้งเพื่อเลือกโมเดล ทำให้ผลดีอาจเป็นเพราะโชค รายละเอียดว่าใช้ bootstrap อย่างไรผมไม่ได้อ่านจากตัวบทเต็ม **[uncertain]** (บทคัดย่อและหน้า Econometric Society ยืนยันเฉพาะแนวคิด)

5. **Chan: ลด data-snooping** [S13] **[sourced]**: ลดจำนวนพารามิเตอร์/ใช้โมเดลง่าย, ทดสอบ out-of-sample, cross-validation และถือว่า walk-forward test เป็นด่านสุดท้ายที่แน่นอนที่สุด

### Stage 5: Walk-forward

- ที่มา: Robert Pardo เสนอ walk-forward analysis ในหนังสือ "Design, Testing and Optimization of Trading Systems" (1992) และขยายในฉบับพิมพ์ครั้งที่สอง (2008) แหล่งที่พบข้อมูลปีคือ Wikipedia ซึ่งเป็นแหล่งรอง **[uncertain]**; หน้าสำนักพิมพ์ Wiley ยืนยันหนังสือฉบับ 2008 [S14] แต่ผมไม่ได้เปิดตัวหนังสือเพื่อยืนยันปี 1992
- ใน MT5 ตัวเลือก Forward ที่ยืนยันได้จากเอกสารคือการแบ่งช่วงครั้งเดียว (single split) [S1][S4] ผมไม่พบฟีเจอร์ rolling walk-forward อัตโนมัติในเอกสารทางการที่อ่าน **[uncertain: อาจมีเครื่องมือภายนอกหรือสคริปต์ของผู้ใช้]**
- ถ้าต้องการ rolling walk-forward ต้องทำเอง: optimize หน้าต่าง IS → ทดสอบหน้าต่าง OOS ถัดไป → เลื่อนหน้าต่าง → รวมเฉพาะผล OOS ขั้นตอนนี้เป็นการอธิบายวิธีโดยทั่วไป **[rule of thumb]**
- Chan ระบุว่า walk-forward เป็นแนวทางลด data-snooping ที่เด็ดขาดที่สุด และควรทำ walk-forward เป็นด่านสุดท้าย [S13]

### Stage 6: Monte Carlo

- MetaQuotes ไม่มีเครื่องมือ Monte Carlo ในตัว tester ที่ผมตรวจพบในเอกสารที่อ่าน **[uncertain]**
- แหล่งหลักที่ยืนยันได้: Chan อธิบาย Monte Carlo สร้างอนุกรมราคาจำลองที่มี moment เดียวกันและความยาวเท่าเดิม แล้วรัน strategy บนทุกอนุกรมเพื่อหาสัดส่วนที่ผลเฉลี่ยเท่ากับหรือดีกว่า backtest จริง (ใช้เป็น null distribution) [S13] **[sourced]**
- วิธีที่นิยมในหมู่ EA trader เช่น สลับลำดับเทรด (shuffle) หรือ resample เทรดจาก report เพื่อดู distribution ของ max drawdown ไม่มีแหล่งหลักที่ผมตรวจ จึงจัดเป็น **[rule of thumb]**
- ทางเลือกใน tester ที่ใช้ทดสอบความทนทานต่อ noise: ใช้ Random Delay, เปลี่ยน symbol specification, เปลี่ยน spread/commission [S1]

### Stage 7: Forward/demo

- ทดสอบบนบัญชี demo ด้วย terminal จริงเพื่อดูปัญหาที่ tester ไม่เห็น เช่น การเชื่อมต่อหลุด requote การปฏิเสธคำสั่ง (MetaQuotes เองระบุว่าบทความ checks ไม่ครอบคลุมกฎการจัดการ error ของเซิร์ฟเวอร์ เช่น หลุดการเชื่อมต่อ requote ปฏิเสธคำสั่ง) [S5]
- รายละเอียดว่าควรรันนานเท่าไรและกี่เทรด: ไม่มีแหล่งหลัก **[rule of thumb]**
- ใช้ผลจาก demo เทียบกับ backtest ที่ตั้ง delay/spread/commission ตรงบัญชี

### Stage 8: Live small

- Chan: ควรเทรดด้วยเงินจริง (leverage ต่ำ) เพื่อทดสอบสิ่งที่ paper trading มองไม่เห็น และ "ผู้เทรดส่วนใหญ่จะดีใจถ้า live Sharpe ได้มากกว่าครึ่งหนึ่งของ backtest" [S13] ถือเป็นข้อสังเกตของผู้เขียน ไม่ใช่ผลวิจัยเชิงสถิติ จึงนับเป็น **[rule of thumb]** ในระดับตัวเลข
- DSR/PSR ช่วยตอบว่า track record ที่สั้นพอจะเชื่อได้หรือไม่ (ดู Probabilistic Sharpe/Minimum Track Record Length ใน [S11]; ผมยืนยันเฉพาะว่าคำเหล่านี้อยู่ใน keywords ของ paper ไม่ได้ตรวจสูตร) **[uncertain]**

---

## 3. Metrics และ thresholds

เฉพาะค่าที่มีแหล่งรองรับถูกมาร์ก **[sourced]**

| Metric | นิยามตามเอกสาร | Threshold |
|---|---|---|
| Sharpe Ratio | (Return − Risk-Free)/StdDev ใน tester ใช้ Risk-Free = 0 [S3] | **[sourced, การตีความของ MetaQuotes]**: <0 แย่; 0 ถึง <1 ความเสี่ยงไม่คุ้ม; ≥1 ดี; ≥3 ดีมาก คำเตือน: Sharpe ที่เลือกจากหลาย trial ถูกพอง ให้ดู DSR [S11] |
| Z-Score | ทดสอบความสัมพันธ์ระหว่างเทรดต่อเนื่อง [S3] | **[sourced]**: >3 หมายถึงหลังชนะมีแนวโน้มแพ้ (99.67%); <−3 หมายถึงหลังชนะมีแนวโน้มชนะ สองกรณีบอกว่าลำดับเทรดไม่เป็นอิสระ |
| History Quality | % ของ M1 ที่ถูกต้อง [S3] | **[sourced]** เฉพาะการแสดงผล: ช่วงที่ต่ำกว่า 50% เป็นสีแดง เกณฑ์ขั้นต่ำสำหรับความน่าเชื่อถือไม่มีแหล่ง **[rule of thumb]** |
| Modelling Quality (MT4) | สูตรถ่วงน้ำหนัก 0.25/0.5/0.9 [S7] | ไม่มีเกณฑ์ผ่าน/ไม่ผ่านในเอกสาร ค่าสูงสุดตามสูตร 90% |
| Profit Factor | Gross Profit / Gross Loss; 1 = เท่ากัน [S3][S15] | ไม่มีเกณฑ์ในเอกสาร **[rule of thumb]** |
| Recovery Factor | Net profit / max drawdown [S3][S16] | ไม่มีเกณฑ์ในเอกสาร |
| Expected Payoff | กำไรเฉลี่ยต่อดีล [S3] | ไม่มีเกณฑ์ในเอกสาร ควรคิดหลัง spread/commission |
| LR Correlation | ความเข้ากับเส้นตรงของ balance; ใกล้ 1 = เรียบ ใกล้ 0 = สุ่ม [S3] | คำอธิบายเชิงทิศทางเท่านั้น ไม่มีตัวเลขตัด |
| LR Standard Error | ความเบี่ยงเบนของ balance จากเส้นตรง (หน่วยเงิน) [S3] | เทียบได้เมื่อเงินทุนตั้งต้นเท่ากันเท่านั้น |
| AHPR / GHPR | mean เลขคณิต/เรขาคณิตต่อเทรด; AHPR มักประเมินกำไรสูงกว่า [S3] | GHPR ติดลบ = ทุนลดลงเฉลี่ยต่อเทรด |
| Balance/Equity Drawdown | absolute, maximal, relative [S3][S16] | ไม่มีเกณฑ์ ใช้ equity drawdown เทียบกับความเสี่ยงที่รับได้ |
| Margin Level (min) | margin level ต่ำสุดระหว่างทดสอบ [S3] | ไม่มีเกณฑ์ในเอกสาร |
| Correlation(Profits, MFE/MAE) | ประสิทธิภาพการทำกำไร/การป้องกันด้วย SL [S3] | ใกล้ 1 ดี ไม่มีเกณฑ์ตัวเลข |
| จำนวนเทรด | Total Trades [S3] | ไม่มีเกณฑ์ในเอกสาร ตัวอย่างโค้ด `OnTester` ใช้ 10 เทรดเป็นตัวอย่างเท่านั้น [S6] ค่าที่ใช้จริงเป็น **[rule of thumb]** |

ค่าทั้งหมดใน `ENUM_STATISTICS` (เช่น `STAT_SHARPE_RATIO`, `STAT_EQUITY_DDREL_PERCENT`, `STAT_PROFIT_FACTOR`, `STAT_RECOVERY_FACTOR`, `STAT_MIN_MARGINLEVEL`, `STAT_COMPLEX_CRITERION`) ดึงได้ผ่าน `TesterStatistics()` เพื่อใช้ใน `OnTester()` [S16]

**Rule of thumb ที่ไม่มีแหล่งหลัก (ใช้เป็นแนวทางเท่านั้น):**
- ผลต่างระหว่าง IS กับ OOS/forward ที่ยอมรับได้ (เช่น forward ต้องได้ไม่ต่ำกว่า X% ของ IS) ไม่มี X ที่ผมตรวจสอบได้
- จำนวนเทรดขั้นต่ำ, อายุ forward/demo ขั้นต่ำ
- กรองพารามิเตอร์ว่า "ที่ราบสูง" ดีกว่า "ยอดแหลม" (parameter plateau) เป็นหลักคิดทั่วไป ไม่ได้อ้างจากเอกสารที่อ่าน

---

## 4. MQL5 Market validation checks

ที่มา: [S5], [S17], [S18] ทั้งหมด **[sourced]** ยกเว้นที่ระบุ

**กลไก** [S17]: ไฟล์ที่อัปโหลดถูกส่งเข้าตรวจอัตโนมัติทันที ระบบรันโปรแกรมใน strategy tester หลายครั้งภายใต้เงื่อนไขการเทรด symbol และ timeframe ที่ต่างกัน โดยปกติใช้เวลาไม่เกิน 10 นาที ใช้ quotes และสภาพแวดล้อมของเซิร์ฟเวอร์ **MetaQuotes-Demo** ถ้าทำซ้ำปัญหาไม่ได้บนบัญชีตัวเองให้เปิดบัญชี demo บนเซิร์ฟเวอร์นี้ สำหรับ EA ระบบเช็กด้วยว่ามีการส่งคำสั่งเทรดจริงหรือไม่

**รายการตรวจ** [S5]:
1. เงินไม่พอสำหรับคำสั่ง (รวมถึง pending order ที่ต้องใช้ margin)
2. volume ไม่ถูกต้อง (ต้องตรวจ min/max/step)
3. เกินจำนวน pending order ที่อนุญาต
4. เกินปริมาณ lot ต่อ symbol
5. SL/TP ใกล้กว่า `SYMBOL_TRADE_STOPS_LEVEL`
6. แก้ order/position ภายใน `SYMBOL_TRADE_FREEZE_LEVEL`
7. error จาก symbol ที่ประวัติราคาไม่พอ
8. array out of range
9. zero divide
10. ส่งคำขอแก้ระดับ SL/TP โดยค่าไม่เปลี่ยน
11. import ไฟล์ที่คอมไพล์แล้ว (แม้ EX4/EX5) หรือ DLL (ห้าม)
12. เรียก custom indicator ผ่าน `iCustom()` (ต้องฝังเป็น Resources)
13. ส่งพารามิเตอร์ไม่ถูกต้องให้ฟังก์ชัน (runtime error)
14. access violation
15. ใช้ CPU/หน่วยความจำมากเกินไป: terminal ให้ thread ร่วมหนึ่งตัวต่อ symbol ใน Market Watch ตัวอย่างในบทความ: ถ้า `OnCalculate()` ของ indicator ครั้งแรกใช้เกิน 100 ms (ตั้ง Max bars in chart เป็น Unlimited, symbol ที่มีประวัติเกิน 10 ปีบน M1) ควรปรับโค้ด นี่เป็นตัวอย่างของบทความ ไม่ใช่เกณฑ์ตายตัวของระบบตรวจ **[uncertain]**

**กฎผลิตภัณฑ์** [S18]:
- ไฟล์เดียว EX4/EX5 ไฟล์อื่นต้องฝังเป็น resource; ห้ามเรียก DLL รวมถึง library ของ Windows [S17][S18]
- ต้องมี `#property version` รูปแบบ major.minor และเพิ่มค่าทุกครั้งที่อัปโหลด [S17]
- ชื่อ input parameter และข้อความต้องเป็นภาษาอังกฤษ [S17][S18]
- ห้ามจำกัดการทำงานตามประเภทบัญชี หมายเลขบัญชี หรือชื่อ server [S18]
- ห้ามสัญญาหรือบอกใบ้กำไร และห้ามนำเสนอผล backtest เป็นผลเทรดจริง [S18]
- การผ่านการตรวจไม่รับประกันผลลัพธ์ในอนาคตหรือว่าโค้ดไร้ error [S18]
- เวอร์ชันทดลองรันได้เฉพาะใน Strategy Tester [S17][S18]

---

## 5. Practical checklist

ลำดับนี้เป็นข้อเสนอของผู้เขียนสรุปจากแหล่งข้างต้น แต่ละข้อมีรหัสแหล่งที่มา

**A. โค้ด**
- [ ] คอมไพล์ไม่มี warning สำคัญ; รันหลาย symbol/timeframe/deposit (รวม deposit เล็กมาก) แล้วเปิด Journal "Errors only" ไม่มี error [S5]
- [ ] ตรวจเงินพอ, volume (min/max/step), stops level, freeze level, จำนวน order ก่อนส่งคำสั่งทุกครั้ง [S5]
- [ ] ไม่มี array out of range, zero divide, modify โดยค่าไม่เปลี่ยน [S5]
- [ ] ไม่ใช้ DLL หรือ import ไฟล์คอมไพล์ ฝัง indicator เป็น resource ถ้าจะขึ้น Market [S5][S18]
- [ ] วัดเวลา `OnTick/OnCalculate` ด้วย `GetMicrosecondCount()` และดู `MQL_MEMORY_USED` [S5]
- [ ] logic ที่พึ่ง `WebRequest`/ไฟล์ภายนอก มีทางทดสอบแยก เพราะ tester ไม่รัน `WebRequest` [S2]

**B. ข้อมูล**
- [ ] ดู History Quality (MT5) หรือ Modelling Quality (MT4) ทุกช่วง ไม่ใช่แค่ค่ารวม [S3][S7]
- [ ] ตรวจ gap และแท่งผิดปกติ (volume = 1 แต่ OHLC ต่างกัน) [S3]
- [ ] ยืนยันว่า spread ในประวัติสมเหตุสมผล (tester ใช้ spread จากประวัติ) [S2]

**C. ตั้งค่า tester**
- [ ] รอบสุดท้ายใช้ "Every tick based on real ticks" รอบคัดกรองใช้โหมดเร็วได้ [S1][S2]
- [ ] ถ้าผลโหมดหยาบดีเกินไป รัน Every tick ซ้ำ [S2]
- [ ] ตั้ง commission, leverage, stop out, symbol specification ให้ตรงบัญชีจริง [S1]
- [ ] รันซ้ำด้วย No Delay, Random Delay และ Fixed Delay (ping จริง) แล้วเทียบ [S1]
- [ ] ห้ามใช้ Profit calculation in pips เป็นผลสุดท้าย [S1]

**D. Overfitting**
- [ ] นับและบันทึกจำนวนชุดพารามิเตอร์/รอบ optimization ทั้งหมด [S10][S11]
- [ ] ใช้ forward period แล้วเทียบ IS กับ forward ของชุดที่เลือก [S1][S4]
- [ ] คำนวณ DSR โดยใส่จำนวน trial ที่ลองไป [S11]
- [ ] ถ้าส่งออกผลทุกชุดพารามิเตอร์ได้ ประมาณ PBO ด้วย CSCV [S9]
- [ ] ลดจำนวนพารามิเตอร์ ใช้โมเดลง่าย [S13]
- [ ] (rule of thumb) เลือกบริเวณพารามิเตอร์ที่ผลคงที่ ไม่ใช่ยอดแหลม

**E. Walk-forward และ Monte Carlo**
- [ ] ทำ walk-forward หลายหน้าต่าง รวมเฉพาะผล OOS (ทำเอง ไม่มีในตัว tester ตามที่ตรวจพบ) [S13]
- [ ] เทียบกับ null distribution จาก Monte Carlo บนข้อมูลจำลอง หรือทำ resample เทรดดู drawdown (ข้อหลังเป็น rule of thumb) [S13]

**F. Forward/demo/live**
- [ ] demo ด้วยบัญชีเซิร์ฟเวอร์เดียวกับที่จะใช้ เทียบกับ backtest ที่ตั้ง delay/spread ตรงกัน [S5]
- [ ] live ด้วยขนาดเล็กและ leverage ต่ำ [S13]
- [ ] ตั้งคาดหวังว่า live Sharpe อาจต่ำกว่า backtest (Chan: มากกว่าครึ่งหนึ่งถือว่าน่าพอใจ ข้อสังเกตของผู้เขียน) [S13]

**G. ก่อนขึ้น Market**
- [ ] ผ่านรายการตรวจในหัวข้อ 4 และทดสอบบนบัญชี MetaQuotes-Demo [S17]

---

## 6. Open items (ยังไม่ได้ยืนยัน)

- เกณฑ์ตัวเลขของ PBO และสูตร MinBTL/MinTRL ในรายละเอียด
- รายละเอียด bootstrap ของ White's Reality Check จากตัวบทเต็ม
- ปีและเนื้อหาต้นฉบับของ Pardo (1992) จากตัวหนังสือโดยตรง
- ว่า MT5 มี rolling walk-forward อัตโนมัติในตัวหรือไม่ (เอกสารที่อ่านพบเฉพาะ single forward split)
- สูตรที่ tester ใช้คำนวณ Sharpe และ equity drawdown: บทความ [S19] ระบุว่าคำนวณตามนิยามทั่วไปได้ค่าใกล้เคียงแต่ไม่เท่า report และขึ้นกับจังหวะที่ tester อ่าน equity (บทความของผู้ใช้ชุมชนบน mql5.com ไม่ใช่เอกสารทางการ จึงไม่ใช้เป็นหลักฐานหลัก)
- เกณฑ์ History Quality/จำนวนเทรด/ระยะ forward-demo ที่ควรใช้ **ไม่มี** ในแหล่งหลักที่อ่าน

---

## Sources

| รหัส | แหล่ง | URL |
|---|---|---|
| S1 | MetaTrader 5 Help: Strategy Testing (tick modes, delay, forward, advanced settings, commission, visual mode) | https://www.metatrader5.com/en/terminal/help/algotrading/testing |
| S2 | MQL5 Docs: Testing Trading Strategies (function limits, tick generation, spread, real ticks, Open prices only limits, agents, DLL, Cloud limits) | https://www.mql5.com/en/docs/runtime/testing |
| S3 | MetaTrader 5 Help: Testing Report (History Quality, Sharpe interpretation, Z-Score, LR, drawdown, MFE/MAE) | https://www.metatrader5.com/en/terminal/help/algotrading/testing_report |
| S4 | MetaTrader 5 Help: Strategy Optimization (forward optimization, top 10%/25% of runs on forward) | https://www.metatrader5.com/en/terminal/help/algotrading/strategy_optimization |
| S4b | MetaTrader 5 Help: Optimization Types (genetic algorithm, criteria, Complex Criterion, auto-genetic thresholds) | https://www.metatrader5.com/en/terminal/help/algotrading/optimization_types |
| S5 | MQL5 Article: The checks a trading robot must pass before publication in the Market | https://www.mql5.com/en/articles/2555 |
| S6 | MQL5 Docs: OnTester (sample custom criterion) | https://www.mql5.com/en/docs/event_handlers/ontester |
| S7 | MQL4 Article: What the Numbers in the Expert Testing Report Mean (Modelling Quality formula) | https://www.mql5.com/en/articles/1486 |
| S8 | MetaTrader 4 Help: Strategy Tester Report (Modeling quality, "n/a" for open prices) | https://www.metatrader4.com/en/trading-platform/help/overview/strategy_tester/strategy_tester_report |
| S9 | Bailey, Borwein, López de Prado, Zhu: The Probability of Backtest Overfitting (PDF; SSRN 2326253; Journal of Computational Finance) | https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf |
| S10 | Bailey, Borwein, López de Prado, Zhu: Pseudo-Mathematics and Financial Charlatanism: The Effects of Backtest Overfitting on Out-of-Sample Performance (PDF; MinBTL) | https://www.davidhbailey.com/dhbpapers/backtest-pseudo.pdf |
| S11 | Bailey, López de Prado: The Deflated Sharpe Ratio (PDF; SSRN 2460551; J. Portfolio Management 2014) | https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf |
| S12 | White (2000), A Reality Check for Data Snooping, Econometrica 68(5):1097-1126 | https://www.econometricsociety.org/publications/econometrica/2000/09/01/reality-check-data-snooping |
| S13 | Ernest P. Chan, Algorithmic Trading (2013), อ่านจากสำเนาข้อความใน repo: `d:\trading_system\docs\text\Ernest_P._Chan_-_Algorithmic_T.txt` บรรทัด ~679-690 (walk-forward เป็นด่านสุดท้าย, live Sharpe), ~1097-1106 (Monte Carlo null distribution), ~1940-1944 (walk-forward ชัดเจนที่สุด) | ไฟล์ในเครื่อง (ไม่มี URL) |
| S14 | Wiley: Pardo, The Evaluation and Optimization of Trading Strategies (2nd ed., 2008) | https://www.wiley-vch.de/en/areas-interest/finance-economics-law/the-evaluation-and-optimization-of-trading-strategies-978-0-470-12801-5 |
| S14b | (แหล่งรอง **[uncertain]**) Wikipedia: Walk forward optimization อ้างปี 1992 | https://en.wikipedia.org/wiki/Walk_forward_optimization |
| S15 | MetaTrader 5 Help: Testing Report (Profit Factor definition, ดู S3) | https://www.metatrader5.com/en/terminal/help/algotrading/testing_report |
| S16 | MQL5 Docs: Testing Statistics (ENUM_STATISTICS) | https://www.mql5.com/en/docs/constants/environment_state/statistics |
| S17 | MQL5 Article: How to publish a product on the Market (automatic validation, MetaQuotes-Demo, version, resources) | https://www.mql5.com/en/articles/385 |
| S18 | MQL5 Market: Rules of Using the Market Service (no DLL, no profit promises, product testing section) | https://www.mql5.com/en/market/rules |
| S19 | (แหล่งรอง ชุมชน) Quant Toolkit in MQL5 (Part 1): Run Statistics That Match the Strategy Tester | https://www.mql5.com/en/articles/25772 |
